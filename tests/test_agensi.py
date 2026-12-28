"""The Agensi package: what goes into each script, what it says when something is missing, and a project made and
reviewed by the scripts alone."""
import argparse
import ast
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import zipfile

import numpy as np
import pytest

import bambu3mf as b
import build_agensi as g
import check_printers as c
from conftest import ROOT

MODULE = ROOT / "templates/bambu3mf.py"
SCRIPTS = ("make_3mf.py", "review_3mf.py")


@pytest.fixture(scope="session")
def package(tmp_path_factory):
    out = tmp_path_factory.mktemp("agensi")
    g.build(out)
    return out


def loaded(path):
    spec = importlib.util.spec_from_file_location(f"packaged_{path.stem}", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="session")
def make(package):
    """make_3mf.py of the package, loaded."""
    return loaded(package / "make_3mf.py")


@pytest.fixture(scope="session")
def review(package):
    return loaded(package / "review_3mf.py")


def statements(source):
    """Each named top-level statement's source, from its decorators on."""
    lines, out = source.splitlines(), {}
    for node in ast.parse(source).body:
        names = g.defined(node)
        first = min([node.lineno, *(d.lineno for d in getattr(node, "decorator_list", []))])
        out.update({n: "\n".join(lines[first - 1:node.end_lineno]) for n in names})
    return out


def differences(script, module):
    """What stands in a script's bambu3mf part and not in the module, and what the script names but lacks."""
    here = statements(script.split("# ---- bambu3mf ----")[1].split("# ---- locate ----")[0])
    there = statements(module)
    tree = ast.parse(script)
    used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    used |= {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)
             and isinstance(n.value, ast.Name) and n.value.id == "b"}
    return ([n for n, text in here.items() if there.get(n) != text]
            + [n for n in there if n in used and n not in statements(script)])


@pytest.mark.parametrize("name", SCRIPTS)
def test_the_module_in_a_script_is_the_repos(package, name):
    script, module = (package / name).read_text(), MODULE.read_text()
    assert differences(script, module) == []
    assert differences(script.replace('own.get("inherits")', "None"), module) == ["flattened"]
    assert "presets" in differences(script.replace("def presets(", "def gone("), module)


def test_the_package_keeps_to_the_marketplaces_rules(package):
    files = list(package.iterdir())
    assert {f.name for f in files} == {"SKILL.md", "LISTING.md", *SCRIPTS}
    assert sum(f.stat().st_size for f in files) < 5e6
    for text in ((package / n).read_text() for n in ("SKILL.md", "LISTING.md")):
        assert not re.search(r"https?://|github|woolimi", text, re.I)
    for name in SCRIPTS:
        assert not re.search(r"https?://(?!schemas\.)|github|references/|import (bambu3mf|locate|review_3mf)\b",
                             (package / name).read_text(), re.I)


def test_every_field_is_in_the_skill(package, make):
    skill = (package / "SKILL.md").read_text()
    for field in {*make.PROJECT, *make.PLATE, *make.PART, *make.FILAMENT}:
        assert f"`{field}`" in skill or f'"{field}"' in skill, field


@pytest.mark.parametrize("name", SCRIPTS)
def test_a_missing_numpy_is_named(package, name):
    code = ("import sys, runpy; sys.modules['numpy'] = None; "
            f"runpy.run_path({str(package / name)!r}, run_name='__main__')")
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert done.returncode == 1 and "-m pip install numpy" in done.stderr and "Traceback" not in done.stderr


@pytest.mark.parametrize("app, profiles", [
    ("BambuStudio.app/Contents/MacOS/BambuStudio", "BambuStudio.app/Contents/Resources/profiles/BBL"),
    ("Bambu Studio/bambu-studio.exe", "Bambu Studio/resources/profiles/BBL"),
    ("squashfs-root/AppRun", "squashfs-root/resources/profiles/BBL"),
    ("usr/bin/bambu-studio", "usr/share/BambuStudio/profiles/BBL")])
