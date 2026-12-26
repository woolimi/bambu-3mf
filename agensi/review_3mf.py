"""What a Bambu Studio project (.3mf) will print with: the settings the studio's window takes from it, each part's
own settings, shape and support, flags on what to look at, the time and weight of every plate, and what it costs.

    python3 review_3mf.py project.3mf [more.3mf ...] [--json] [--studio PATH]
    python3 review_3mf.py project.3mf --spool-price 20 --watts 150 --kwh-price 0.3 --hour-price 0.5

A flag marks a plate the printer does not take, a preset of another printer, a filament on a nozzle that cannot print
it, a key a part cannot hold, a repaired mesh, a part that may lift off the bed or fall over, and support off over
downward faces. The time of a plate of two filaments or more leaves its prime tower out.
"""
from __future__ import annotations

import argparse
import json
import tempfile
import xml.etree.ElementTree as ET
import zipfile
import zlib
from pathlib import Path

import bambu3mf as b
import locate as at
import review_3mf as r

SETTINGS = "Metadata/project_settings.config"


def system_presets(cfg: dict, studio: b.Studio) -> list[str]:
    """Names the system presets under the reader's own ones in `cfg`, as a slice needs a preset the studio ships.
    Returns what that leaves out."""
    notes = []
    printer = cfg.get("printer_settings_id", "")
    filaments = cfg.get("filament_settings_id") or []
    parents = list(cfg.get("inherits_group") or [])
    parents += [""] * (len(filaments) + 2 - len(parents))
    changed = list(cfg.get("different_settings_to_system") or [])
    changed += [""] * (len(filaments) + 2 - len(changed))
    names = [("machine", printer, parents[-1], changed[-1])]
    names += [("filament", f, parents[i], changed[i]) for i, f in enumerate(filaments, start=1)]
    system = []
    for kind, name, parent, keys in names:
        word = "printer" if kind == "machine" else kind
        if name not in b.presets(studio, kind):
            if parent not in b.presets(studio, kind):
                raise SystemExit(f"its {word} preset {name!r} is not one Bambu Studio ships for Bambu Lab printers: open "
                                 f"the project in Bambu Studio, choose a system {word} preset and save it")
            notes.append(f"{word} preset {name!r} is read as {parent!r}, which it is made from")
            name = parent
        if keys:
            notes.append(f"{name}: the project changes {keys.replace(';', ', ')}; the slice here does not")
        system.append(name)
    cfg["printer_settings_id"], cfg["filament_settings_id"] = system[0], system[1:]
    return notes


def reviewed(path: Path, studio: b.Studio, prices: dict | None = None) -> dict:
    if not path.is_file():
        raise SystemExit(f"no file {path}: correct the path")
    if not zipfile.is_zipfile(path):
        raise SystemExit(f"{path} is not a 3MF: give a project saved by Bambu Studio")
    with zipfile.ZipFile(path) as z:
        if SETTINGS not in z.namelist():
            raise SystemExit(f"{path} holds shapes but no Bambu Studio settings: open it in Bambu Studio, choose the "
                             "printer and filaments, and save the project")
    wrong = ""
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / path.name
        try:
            with zipfile.ZipFile(path) as z:
                files = [(item, z.read(item)) for item in z.infolist()]
            cfg = json.loads(next(data for item, data in files if item.filename == SETTINGS))
            notes = system_presets(cfg, studio)
            with zipfile.ZipFile(copy, "w", zipfile.ZIP_DEFLATED) as z:
                for item, data in files:
                    z.writestr(item, json.dumps(cfg).encode() if item.filename == SETTINGS else data)
            out = r.review(copy, studio, prices)
        except SystemExit as e:
            wrong = str(e)
        except (KeyError, AttributeError, ValueError, StopIteration, ET.ParseError, zipfile.BadZipFile,
                zlib.error) as e:
            wrong = (f"damaged, or not laid out as Bambu Studio saves a project ({type(e).__name__}: {e}): open it in Bambu "
                     "Studio, save it as a project and review that file")
    # raised once the folder is gone: Windows cannot remove the copy while an exception holds it open
    if wrong:
        raise SystemExit(f"{path.name}: {wrong}")
    out["file"] = str(path)
    out["flags"] = notes + out["flags"]
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="What a Bambu Studio project (.3mf) will print with, flagged and sliced.")
    ap.add_argument("projects", nargs="+", type=Path)
    ap.add_argument("--json", action="store_true", help="one JSON line a project")
    ap.add_argument("--studio", type=Path, help="Bambu Studio's .app, folder or program (default: its usual place)")
    r.price_options(ap)
    a = ap.parse_args()
    prices = r.prices_asked(ap, a)
    studio = at.find_studio(a.studio)
    for path in a.projects:
        out = reviewed(path.expanduser(), studio, prices)
        print(json.dumps(out, ensure_ascii=False, default=r.plain)) if a.json else r.show(out)


if __name__ == "__main__":
    main()
