import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "templates"), str(ROOT / "scripts")]

import bambu3mf as b  # noqa: E402

APP = Path("/Applications/BambuStudio.app/Contents")


@pytest.fixture(scope="session")
def studio():
    """The studio on this machine."""
    if not APP.is_dir():
        pytest.skip("Bambu Studio is not installed")
    return b.Studio(APP / "MacOS/BambuStudio", APP / "Resources/profiles/BBL")


@pytest.fixture
def shelf(tmp_path):
    """A studio of a few made-up profiles, whose names say nothing of the printer they fit."""
    profiles = tmp_path / "BBL"

    def add(kind, name, file=None, **own):
        path = profiles / kind / f"{file or name}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"name": name, "type": kind, "instantiation": "true", **own}))

    add("machine", "One", type="machine_model",
        not_support_bed_type="Cool Plate;Smooth PEI Plate / High Temp Plate")
    add("machine", "base", instantiation="false", default_print_profile="Std @Z")
    for size in ("0.4", "0.6"):
        add("machine", f"One {size}", inherits="base", printer_model="One", nozzle_diameter=[size])
    add("machine", "Bare 0.4", nozzle_diameter=["0.4"])
    add("process", "Std @Z", compatible_printers=["One 0.4"])
    add("process", "Fine @Q", compatible_printers=["One 0.4"])
    add("filament", "PLA @root", instantiation="false", compatible_printers=["One 0.4"])
    add("filament", "PLA @Y", inherits="PLA @root")
    add("filament", "PLA @One 0.4", compatible_printers=["One 0.6"])
    add("filament", "PA/PET @Y", file="maker/PA PET @Y", compatible_printers=["One 0.4"])
    add("filament", "Twin @1", compatible_printers=["One 0.4"])
    add("filament", "Twin @2", compatible_printers=["One 0.4"])
    return b.Studio(tmp_path / "app", profiles)