def test_the_studio_is_found_from_its_folder_or_its_program(make, tmp_path, app, profiles):
    (tmp_path / app).parent.mkdir(parents=True)
    (tmp_path / app).touch()
    (tmp_path / profiles / "machine").mkdir(parents=True)
    want = make.Studio(tmp_path / app, tmp_path / profiles)
    assert make.find_studio(tmp_path / app) == want
    assert make.find_studio(tmp_path / app.split("/")[0]) == want


@pytest.mark.parametrize("platform, words", [("darwin", "brew install"), ("win32", "winget install"),
                                             ("linux", "--appimage-extract")])
def test_a_missing_studio_says_what_to_install(make, monkeypatch, tmp_path, platform, words):
    monkeypatch.setattr(make.sys, "platform", platform)
    monkeypatch.setitem(make.PLACES, platform, [tmp_path])
    with pytest.raises(SystemExit) as stop:
        make.find_studio(None)
    assert words in str(stop.value) and "--studio" in str(stop.value) and str(tmp_path) in str(stop.value)


def test_a_packed_appimage_is_to_be_unpacked(make, tmp_path):
    with pytest.raises(SystemExit, match="--appimage-extract"):
        make.find_studio(tmp_path / "Bambu_Studio.AppImage")


CUBE = [[(0, 0, 0), (0, 9, 0), (9, 0, 0)], [(0, 0, 0), (9, 0, 0), (0, 0, 9)],
        [(0, 0, 0), (0, 0, 9), (0, 9, 0)], [(9, 0, 0), (0, 9, 0), (0, 0, 9)]]


def ascii_stl(path, tris):
    path.write_text("solid x\n" + "".join("facet normal 0 0 0\nouter loop\n" + "".join(
        "vertex {} {} {}\n".format(*corner) for corner in t) + "endloop\nendfacet\n" for t in tris) + "endsolid x\n")


def test_an_ascii_stl_goes_in_as_a_binary_one(make, tmp_path):
    ascii_stl(tmp_path / "a.stl", CUBE)
    binary = make.mesh(tmp_path / "a.stl", tmp_path / "work")
    assert binary.name == "a.stl"
    assert np.array_equal(b.read_tris(binary), np.array(CUBE, float))


@pytest.mark.parametrize("data, words", [
    (b"solid x\nfacet\nvertex 1 2 3\n", "cut short"), (b"ISO-10303-21;", "binary STL, in millimetres"),
    (b" " * 80 + bytes(4), "no triangles")])
def test_an_unreadable_stl_is_refused(make, tmp_path, data, words):
    (tmp_path / "a.stl").write_bytes(data)
    with pytest.raises(SystemExit, match=words):
        make.mesh(tmp_path / "a.stl", tmp_path / "work")


@pytest.fixture
def parts(tmp_path):
    b.write_tris(c.box(*c.PLATE), tmp_path / "plate.stl")
    b.write_tris(np.concatenate([c.box(*block) for block in c.BLOCKS]), tmp_path / "blocks.stl")
    return tmp_path


@pytest.mark.parametrize("project, words", [
    ('{"parts": [', "not JSON: line 1"),
    ("[]", "write an object with printer"),
    ('{"part": []}', "no field 'part', did you mean 'parts'"),
    ("{}", 'give "parts" for one plate'),
    ('{"parts": []}', "one entry or more"),
    ('{"parts": [{}]}', '"stl" is missing'),
    ('{"parts": [{"stl": "gone.stl"}]}', "correct the part's \"stl\""),
    ('{"parts": [{"stl": "plate.stl", "count": 0}]}', "whole number from 1"),
    ('{"parts": [{"stl": "plate.stl", "count": 2, "at": [1, 2]}]}', "once for each copy"),
    ('{"parts": [{"stl": "plate.stl", "down": "bottom"}]}', "write one of"),
    ('{"parts": [{"stl": "plate.stl", "down": [0, 0, 0]}]}', "no direction"),
    ('{"parts": [{"stl": "plate.stl", "settings": {"brim_wdth": 3}}]}', "did you mean 'brim_width'"),
    ('{"parts": [{"stl": "plate.stl"}], "filaments": [{"colour": "red"}]}', "#RRGGBB"),
    ('{"parts": [{"stl": "plate.stl"}], "process": {"wall_loops": [3]}}', "takes one value"),
    ('{"parts": [{"stl": "plate.stl"}], "printer": "P9"}', "Bambu Lab P2S 0.4 nozzle"),
])
def test_a_wrong_definition_names_what_to_change(make, studio, parts, project, words):
    with pytest.raises(SystemExit) as stop:
        make.project_of(project, parts, studio, parts / "work")
    assert words in str(stop.value)


