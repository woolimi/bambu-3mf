#!/usr/bin/env python3
# Required Notice: Copyright (c) 2026 Woolim Park
# PolyForm Noncommercial License 1.0.0: https://polyformproject.org/licenses/noncommercial/1.0.0
"""What a Bambu Studio project (.3mf) will print with, read the way the GUI reads it, and sliced that way.

The GUI takes a project's process as its system preset plus the keys listed as changed, so that is what is
reported here, with each object's own settings over it and the shape each object stands on the bed with. Flags
mark what the GUI accepts without a word but should be looked at: a plate the printer does not take, a preset
made for another printer, a filament on a nozzle that cannot print it, keys an object cannot hold, repaired meshes, a part that may lift off the bed or fall over (bambu3mf.adhesion), support off
over downward faces. Under each plate stands what support its parts need: its weight, where it stands and the faces
it touches, in the coordinates of the file each part was imported from. The slice is the GUI's: the system printer, process and filaments, flattened, with the listed
changes on top - so its times and weights stand even for a project whose own settings hold the command line's
defaults. The command line turns the prime tower off when it is handed settings, so a plate of two filaments or
more comes out short of the GUI's by its tower (a slice of the same 2-colour tile: 11 min 1.7 g here, 13 min 2.3 g
sliced as written); its time is a guide.

    python3 review_3mf.py project.3mf [more.3mf ...] [--json]
    python3 review_3mf.py project.3mf --spool-price 20 --watts 150 --kwh-price 0.3 --hour-price 0.5 --failure 0.05

Given a price of any kind, the plates and their parts are priced too (bambu3mf.cost), in the prices' own currency.

Which settings a part should have depends on what the part does; that judgement is the reviewer's, with this
report as its evidence (SKILL.md section 2).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "templates"))
import bambu3mf as b  # noqa: E402

MAC = Path("/Applications/BambuStudio.app/Contents")
LINUX = Path.home() / "apps" / "BambuStudio"
# what a part file names about itself rather than a setting
PART_META = {"name", "matrix", "source_file", "source_object_id", "source_volume_id", "source_offset_x",
             "source_offset_y", "source_offset_z", "extruder"}


def values(v) -> list[str]:
    return [str(x) for x in v] if isinstance(v, list) else [str(v)]


def shapes(z: zipfile.ZipFile) -> dict[str, dict]:
    """Each object as it stands on the bed: its size, its lowest point, the area it stands on, and the area of
    its faces turned down above the bed (bambu3mf.overhang)."""
    out = {}
    for (oid, _), (_, parts) in b.solids(z).items():
        if not parts:
            continue
        t = np.concatenate([p.tris for p in parts])
        pts = t.reshape(-1, 3)
        lo, hi = pts.min(0), pts.max(0)
        n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        area = np.linalg.norm(n, axis=1) / 2
        nz = n[:, 2] / np.maximum(np.linalg.norm(n, axis=1), 1e-12)
        floor = (nz < -0.99) & (np.abs(t[:, :, 2].max(1) - lo[2]) < 0.05)
        out[oid] = {"size": [round(float(x), 1) for x in hi - lo], "z0": round(float(lo[2]), 3),
                    "footprint_cm2": round(float(area[floor].sum()) / 100, 2),
                    "down_cm2": round(b.overhang([p.tris for p in parts]), 2)}
    return out


def objects(ms: str) -> list[dict]:
    """model_settings' objects: name, filament (its first part's), own settings, and each part's filament,
    settings and mesh repairs."""
    out = []
    for m in re.finditer(r'<object id="(\d+)">(.*?)</object>', ms, re.S):
        body = m.group(2)
        own = dict(re.findall(r'<metadata key="(\w+)" value="([^"]*)"/>', body.split("<part", 1)[0]))
        filament = own.pop("extruder", "1")
        parts = []
        for pm in re.finditer(r'<part id="\d+" subtype="(\w+)"[^>]*>(.*?)</part>', body, re.S):
            md = dict(re.findall(r'<metadata key="(\w+)" value="([^"]*)"/>', pm.group(2)))
            stat = re.search(r'<mesh_stat face_count="(\d+)" edges_fixed="(\d+)" degenerate_facets="(\d+)" '
                             r'facets_removed="(\d+)" facets_reversed="(\d+)" backwards_edges="(\d+)"/>', pm.group(2))
            parts.append({"subtype": pm.group(1), "name": md.get("name", "?"),
                          "filament": md.get("extruder", filament),
                          "keys": {k: v for k, v in md.items() if k not in PART_META},
                          "repairs": [int(x) for x in stat.groups()[1:]] if stat else []})
        out.append({"id": m.group(1), "name": own.pop("name", "?"),
                    "filament": parts[0]["filament"] if parts else filament,
                    "keys": own, "parts": parts})
    return out


def plates(ms: str, names: dict[str, str]) -> list[dict]:
    out = []
    for body in re.findall(r"<plate>(.*?)</plate>", ms, re.S):
        md = dict(re.findall(r'<metadata key="(\w+)" value="([^"]*)"/>', body.split("<model_instance>", 1)[0]))
        ids = re.findall(r'key="object_id" value="(\d+)"', body)
        out.append({"plate": md.get("plater_id"), "name": md.get("plater_name", ""),
                    "objects": [names.get(i, i) for i in ids]})
    return out


# where the project put each plate's prime tower and how much it purges: the project's own, not a preset's
PLACED = ("wipe_tower_x", "wipe_tower_y", "flush_volumes_matrix", "flush_volumes_vector", "flush_multiplier",
          "extruder_nozzle_stats", "filament_map_mode", "filament_map", "filament_nozzle_map", "filament_volume_map",
          "filament_colour")
# what a key is when no profile names it
DEFAULTS = {"brim_type": "auto_brim"}


def sliced(path: Path, studio: b.Studio, printer: str, base: str, changed: dict, filaments: list[str],
           cfg: dict) -> dict:
    """The project sliced with the system printer, process and filaments and the listed changes."""
    machine = b.flattened(studio, "machine", printer)
    process = b.flattened(studio, "process", base)
    for k, v in changed.items():
        process[k] = [str(v)] * len(process[k]) if isinstance(process.get(k), list) else v
    process.update({k: cfg[k] for k in PLACED if k in cfg})
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / "m.json").write_text(json.dumps(machine))
        (work / "p.json").write_text(json.dumps(process))
        files = []
        profiles = [b.flattened(studio, "filament", f) for f in filaments]
        for i, profile in enumerate(profiles):
            (work / f"f{i}.json").write_text(json.dumps(profile))
            files.append(str(work / f"f{i}.json"))
        run = b.run(studio, ["--load-settings", f"{work / 'm.json'};{work / 'p.json'}",
                             "--load-filaments", ";".join(files), "--slice", "0",
                             "--export-3mf", "s.3mf", "--outputdir", tmp, str(path.resolve())], work)
        if run.returncode != 0 or not (work / "s.3mf").is_file():
            why = [ln.split("]")[-1].strip() for ln in (run.stdout + run.stderr).splitlines()
                   if "rror" in ln or "can't" in ln]
            return {"ok": False, "why": why[-4:]}
        read = b.read_slice(work / "s.3mf", studio)
    out = [{"plate": b.metadata(body).get("index"), "minutes": round(p.minutes), "grams": p.grams,
            "support": b.metadata(body).get("support_used", ""), "nozzles": p.nozzles, "misplaced": wrong,
            "warnings": re.findall(r'<warning msg="([^"]*)"', body), "parts": p.parts, "sliced": p}
           for p, body, wrong in read]
    return {"ok": True, "plates": out}


def review(path: Path, studio: b.Studio, prices: dict | None = None) -> dict:
    """The report of one project; `prices`, `cost`'s arguments, add what its plates cost."""
    z = zipfile.ZipFile(path)
    cfg = json.loads(z.read("Metadata/project_settings.config"))
    ms = z.read("Metadata/model_settings.config").decode()
    printer = cfg["printer_settings_id"]
    base = cfg["print_settings_id"]
    if base not in b.presets(studio, "process"):
        base = (cfg.get("inherits_group") or [base])[0] or base
    filaments = cfg.get("filament_settings_id") or []
    listed = [k for k in ((cfg.get("different_settings_to_system") or [""])[0] or "").split(";") if k]
    system = b.flattened(studio, "process", base)
    changed = {k: cfg[k] for k in listed if k in cfg and k not in b.PROFILE_META and k != "compatible_printers"}
    machine = b.flattened(studio, "machine", printer)
    bed = cfg.get("curr_bed_type", "Cool Plate")
    heat_key = b.BED_HEAT.get(bed, "")
    heats = [str(b.flattened(studio, "filament", f).get(heat_key, ["?"])[0]) for f in filaments]
    flags = []
    if set(listed) - set(changed):
        flags.append(f"listed as changed but not settings: {sorted(set(listed) - set(changed))}")
    if bed in b.refused_beds(studio, machine):
        flags.append(f"plate {bed!r}, which {printer} does not take; the bed would heat to {heats} °C")
    for kind, name in [("process", base), *(("filament", f) for f in filaments)]:
        if not b.fits(studio, kind, name, printer):
            flags.append(f"{kind} preset {name} is not one for {printer}")
    for f, h in zip(filaments, heats):
        if h in ("0", "?"):
            flags.append(f"{f} does not stick to the {bed}")
    eff = {**system, **changed}
    objs = objects(ms)
    shape = shapes(z)
    for o in objs:
        own = o["keys"]
        o["shape"] = shape.get(o["id"], {})
        setting = lambda k: own.get(k, values(eff.get(k, DEFAULTS.get(k, "?")))[0])  # noqa: E731
        o["settings"] = {k: setting(k) for k in ("layer_height", "wall_loops", "sparse_infill_density",
                                                    "sparse_infill_pattern", "enable_support", "brim_type",
                                                    "brim_width")}
        wrong = sorted(set(own) - b.OBJECT_KEYS - {"face_count"})
        if wrong:
            flags.append(f"{o['name']}: keys an object cannot hold {wrong}")
        for p in o["parts"]:
            if any(p["repairs"]):
                flags.append(f"{o['name']}/{p['name']}: mesh repaired {p['repairs']}")
        s = o["shape"]
        if not s:
            continue
        if abs(s["z0"]) > 0.05:
            flags.append(f"{o['name']}: lowest point at z {s['z0']}")
        if o["settings"]["enable_support"] == "0" and s["down_cm2"] > 1:
            flags.append(f"{o['name']}: support off over {s['down_cm2']} cm² of faces turned down (check overhangs)")
        if o["settings"]["sparse_infill_pattern"] == "lightning":
            flags.append(f"{o['name']}: lightning infill holds only the top")
    names = {o["id"]: o["name"] for o in objs}
    result = sliced(path, studio, printer, base, changed, filaments, cfg)
    # a project that does not slice is still checked for what its settings say
    made = [p["parts"] for p in result["plates"]] if result["ok"] else \
        b.plates_made(z, {**cfg, **{k: v for k, v in eff.items() if k in b.OBJECT_KEYS}}, machine).values()
    flags += b.counted(risk for parts in made for part in parts for risk in part.risks)
    costs = None if prices is None else []
    if prices is not None and result["ok"]:
        costs = b.cost((b.Project([], [b.Filament(f) for f in filaments]), [p["sliced"] for p in result["plates"]]),
                       **prices)
    for p in result.get("plates", []):
        flags += [f"plate {p['plate']}: {m}" for m in p.pop("misplaced")]
        del p["sliced"]
    return {"file": str(path), "printer": printer, "process": base, "filaments": filaments,
            "colours": cfg.get("filament_colour"), "bed": bed, "bed_heat": heats, "changed": changed,
            "changed_to_system_value": [k for k in changed if values(system.get(k)) == values(changed[k])],
            "plates": plates(ms, names), "objects": objs, "flags": flags,
            "slice": result, "cost": costs}


