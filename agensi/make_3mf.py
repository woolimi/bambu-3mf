"""Bambu Studio project (.3mf) from STL parts: written by Bambu Studio's own command line from a JSON definition,
checked, and sliced plate by plate for its time and weight. A summary page is written beside it.

    python3 make_3mf.py project.json [--out parts.3mf] [--studio PATH]     # "-" reads the definition from stdin
    python3 make_3mf.py project.json --spool-price 20                      # the page then says what it costs
    python3 make_3mf.py project.json --no-summary                          # no page

    {"printer": "P2S",
     "filaments": [{"material": "Bambu PLA Basic", "colour": "#FFFFFF"}],
     "process": {"wall_loops": 4, "sparse_infill_density": "20%", "sparse_infill_pattern": "gyroid"},
     "parts": [{"stl": "bracket.stl", "down": "-z"},
               {"stl": "jaw.stl", "count": 2, "down": "+x", "settings": {"brim_type": "outer_only", "brim_width": 5}}]}
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np

import bambu3mf as b
import locate as at
import review_3mf as r
import summary_page as s

PROJECT = ("printer", "bed", "base_process", "process", "filaments", "parts", "plates", "tower")
PLATE = ("name", "parts", "tower")
PART = ("stl", "count", "filament", "down", "turn", "settings", "together", "at", "name", "role")
FILAMENT = ("material", "colour", "nozzle")
AXES = {f"{sign}{axis}": tuple(float(f"{sign}1") * (i == j) for j in range(3))
        for i, axis in enumerate("xyz") for sign in "+-"}
# a plate as the studio's window calls it, and as a project does
BEDS = {"Smooth PEI Plate": "High Temp Plate", "Bambu Cool Plate SuperTack": "Supertack Plate"}
# what a refusal of the module or the studio asks for, in the definition's words
HINTS = [
    ("does not stick to", 'change "bed", or the filament\'s "material"'),
    ("does not take the", 'change "bed"'),
    ("bed_type", 'change "bed"'),
    ("preset called", 'change the filament\'s "material" (or "base_process") to one of these'),
    ("no process profile", 'change "base_process", or leave it out for the printer\'s default'),
    ("no filament profile", 'change the filament\'s "material" to a name without its "@..."'),
    ("the studio changed the parts", "the mesh has holes, flipped or double faces: repair that STL (Bambu Studio: "
                                     "right click the part, Fix model, export it as STL) or export it again from its CAD"),
    ("prints only through", 'change the filament\'s "material"'),
    ("give every filament a nozzle", 'change the filaments\' "nozzle"'),
    ("has one nozzle", 'remove "nozzle" from the filaments'),
]


def refuse(text: str) -> None:
    raise SystemExit(text)


#: the sparse_infill_pattern values the studio takes at 100% sparse_infill_density
SOLID_PATTERNS = ("zig-zag", "concentric", "alignedrectilinear", "hilbertcurve", "archimedeanchords", "octagramspiral")


def near(word: str, words) -> str:
    found = difflib.get_close_matches(str(word), sorted(words), 1, 0.75)
    return f", did you mean {found[0]!r}?" if found else "."


def fields(entry, takes: tuple, where: str) -> dict:
    """An object of the definition, with no field it does not take."""
    if not isinstance(entry, dict):
        refuse(f"{where}: write an object with {', '.join(takes)}, not {json.dumps(entry)}")
    for key in entry:
        if key not in takes:
            refuse(f"{where}: no field {key!r}{near(key, takes)} It takes: {', '.join(takes)}")
    return entry


def entries(value, where: str) -> list:
    if not isinstance(value, list) or not value:
        refuse(f"{where}: write a list with one entry or more")
    return value


def whole(value, where: str, least: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < least:
        refuse(f"{where}: write a whole number from {least}, not {json.dumps(value)}")
    return value


def numbers(value, count: int, where: str) -> tuple | None:
    if value is None:
        return None
    if not isinstance(value, list) or len(value) != count or any(
            isinstance(v, bool) or not isinstance(v, (int, float)) for v in value):
        refuse(f"{where}: write {count} numbers in a list, not {json.dumps(value)}")
    return tuple(float(v) for v in value)


def settings(value, where: str) -> dict[str, str]:
    """Process keys as the studio writes them: true is "1", a number its digits."""
    if not isinstance(value, dict):
        refuse(f"{where}: write an object of process keys and values")
    out = {}
    for key, v in value.items():
        if isinstance(v, (dict, list)) or v is None:
            refuse(f"{where}: {key} takes one value, not {json.dumps(v)}")
        out[key] = str(int(v)) if isinstance(v, bool) else f"{v:g}" if isinstance(v, (int, float)) \
            else {"true": "1", "false": "0"}.get(v.lower(), v)
    return out


def direction(value, where: str) -> tuple | None:
    if isinstance(value, str):
        if value.lower() not in AXES:
            refuse(f'{where}: write one of {", ".join(AXES)}, or a direction [x, y, z]')
        return AXES[value.lower()]
    found = numbers(value, 3, where)
    if found is not None and not any(found):
        refuse(f"{where}: [0, 0, 0] is no direction")
    return found


def mesh(path: Path, folder: Path) -> Path:
    """The STL as a binary one: itself, or an ASCII one written over into `folder`."""
    if not path.is_file():
        refuse(f'no file {path}: correct the part\'s "stl" (paths count from the definition\'s folder)')
    data = path.read_bytes()
    if len(data) >= 84 and len(data) == 84 + 50 * int.from_bytes(data[80:84], "little"):
        binary = path
    elif data.lstrip()[:5].lower() == b"solid" and b"facet" in data:
        corners = re.findall(rb"vertex\s+(\S+)\s+(\S+)\s+(\S+)", data)
        try:
            tris = np.array(corners, dtype="S32").astype(float).reshape(-1, 3, 3)
        except ValueError:
            refuse(f"{path}: this ASCII STL is cut short or damaged, export it again")
        folder.mkdir(parents=True)
        binary = folder / path.name
        b.write_tris(tris, binary)
    else:
        refuse(f"{path}: not a whole STL - export the part again as a binary STL, in millimetres")
    if not len(b.read_tris(binary)):
        refuse(f"{path}: the STL holds no triangles, export the part again")
    return binary


def printer_name(name: str, studio: b.Studio) -> str:
    """A machine profile's name from what a printer is called: "P2S", "a1 mini 0.6"."""
    known = {n.lower(): n for n in b.printers(studio)}
    words = " ".join(str(name).lower().replace("bambu lab", "").replace("nozzle", "").replace("x1c", "x1 carbon").split())
    for full in (f"bambu lab {words} nozzle", f"bambu lab {words} 0.4 nozzle"):
        if full in known:
            return known[full]
    return refuse(f"no printer {name!r}. Write \"printer\" as one of these: {', '.join(sorted(known.values()))}")