@pytest.mark.parametrize("said, name", [
    ("P2S", "Bambu Lab P2S 0.4 nozzle"), ("a1 mini 0.6", "Bambu Lab A1 mini 0.6 nozzle"),
    ("Bambu Lab X1C", "Bambu Lab X1 Carbon 0.4 nozzle"), ("Bambu Lab H2D Pro 0.8 nozzle",) * 2])
def test_a_printer_goes_by_what_it_is_called(make, studio, said, name):
    assert make.printer_name(said, studio) == name


def test_a_definition_becomes_a_project(make, studio, parts):
    text = json.dumps({"bed": "Smooth PEI Plate", "process": {"enable_support": True, "wall_loops": 4, "layer_height": 0.16},
                       "filaments": [{}, {"material": "Bambu PETG HF", "colour": "#000000"}],
                       "plates": [{"name": "one", "parts": [{"stl": "plate.stl", "count": 3, "down": "+x"}]},
                                  {"parts": [{"stl": "blocks.stl", "filament": 2, "at": [100, 90]}], "tower": [30, 180]}]})
    project = make.project_of(text, parts, studio, parts / "work")
    assert (project.printer, project.bed_type) == ("Bambu Lab P2S 0.4 nozzle", "High Temp Plate")
    assert project.process == {"enable_support": "1", "wall_loops": "4", "layer_height": "0.16"}
    assert [f.profile for f in project.filaments] == ["Bambu PLA Basic", "Bambu PETG HF"]
    one, two = project.plates
    assert [p.down for p in one.parts] == [(1.0, 0.0, 0.0)] * 3
    assert (one.name, two.name, two.parts[0].at, two.tower) == ("one", "2", (100.0, 90.0), (30.0, 180.0))


@pytest.mark.parametrize("own, words", [
    ({"process": {"wall_lops": 3}}, "did you mean 'wall_loops'"),
    ({"process": {"wall_loops": "four"}}, "wall_loops does not take 'four'"),
    ({"process": {"sparse_infill_pattern": "gyriod"}}, "does not take 'gyriod', the studio would print with"),
    ({"process": {"nozzle_temperature": 230}}, "nozzle_temperature belongs to the printer or the filament"),
    ({"settings": {"seam_position": "Back"}}, "plate settings: seam_position does not take 'Back'")])
def test_a_value_the_studio_would_replace_is_refused(make, studio, parts, own, words):
    settings = own.pop("settings", {})
    text = json.dumps({"parts": [{"stl": "plate.stl", "settings": settings}], **own})
    with pytest.raises(SystemExit) as stop:
        make.check_values(make.project_of(text, parts, studio, parts / "work"), studio, parts / "values")
    assert words in str(stop.value)


def test_the_solid_infill_patterns_are_in_the_skill(make):
    [line] = [n for n in (ROOT / "agensi" / "SKILL.md").read_text().splitlines() if "At 100% density" in n]
    assert set(re.findall(r"`([^`]+)`", line.split("At 100% density")[1])) == set(make.SOLID_PATTERNS)


def test_solid_infill_is_refused_with_a_pattern_that_does_it(make, studio, parts):
    def values(part, work, **own):
        text = json.dumps({"parts": [{"stl": "plate.stl", "settings": part}], **own})
        make.check_values(make.project_of(text, parts, studio, parts / "work"), studio, parts / work)

    with pytest.raises(SystemExit) as stop:
        values({"sparse_infill_density": "100%"}, "grid")
    assert "plate settings: sparse_infill_density 100%" in str(stop.value)
    assert "sparse_infill_pattern to 'zig-zag'" in str(stop.value)
    for k, pattern in enumerate(make.SOLID_PATTERNS):
        values({"sparse_infill_density": "100%", "sparse_infill_pattern": pattern}, f"part{k}")
    with pytest.raises(SystemExit) as stop:
        values({}, "spelt", process={"sparse_infill_density": "100.0%"})
    assert "process: sparse_infill_density 100%" in str(stop.value)
    # the pattern may be the project's
    values({"sparse_infill_density": "100%"}, "process", process={"sparse_infill_pattern": "zig-zag"})