def show(r: dict) -> None:
    print(f"\n{Path(r['file']).name}: {r['printer']} / {r['process']} / {r['bed']} (bed {', '.join(r['bed_heat'])} °C)")
    print(f"  filaments: {', '.join(f'{f} {c}' for f, c in zip(r['filaments'], r['colours'] or []))}")
    print(f"  changed: {', '.join(f'{k} {v}' for k, v in r['changed'].items()) or 'nothing'}")
    if r["changed_to_system_value"]:
        print(f"  (same as the system value: {', '.join(r['changed_to_system_value'])})")
    sl = {p["plate"]: p for p in r["slice"].get("plates", [])}
    for pl in r["plates"]:
        s = sl.get(pl["plate"], {})
        t = f"{s['minutes'] // 60} h {s['minutes'] % 60:02d} min, {s['grams']:.1f} g" if s else "not sliced"
        if len(set(s.get("nozzles", {}).values())) > 1:
            t += " (" + ", ".join(f"f{i} nozzle {n}" for i, n in sorted(s["nozzles"].items())) + ")"
        print(f"  plate {pl['plate']} {pl['name']!r}: {t}{' ' + str(s['warnings']) if s.get('warnings') else ''}")
        for name in pl["objects"]:
            o = next(x for x in r["objects"] if x["name"] == name)
            st, sh = o["settings"], o["shape"]
            print(f"    {name:32s} {sh.get('size')} mm, stands on {sh.get('footprint_cm2')} cm²; "
                  f"layer {st['layer_height']} walls {st['wall_loops']} {st['sparse_infill_density']} "
                  f"{st['sparse_infill_pattern']} support {st['enable_support']} brim {st['brim_type']} "
                  f"{st['brim_width']}{'  own: ' + str(o['keys']) if o['keys'] else ''}")
        for line in b.counted(line for made in s.get("parts", []) for line in b.support_lines(made)):
            print(f"    {line}")
        for line in b.doubt_lines(s.get("parts", [])):
            print(f"  ? {line}")
    if any(made.doubts for s in sl.values() for made in s["parts"]):
        print(f"  ? {b.QUICK}")
    if not r["slice"]["ok"]:
        print(f"  does not slice: {r['slice']['why']}")
    for f in r["flags"]:
        print(f"  ! {f}")
    if r["cost"]:
        b.report_cost(r["cost"])
    elif r["cost"] is not None:
        print("  no cost: it takes the slice")