def part(entry: dict, where: str, folder: Path, work: Path) -> list[b.Part]:
    """A part of the definition, once for each copy."""
    fields(entry, PART, where)
    if not isinstance(entry.get("stl"), str):
        refuse(f'{where}: "stl" is missing, the path of the part\'s STL')
    count = whole(entry.get("count", 1), f"{where} count", 1)
    together = whole(entry.get("together", 0), f"{where} together", 0)
    if count > 1 and (together or entry.get("at") is not None):
        refuse(f'{where}: "count" above 1 goes without "at" and "together" - write the part once for each copy')
    turn = entry.get("turn", 0)
    if isinstance(turn, bool) or not isinstance(turn, (int, float)):
        refuse(f"{where} turn: write degrees, not {json.dumps(turn)}")
    own = settings(entry.get("settings", {}), f"{where} settings")
    for key in own:
        if key not in b.OBJECT_KEYS:
            refuse(f"{where} settings: a part cannot hold {key!r}{near(key, b.OBJECT_KEYS)} A key for the whole plate goes "
                   'in the project\'s "process"')
    path = folder / Path(entry["stl"]).expanduser()
    one = b.Part(mesh(path, work / re.sub(r"\W+", "_", where)), whole(entry.get("filament", 1), f"{where} filament", 1),
                 direction(entry.get("down"), f"{where} down"), turn, own, together,
                 numbers(entry.get("at"), 2, f"{where} at"), str(entry.get("name", "")), str(entry.get("role", "")))
    return [one] * count