@pytest.mark.parametrize("own, words", [
    ({"bed": "Cool Plate"}, 'To fix it: change "bed"'),
    ({"bed": "Foo"}, 'To fix it: change "bed"'),
    ({"bed": "Cool Plate", "printer": "X1C", "filaments": [{"material": "Bambu PETG Basic"}]}, 'or the filament\'s "material"'),
    ({"filaments": [{"material": "PLA"}]}, '"material" (or "base_process")'),
    ({"filaments": [{"material": "PLA @nowhere"}]}, 'without its "@..."'),
    ({"base_process": "Fine @nowhere"}, 'change "base_process"'),
    ({"filaments": [{"nozzle": "left"}]}, 'remove "nozzle"'),
    ({"printer": "H2D", "filaments": [{"nozzle": "middle"}]}, 'change the filaments\' "nozzle"'),
    ({"printer": "H2D", "filaments": [{"material": "Bambu TPU 85A"}]}, 'To fix it: change the filament\'s "material"'),
    ({"parts": [{"stl": "open.stl"}]}, "repair that STL")])
def test_a_refusal_of_the_module_says_what_to_change(package, studio, parts, own, words):
    b.write_tris(b.read_tris(parts / "plate.stl")[:-1], parts / "open.stl")
    done = alone(package / "make_3mf.py", "-", stdin=json.dumps({"parts": [{"stl": "plate.stl"}], **own}), cwd=parts)
    assert done.returncode == 1 and words in done.stderr, done.stderr


def test_a_definition_that_is_not_utf8_is_refused(package, studio, tmp_path):
    (tmp_path / "p.json").write_text("{}", encoding="utf-16")
    script = package / "make_3mf.py"
    with open(tmp_path / "p.json", "rb") as f:
        sent = subprocess.run([sys.executable, "-I", script, "-"], stdin=f, cwd=tmp_path, capture_output=True, text=True)
    for done in (alone(script, "p.json", cwd=tmp_path), sent):
        assert done.returncode == 1 and "save it as UTF-8" in done.stderr and "Traceback" not in done.stderr


def test_a_part_too_large_is_measured_against_the_bed(make, studio, parts):
    b.write_tris(b.read_tris(parts / "plate.stl") * 20, parts / "large.stl")
    done = alone(make.__file__, "-", stdin='{"parts": [{"stl": "large.stl"}]}', cwd=parts)
    assert done.returncode == 1 and "prints 256 x 256 x 256 mm" in done.stderr and "large lies" in done.stderr
    assert "plan()" not in done.stderr
    assert not (parts / "project.3mf").exists()


def alone(script, *args, cwd, stdin=None):
    """A script run with nothing of the repo to import: -I leaves out its folder, the current one and PYTHONPATH."""
    return subprocess.run([sys.executable, "-I", str(script), *args], cwd=cwd, input=stdin, capture_output=True, text=True)


@pytest.mark.parametrize("version", ["3.9", "3.10", "3.11"])
def test_the_scripts_are_written_for_the_oldest_python(package, version):
    """Compiled by one itself: a newer one takes what it does not."""
    asked = [[p] for p in (f"python{version}", "/usr/bin/python3") if shutil.which(p)]
    old = next((p for [p] in asked if subprocess.run([p, "-c", "import sys; print('%d.%d' % sys.version_info[:2])"],
                                                     capture_output=True, text=True).stdout.strip() == version), None)
    if not old:
        pytest.skip(f"Python {version} is not installed")
    files = [*package.rglob("*.py"), *(ROOT / "templates").glob("*.py"), *(ROOT / "scripts").glob("*.py")]
    done = subprocess.run([old, "-c", "import sys; [compile(open(f, encoding='utf-8').read(), f, 'exec') for f in sys.argv[1:]]", *files],
                          capture_output=True, text=True)
    assert files and done.returncode == 0, done.stderr