def plain(value) -> dict:
    """What the report holds beside JSON's own kinds, as a dictionary; a cost with its total."""
    return vars(value) | ({"total": value.total} if isinstance(value, b.Cost) else {})


def spool_prices(given: list[str]) -> float | dict[str, float] | None:
    """--spool-price as `cost` takes it: one price for all, or one a material."""
    if len(given) == 1 and "=" not in given[0]:
        return float(given[0])
    if any("=" not in g for g in given):
        raise ValueError("give one price for every filament, or each as MATERIAL=PRICE")
    return {m.strip(): float(p) for m, p in (g.rsplit("=", 1) for g in given)} or None


def price_options(ap: argparse.ArgumentParser) -> None:
    money = ap.add_argument_group("cost", "in the prices' own currency; what is not given is left out")
    money.add_argument("--spool-price", action="append", default=[], metavar="[MATERIAL=]PRICE",
                       help='a spool\'s, for every filament or for one ("Bambu PLA Basic=20"; give it again for more)')
    money.add_argument("--spool", type=float, default=1000.0, help="a spool's grams (default: 1000)")
    money.add_argument("--watts", type=float, help="the printer's mean draw while it prints")
    money.add_argument("--kwh-price", type=float, help="electricity, a kWh")
    money.add_argument("--hour-price", type=float, help="the machine, an hour of printing")
    money.add_argument("--failure", type=float, default=0.0, help="the share expected to fail, 0.05 for 5 %%")
    money.add_argument("--margin", type=float, default=0.0, help="the share added on top, 0.3 for 30 %%")