def project_of(text: str, folder: Path, studio: b.Studio, work: Path) -> b.Project:
    """The project a JSON definition describes, its STL paths counted from `folder`."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        refuse(f"the definition is not JSON: line {e.lineno}, column {e.colno}: {e.msg}")
    fields(data, PROJECT, "the project")
    if ("parts" in data) == ("plates" in data):
        refuse('the project: give "parts" for one plate, or "plates" for more, each with its own "parts"')
    if "tower" in data and "plates" in data:
        refuse('the project: put "tower" on its plate in "plates"')
    plates = []
    for i, entry in enumerate(entries(data.get("plates", [{k: data[k] for k in ("parts", "tower") if k in data}]),
                                      "plates"), start=1):
        fields(entry, PLATE, f"plate {i}")
        parts = [p for j, e in enumerate(entries(entry.get("parts"), f"plate {i} parts"), start=1)
                 for p in part(e, f"plate {i} part {j}", folder, work)]
        plates.append(b.Plate(str(entry.get("name", i)), parts,
                              numbers(entry.get("tower"), 2, f"plate {i} tower")))
    filaments = []
    for i, entry in enumerate(entries(data.get("filaments", [{}]), "filaments"), start=1):
        fields(entry, FILAMENT, f"filament {i}")
        colour = str(entry.get("colour", "#FFFFFF"))
        if not re.fullmatch(r"#[0-9A-Fa-f]{6}", colour):
            refuse(f'filament {i} colour: write it as "#RRGGBB", not {colour!r}')
        filaments.append(b.Filament(str(entry.get("material", "Bambu PLA Basic")), colour, entry.get("nozzle", "")))
    bed = str(data.get("bed", "Textured PEI Plate"))
    return b.Project(plates, filaments, settings(data.get("process", {}), "process"), str(data.get("base_process", "")),
                     printer_name(data.get("printer", "P2S"), studio), BEDS.get(bed, bed))


def sizes(project: b.Project, studio: b.Studio) -> str:
    """What the parts measure as they lie, against what the printer prints."""
    machine = b.flattened(studio, "machine", project.printer)
    bed = np.array([[float(v) for v in corner.split("x")] for corner in machine["printable_area"]]).max(0)
    lines = [f"{project.printer} prints {bed[0]:g} x {bed[1]:g} x {float(machine['printable_height']):g} mm"]
    for one in {id(p): p for plate in project.plates for p in plate.parts}.values():
        points = b.laid(one).reshape(-1, 3)
        x, y, z = points.max(0) - points.min(0)
        lines.append(f"{one.name or one.stl.stem} lies {x:.1f} x {y:.1f} x {z:.1f} mm")
    return "\n  ".join(lines)


def same(given: str, read) -> bool:
    """Whether the studio read a value as it was given, a number in any spelling."""
    read = read[0] if isinstance(read, list) and read else read
    try:
        return given == read or float(given.rstrip("%")) == float(str(read).rstrip("%"))
    except ValueError:
        return False


def check_values(project: b.Project, studio: b.Studio, work: Path) -> None:
    """Every setting as the studio reads it back: a value it does not know it replaces without a word."""
    named = b.resolved(project, studio)
    base = b.flattened(studio, "process", named.base_process)
    machine = b.flattened(studio, "machine", named.printer)
    # a key of these is the printer's or the filament's own, and the studio's window reads no such key from the process
    others = {k for f in named.filaments for k in b.flattened(studio, "filament", f.profile)} | set(machine)
    for key in project.process:
        if key in others and key not in base and key not in b.OBJECT_KEYS:
            refuse(f'process: {key} belongs to the printer or the filament, not to the process. Remove it, and change it in '
                   "Bambu Studio's window if it is needed")
    work.mkdir()
    (work / "machine.json").write_text(json.dumps(machine))
    asked = [("process", project.process)] + [(f"{p.name or p.stl.stem} settings", p.params)
                                              for plate in project.plates for p in plate.parts]
    for where, own in {json.dumps(own): (where, own) for where, own in asked if own}.values():
        # a part's settings stand over the project's process
        full = {**base, **{k: [v] * len(base[k]) if isinstance(base.get(k), list) else v
                           for k, v in {**project.process, **own}.items()}}
        (work / "process.json").write_text(json.dumps(full))
        read = work / "read.json"
        read.unlink(missing_ok=True)
        done = b.run(studio, ["--load-settings", f"{work / 'machine.json'};{work / 'process.json'}",
                              "--export-settings", read.name, "--outputdir", str(work)], work)
        bad = re.search(r"Invalid value provided for parameter (\w+)", f"{done.stdout}{done.stderr}")
        if bad:
            refuse(f"{where}: {bad.group(1)} does not take {own.get(bad.group(1))!r}, correct the value")
        if not read.is_file():
            density, pattern = (v[0] if isinstance(v, list) else v
                                for v in (full.get("sparse_infill_density"), full.get("sparse_infill_pattern")))
            if same("100%", str(density)) and pattern not in SOLID_PATTERNS:
                refuse(f"{where}: sparse_infill_density 100% does not go with sparse_infill_pattern {pattern!r}. Set "
                       f"sparse_infill_pattern to {SOLID_PATTERNS[0]!r} beside it (also taken: "
                       f"{', '.join(SOLID_PATTERNS[1:])}), or lower the density")
            refuse(f"Bambu Studio did not read the settings ({done.returncode}):\n{done.stdout[-1500:]}")
        got = json.loads(read.read_text(encoding="utf-8"))
        for key, value in own.items():
            if key not in got:
                refuse(f"{where}: the studio has no setting {key!r}{near(key, got)} Correct or remove it")
            if not same(value, got[key]):
                refuse(f"{where}: {key} does not take {value!r}, the studio would print with {got[key]!r}. Write a value "
                       "it knows")


def advised(text: str, project: b.Project, studio: b.Studio) -> str:
    """A refusal with what to change in the definition."""
    full = " does not hold its parts"
    if full in text:
        # what follows names the module's own call
        text = text.split(full)[0] + full
    if full in text or "export failed" in text or "does not slice" in text:
        return (f"{text}\nWhat was asked for:\n  {sizes(project, studio)}\nA part too large for the bed: change its \"down\" "
                'or cut it. Too many for one plate: lower "count" or spread them over "plates". Otherwise change what the '
                "studio names above.")
    return next((f"{text}\nTo fix it: {hint}" for words, hint in HINTS if words in text), text)


def main() -> None:
    ap = argparse.ArgumentParser(description="A Bambu Studio project (.3mf) from STL parts, checked and sliced.")
    ap.add_argument("definition", help='the project as JSON; "-" reads it from stdin')
    ap.add_argument("--out", type=Path, help="the .3mf to write (default: the definition's name, beside it)")
    ap.add_argument("--studio", type=Path, help="Bambu Studio's .app, folder or program (default: its usual place)")
    ap.add_argument("--no-summary", action="store_true", help="leave out the summary page, <name>-summary.html beside the .3mf")
    r.price_options(ap)
    a = ap.parse_args()
    prices = r.prices_asked(ap, a)
    if a.definition == "-":
        data, folder, out = sys.stdin.buffer.read(), Path.cwd(), a.out or Path("project.3mf")
    else:
        source = Path(a.definition).expanduser()
        if not source.is_file():
            refuse(f"no definition {source}: write the project as JSON there, or give - and send it to stdin")
        data, folder, out = source.read_bytes(), source.resolve().parent, a.out or source.with_suffix(".3mf")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        refuse("the definition is not UTF-8 text: save it as UTF-8")
    out = out.expanduser().resolve()
    if out.suffix.lower() != ".3mf":
        refuse(f"--out {out}: name a file ending in .3mf")
    studio = at.find_studio(a.studio)
    with tempfile.TemporaryDirectory() as tmp:
        project = project_of(text, folder, studio, Path(tmp) / "stl")
        # beside the definition only once it slices
        made = Path(tmp) / out.name
        try:
            check_values(project, studio, Path(tmp) / "values")
            plates = b.build(project, studio, made)
        except SystemExit as e:
            refuse(advised(str(e), project, studio))
        b.report(made, project, plates)
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(made, out)
        print(f"written: {out}")
        if prices:
            b.report_cost(b.cost((project, plates), **prices))
        if not a.no_summary:
            print(f"summary page: {s.write_summary(out, project, plates, prices, Path(tmp))}")


if __name__ == "__main__":
    main()
