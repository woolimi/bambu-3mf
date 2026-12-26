"""Projects written and sliced by the studio on this machine; skipped where there is none."""
import json
import zipfile

import numpy as np
import pytest

import bambu3mf as b
import check_printers as c
import review_3mf as r


@pytest.fixture(scope="session")
def stls(tmp_path_factory):
    d = tmp_path_factory.mktemp("stl")
    b.write_tris(c.box(*c.PLATE), d / "plate.stl")
    b.write_tris(np.concatenate([c.box(*block) for block in c.BLOCKS]), d / "blocks.stl")
    return d


def one(stls, **own):
    return b.Project([b.Plate("check", [b.Part(stls / "plate.stl")])], [b.Filament("Bambu PLA Basic")], **own)


def two(stls, printer, first, second, material="Bambu PLA Basic"):
    return b.Project([b.Plate("check", [b.Part(stls / "plate.stl", 1, together=1),
                                        b.Part(stls / "blocks.stl", 2, together=1)])],
                     [b.Filament("Bambu PLA Basic", "#FFFFFF", first), b.Filament(material, "#000000", second)],
                     printer=printer)


@pytest.mark.parametrize("material", ["Bambu PLA Basic", "Bambu PETG Basic", "Bambu PETG HF"])
def test_every_printer_finds_its_presets(studio, material):
    names = b.printers(studio)
    assert len(names) >= 64
    for name in names:
        found = b.resolved(b.Project([], [b.Filament(material)], printer=name), studio)
        assert b.fits(studio, "process", found.base_process, name)
        assert b.fits(studio, "filament", found.filaments[0].profile, name)


def test_the_default_is_the_p2s(studio, stls, tmp_path, capsys):
    out = tmp_path / "p.3mf"
    project = one(stls)
    b.report(out, project, b.build(project, studio, out))
    printed = capsys.readouterr().out
    assert "Bambu Lab P2S 0.4 nozzle / 0.20mm Standard @BBL P2S + nothing / Textured PEI Plate" in printed
    assert "filament 1: Bambu PLA Basic @BBL P2S" in printed


def test_a_refused_plate_stops_before_anything_is_written(studio, stls, tmp_path):
    with pytest.raises(SystemExit, match="does not take the High Temp Plate"):
        b.build(one(stls, printer="Bambu Lab H2C 0.4 nozzle", bed_type="High Temp Plate"), studio, tmp_path / "p.3mf")
    assert not (tmp_path / "p.3mf").exists()


@pytest.mark.parametrize("printer, first, second, used", [
    ("Bambu Lab H2D 0.4 nozzle", "right", "left", {1: 1, 2: 0}),
    ("Bambu Lab H2C 0.4 nozzle", "left", "right", {1: 0, 2: 1}),
    ("Bambu Lab H2C 0.4 nozzle", 5, 3, {1: 5, 2: 3}),
    ("Bambu Lab H3C 0.4 nozzle", 6, 2, {1: 6, 2: 2}),
    ("Bambu Lab H3C 0.4 nozzle", 7, 0, {1: 7, 2: 0}),
    ("Bambu Lab P3C 0.4 nozzle", 4, 4, {1: 4, 2: 4})])
def test_filaments_run_through_the_nozzles_given(studio, stls, tmp_path, printer, first, second, used):
    [plate] = b.build(two(stls, printer, first, second), studio, tmp_path / "p.3mf")
    assert plate.nozzles == used
    review = r.review(tmp_path / "p.3mf", studio)
    assert review["slice"]["plates"][0]["nozzles"] == used


def test_tpu_on_the_h2c_left_extruder_is_flagged(studio, stls, tmp_path, capsys):
    project = two(stls, "Bambu Lab H2C 0.4 nozzle", "right", "left", "Bambu TPU 95A HF")
    b.build(project, studio, tmp_path / "p.3mf")
    assert "filament 2 (TPU) is on the left extruder" in capsys.readouterr().err
    assert any("left extruder" in f for f in r.review(tmp_path / "p.3mf", studio)["flags"])


def test_the_table_takes_a_profile_without_a_default_process(shelf, tmp_path):
    row = c.check("Bare 0.4", "PLA", shelf, tmp_path)
    assert "default_print_profile" in row.failures[0]


def test_review_reads_the_slice_the_build_made_and_flags_a_refused_plate(studio, stls, tmp_path):
    out = tmp_path / "p.3mf"
    [plate] = b.build(one(stls, printer="Bambu Lab H3C 0.6 nozzle"), studio, out)
    review = r.review(out, studio)
    [again] = review["slice"]["plates"]
    assert review["flags"] == []
    assert (again["minutes"], again["grams"]) == (round(plate.minutes), plate.grams)
    # the same project on the plate the GUI calls "Smooth PEI Plate / High Temp Plate"
    with zipfile.ZipFile(out) as z:
        files = {n: z.read(n) for n in z.namelist()}
    cfg = json.loads(files["Metadata/project_settings.config"])
    cfg["curr_bed_type"] = "High Temp Plate"
    files["Metadata/project_settings.config"] = json.dumps(cfg).encode()
    with zipfile.ZipFile(tmp_path / "bed.3mf", "w") as z:
        for n, data in files.items():
            z.writestr(n, data)
    assert any("does not take" in f for f in r.review(tmp_path / "bed.3mf", studio)["flags"])


def test_the_table_carries_a_pass_and_a_reason(studio, stls, tmp_path):
    for n in ("plate", "blocks"):
        (tmp_path / f"{n}.stl").write_bytes((stls / f"{n}.stl").read_bytes())
    rows = [c.check("Bambu Lab X2D 0.4 nozzle", "Bambu PLA Basic", studio, tmp_path),
            c.check("Bambu Lab P2S 0.4 nozzle", "No Such PLA", studio, tmp_path)]
    text = c.table(rows, "PLA", c.studio_version(tmp_path / "Bambu Lab X2D 0.4 nozzle.3mf"))
    assert "1 of 2 machine profiles" in text and "unknown version" not in text
    assert "left + right" in rows[0].two and rows[0].failures == []
    assert "no filament preset called 'No Such PLA'" in rows[1].failures[0]