def prices_asked(ap: argparse.ArgumentParser, a: argparse.Namespace) -> dict | None:
    """`cost`'s arguments from the options, none where no price is given; what does not fit stops with its reason."""
    try:
        prices = {"spool_price": spool_prices(a.spool_price), "spool": a.spool, "watts": a.watts,
                  "kwh_price": a.kwh_price, "hour_price": a.hour_price, "failure": a.failure, "margin": a.margin}
    except ValueError as e:
        ap.error(f"--spool-price: {e}")
    try:
        b.cost(**prices)      # what does not fit stops before the slice
    except SystemExit as e:
        ap.error(str(e))
    if not a.spool_price and a.watts is None and a.hour_price is None:
        if a.failure or a.margin or a.spool != 1000.0:
            ap.error("--spool, --failure and --margin need a price: give --spool-price, --watts and --kwh-price, or --hour-price")
        return None
    return prices


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("projects", nargs="+", type=Path)
    ap.add_argument("--json", action="store_true", help="one JSON line a project")
    ap.add_argument("--studio", type=Path, help="Bambu Studio's command line (default: this machine's)")
    ap.add_argument("--profiles", type=Path, help="its profiles/BBL folder (default: this machine's)")
    price_options(ap)
    a = ap.parse_args()
    prices = prices_asked(ap, a)
    mac = sys.platform == "darwin"
    studio = b.Studio(a.studio or (MAC / "MacOS/BambuStudio" if mac else LINUX / "AppRun"),
                      a.profiles or (MAC / "Resources/profiles/BBL" if mac else LINUX / "resources/profiles/BBL"))
    for path in a.projects:
        r = review(path, studio, prices)
        print(json.dumps(r, ensure_ascii=False, default=plain)) if a.json else show(r)


if __name__ == "__main__":
    main()