@pytest.mark.parametrize("printer, name", [("P2S", "Bambu Lab P2S 0.4 nozzle"),
                                           ("A1 mini", "Bambu Lab A1 mini 0.4 nozzle")])
def test_the_scripts_alone_make_and_review_a_project(package, studio, parts, printer, name):
    (parts / "two.json").write_text(json.dumps({
        "printer": printer, "process": {"wall_loops": 4},
        "parts": [{"stl": "plate.stl"}, {"stl": "blocks.stl", "count": 2, "settings": {"brim_type": "no_brim"}}]}))
    made = alone(package / "make_3mf.py", "two.json", cwd=parts)
    assert made.returncode == 0, made.stderr
    assert re.search(r"plate 1: \d+ h \d\d min, [\d.]+ g", made.stdout) and f"{name} / 0.20mm Standard" in made.stdout
    seen = alone(package / "review_3mf.py", "two.3mf", "--json", cwd=parts)
    assert seen.returncode == 0, seen.stderr
    review = json.loads(seen.stdout)
    assert (review["printer"], review["changed"]) == (name, {"wall_loops": "4"})
    assert review["slice"]["ok"] and len(review["objects"]) == 3


def prism(outline, triangles, depth):
    """An (x, z) outline that runs counterclockwise, and its triangles, drawn out along +y."""
    near, far = ([(x, y, z) for x, z in outline] for y in (0, depth))
    sides = [t for i in range(len(outline)) for j in [(i + 1) % len(outline)]
             for t in ((near[i], near[j], far[j]), (near[i], far[j], far[i]))]
    return np.array([[near[i] for i in t] for t in triangles] + [[far[i] for i in t[::-1]] for t in triangles] + sides,
                    float)


# a post of 10 x 10 x 60 mm with an arm out to x = 40 on top
ARM = prism([(0, 0), (10, 0), (10, 60), (40, 60), (40, 66), (0, 66)], [(0, 1, 2), (0, 2, 5), (2, 3, 4), (2, 4, 5)], 10)


def test_the_scripts_alone_tell_risks_support_and_cost(package, studio, parts):
    b.write_tris(ARM, parts / "arm.stl")
    (parts / "arm.json").write_text(json.dumps({
        "process": {"enable_support": True}, "parts": [{"stl": "arm.stl", "settings": {"brim_type": "no_brim"}}]}))
    made = alone(package / "make_3mf.py", "arm.json", cwd=parts)
    assert made.returncode == 0, made.stderr
    prices = ("--spool-price", "20", "--hour-price", "0.5")
    seen = alone(package / "review_3mf.py", "arm.3mf", *prices, cwd=parts)
    assert seen.returncode == 0, seen.stderr
    for text in (made.stdout, seen.stdout):
        assert re.search(r"^ *! .*arm.*brim", text, re.M) and "arm: support" in text, text
    assert re.search(r"^total: 0\.\d+", seen.stdout, re.M)
    data = json.loads(alone(package / "review_3mf.py", "arm.3mf", "--json", *prices, cwd=parts).stdout)
    [part] = data["slice"]["plates"][0]["parts"]
    assert part["risks"] and sum(part["support"].values()) > 0 and part["under"] and data["cost"][0]["total"] > 0
    wrong = alone(package / "review_3mf.py", "arm.3mf", "--spool-price", "-1", cwd=parts)
    assert wrong.returncode == 2 and "Traceback" not in wrong.stderr


def test_the_price_options_are_in_the_skill(package, review):
    options = argparse.ArgumentParser(add_help=False)
    review.price_options(options)
    skill = (package / "SKILL.md").read_text()
    for option in options._option_string_actions:
        assert re.search(rf"{option}(?![\w-])", skill), option


SETTINGS = "Metadata/project_settings.config"


