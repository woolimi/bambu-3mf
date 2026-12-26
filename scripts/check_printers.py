#!/usr/bin/env python3
"""Every printer Bambu Studio ships, built and sliced: which pass, with what time and weight, and why the rest do not.

Run it again after each Bambu Studio upgrade, and read the table's diff. For each machine profile (a printer and
a nozzle size) a small part is built and sliced with the printer's default process and one material; where a
printer holds more than one nozzle, a two-colour object follows, each colour assigned a nozzle of its own and
checked to have run through it. The settings are the studio's own, so a time or a weight that moved between two
runs is the studio's change.

    python3 scripts/check_printers.py                          # all of them, into docs/printers.md
    python3 scripts/check_printers.py H2C "A1 mini 0.4"        # those whose name holds one of these, to the screen
    python3 scripts/check_printers.py --material "Bambu PETG Basic" --out petg.md

Exits 1 when a printer fails.
"""
from __future__ import annotations

import argparse
import re
import sys
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "templates"), str(HERE)]
import bambu3mf as b  # noqa: E402
from review_3mf import LINUX, MAC  # noqa: E402

TABLE = HERE.parent / "docs" / "printers.md"
# slices at a time, at most: each takes a core and the memory of a studio
JOBS = 4
# the part, mm: a plate, and the second colour's blocks standing on it
PLATE = ((0, 0, 0), (40, 40, 3.2))
BLOCKS = (((5, 5, 3.2), (15, 15, 4.8)), ((25, 25, 3.2), (35, 35, 4.8)))


@dataclass
class Row:
    printer: str
    process: str = ""
    filament: str = ""
    one: str = ""
    two: str = ""
    failures: list[str] = field(default_factory=list)


def box(lo: tuple, hi: tuple) -> np.ndarray:
    """An axis-aligned box's triangles, facing out."""
    corners = np.array([[(lo, hi)[i >> k & 1][k] for k in range(3)] for i in range(8)], float)
    faces = [(0, 2, 3), (0, 3, 1), (4, 5, 7), (4, 7, 6), (0, 1, 5), (0, 5, 4),
             (2, 6, 7), (2, 7, 3), (0, 4, 6), (0, 6, 2), (1, 3, 7), (1, 7, 5)]
    return corners[np.array(faces)]


def two_nozzles(machine: dict) -> list[tuple]:
    """The pairs of nozzles to try two colours on: none on a printer of one."""
    kinds = b.nozzle_kinds(machine)
    count = sum(k.count(b.NOZZLE_KIND) for k in kinds)
    pairs = [("left", "right")] if len(kinds) == 2 else []
    if count > len(kinds):
        # the last two, which the studio would not pick by itself
        pairs.append((count - 2, count - 1))
    return pairs


def time_and_weight(s: b.Sliced) -> str:
    return f"{int(s.minutes)} min {round(s.minutes % 1 * 60):02d} s, {s.grams:.2f} g"


def check(printer: str, material: str, studio: b.Studio, work: Path) -> Row:
    """One printer built and sliced; what stops it is written down, not raised."""
    row = Row(printer)
    out = work / f"{printer}.3mf"
    plate, blocks = work / "plate.stl", work / "blocks.stl"

    def attempt(parts: list[b.Part], filaments: list[b.Filament]) -> b.Sliced | None:
        project = b.Project([b.Plate("check", parts)], filaments, printer=printer)
        try:
            return b.build(project, studio, out)[0]
        except (SystemExit, Exception) as e:  # noqa: BLE001 - the table takes the reason, whatever it is
            row.failures.append(" ".join(str(e).split())[-300:] or repr(e))
            return None

    try:
        named = b.resolved(b.Project([], [b.Filament(material)], printer=printer), studio)
    except (SystemExit, Exception) as e:  # noqa: BLE001 - as above
        row.failures.append(f"{type(e).__name__}: {e}"[:300] if isinstance(e, Exception) else str(e)[:300])
        return row
    row.process, row.filament = named.base_process, named.filaments[0].profile
    one = attempt([b.Part(plate)], [b.Filament(material)])
    row.one = time_and_weight(one) if one else "fails"
    results = []
    for first, second in two_nozzles(b.flattened(studio, "machine", printer)):
        two = attempt([b.Part(plate, 1, together=1), b.Part(blocks, 2, together=1)],
                      [b.Filament(material, "#FFFFFF", first), b.Filament(material, "#000000", second)])
        asked = {1: first, 2: second} if isinstance(first, int) else {1: 0, 2: 1}
        if two and two.nozzles != asked:
            row.failures.append(f"nozzles {first} and {second} asked for, {two.nozzles} used")
            two = None
        results.append(f"{first} + {second}: {time_and_weight(two) if two else 'fails'}")
    row.two = "<br>".join(results)
    return row