@pytest.fixture
def saved(studio, parts):
    """Writes a built project again with other settings, or other files, as `name`."""
    b.build(b.Project([b.Plate("one", [b.Part(parts / "plate.stl")])], [b.Filament("Bambu PLA Basic")]), studio,
            parts / "p.3mf")
    with zipfile.ZipFile(parts / "p.3mf") as z:
        files = {n: z.read(n) for n in z.namelist()}

    def write(name, other=None, **own):
        cfg = json.dumps({**json.loads(files[SETTINGS]), **own}).encode()
        with zipfile.ZipFile(parts / name, "w") as z:
            for n, data in {**files, SETTINGS: cfg, **(other or {})}.items():
                z.writestr(n, data)
        return parts / name
    return write


def test_a_project_of_the_persons_own_presets_is_read_by_what_they_are_made_from(package, saved, parts):
    parents = ["0.20mm Standard @BBL P2S", "Bambu PLA Basic @BBL P2S", "Bambu Lab P2S 0.4 nozzle"]
    saved("own.3mf", filament_settings_id=["Mine"], printer_settings_id="Shop", inherits_group=parents,
          different_settings_to_system=["", "nozzle_temperature", "machine_start_gcode"])
    seen = alone(package / "review_3mf.py", "own.3mf", "--json", cwd=parts)
    review = json.loads(seen.stdout)
    assert (review["printer"], review["filaments"]) == (parents[2], [parents[1]])
    said = "\n".join(review["flags"])
    for words in ("filament preset 'Mine' is read as", "printer preset 'Shop' is read as", "changes nozzle_temperature",
                  "changes machine_start_gcode"):
        assert words in said
    saved("orphan.3mf", filament_settings_id=["Mine"], inherits_group=["", "", ""])
    seen = alone(package / "review_3mf.py", "orphan.3mf", cwd=parts)
    assert seen.returncode == 1 and "choose a system filament preset" in seen.stderr


def test_presets_are_matched_filament_by_filament(review, studio):
    pla, printer = "Bambu PLA Basic @BBL P2S", "Bambu Lab P2S 0.4 nozzle"
    cfg = {"printer_settings_id": printer, "filament_settings_id": [pla, "Mine"],
           "inherits_group": ["", "", "Bambu PETG HF @BBL P2S 0.4 nozzle", ""]}
    [note] = review.system_presets(cfg, studio)
    assert "'Mine'" in note and cfg["filament_settings_id"] == [pla, "Bambu PETG HF @BBL P2S 0.4 nozzle"]
    # a project of system presets alone may leave both lists out
    cfg = {"printer_settings_id": printer, "filament_settings_id": [pla, pla]}
    assert review.system_presets(cfg, studio) == [] and cfg["filament_settings_id"] == [pla, pla]


def test_a_damaged_project_is_refused_in_one_line(package, saved, parts):
    saved("cut.3mf", {"3D/3dmodel.model": b"<model><resources>"})
    path = saved("flip.3mf")
    data = bytearray(path.read_bytes())
    data[data.index(b"PK\x03\x04") + 80] ^= 0xFF
    path.write_bytes(data)
    with zipfile.ZipFile(parts / "p.3mf") as z:
        item = z.getinfo("3D/3dmodel.model")
    data = bytearray((parts / "p.3mf").read_bytes())
    # an unknown kind of block at the start of the compressed data, after the 30 bytes, name and extra of its header
    at = item.header_offset
    data[at + 30 + int.from_bytes(data[at + 26:at + 28], "little") + int.from_bytes(data[at + 28:at + 30], "little")] = 0xFF
    (parts / "packed.3mf").write_bytes(data)
    for name, error in (("cut.3mf", "ParseError"), ("flip.3mf", "BadZipFile"), ("packed.3mf", "error: Error")):
        seen = alone(package / "review_3mf.py", name, cwd=parts)
        assert seen.returncode == 1 and error in seen.stderr and "Traceback" not in seen.stderr


@pytest.mark.parametrize("data, words", [(b"x", "is not a 3MF"), (None, "correct the path")])
def test_review_refuses_what_is_no_project(package, studio, tmp_path, data, words):
    if data:
        (tmp_path / "p.3mf").write_bytes(data)
    done = alone(package / "review_3mf.py", "p.3mf", cwd=tmp_path)
    assert done.returncode == 1 and words in done.stderr