def studio_version(project: Path) -> str:
    """The version the studio signs a project with."""
    with zipfile.ZipFile(project) as z:
        text = "".join(z.read(n).decode() for n in ("3D/3dmodel.model", "Metadata/slice_info.config"))
    found = re.search(r"BambuStudio-([\d.]+)|X-BBL-Client-Version\" value=\"([\d.]+)", text)
    return next(v for v in found.groups() if v) if found else "of unknown version"


def table(rows: list[Row], material: str, version: str) -> str:
    passed = sum(not r.failures for r in rows)
    lines = ["# Printers", "",
             f"Bambu Studio {version}, {material}: {passed} of {len(rows)} machine profiles build and slice. "
             "Written by `scripts/check_printers.py`.", "",
             "One colour is a 40 x 40 x 3.2 mm plate with the printer's default process; two colours add two blocks "
             "on it in a second filament, each filament assigned the nozzle named.", "",
             "| Machine profile | Default process | Filament preset | One colour | Two colours, by nozzle | Result |",
             "|---|---|---|---|---|---|"]
    lines += [f"| {r.printer} | {r.process} | {r.filament} | {r.one} | {r.two or '-'} | "
              f"{'; '.join(r.failures).replace('|', '/') or 'pass'} |" for r in rows]
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("printers", nargs="*", help="parts of machine profile names (default: all)")
    ap.add_argument("--material", default="Bambu PLA Basic")
    ap.add_argument("--out", type=Path, help=f"the table's file (default: {TABLE.name} in docs/ when all are checked)")
    ap.add_argument("--jobs", type=int, default=JOBS, choices=range(1, JOBS + 1), help="slices at a time")
    ap.add_argument("--studio", type=Path, help="Bambu Studio's command line (default: this machine's)")
    ap.add_argument("--profiles", type=Path, help="its profiles/BBL folder (default: this machine's)")
    a = ap.parse_args()
    mac = sys.platform == "darwin"
    studio = b.Studio(a.studio or (MAC / "MacOS/BambuStudio" if mac else LINUX / "AppRun"),
                      a.profiles or (MAC / "Resources/profiles/BBL" if mac else LINUX / "resources/profiles/BBL"))
    names = [n for n in b.printers(studio) if not a.printers or any(p.lower() in n.lower() for p in a.printers)]
    if not names:
        ap.error(f"no printer named like {', '.join(a.printers)}")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        b.write_tris(box(*PLATE), work / "plate.stl")
        b.write_tris(np.concatenate([box(*block) for block in BLOCKS]), work / "blocks.stl")
        rows = []
        with ThreadPoolExecutor(a.jobs) as pool:
            for row in pool.map(lambda n: check(n, a.material, studio, work), names):
                rows.append(row)
                print(f"{row.printer}: {'; '.join(row.failures) or 'pass'}", file=sys.stderr)
        built = sorted(work.glob("*.3mf"))
        text = table(rows, a.material, studio_version(built[0]) if built else "of unknown version")
    out = a.out or (TABLE if not a.printers and a.material == ap.get_default("material") else None)
    if out:
        out.write_text(text, encoding="utf-8")
        print(f"wrote {out}", file=sys.stderr)
    else:
        print(text, end="")
    sys.exit(any(r.failures for r in rows))


if __name__ == "__main__":
    main()
