"""Plates made from parts and their counts, the spools they take, and a written file read back."""
import re
import zipfile

import pytest

import bambu3mf as b
import check_printers as c
import review_3mf as r

A1_MINI, P2S = "Bambu Lab A1 mini 0.4 nozzle", "Bambu Lab P2S 0.4 nozzle"
SIZES = {"bracket": (60, 40, 12), "arm": (110, 22, 10), "pin": (6, 6, 40), "mast": (20, 20, 130),
         "cover": (90, 70, 4), "clip": (25, 15, 8)}
FILAMENTS = [b.Filament("Bambu PETG Basic", "#FFFFFF"), b.Filament("Bambu PLA Basic", "#0000FF")]


@pytest.fixture(scope="module")
def items(tmp_path_factory):
    d = tmp_path_factory.mktemp("kit")
    for name, size in SIZES.items():
        b.write_tris(c.box((0, 0, 0), size), d / f"{name}.stl")
    return [b.Item(b.Part(d / f"{name}.stl", filament), count) for name, filament, count in (
        ("bracket", 1, 8), ("arm", 1, 6), ("pin", 1, 4), ("mast", 1, 2), ("cover", 2, 6), ("clip", 2, 10))]


@pytest.fixture
def beds(monkeypatch):
    """Printers of two bed sizes, without the studio."""
    machines = {"small": {"nozzle_diameter": ["0.4"], "printable_area": ["0x0", "180x0", "180x180", "0x180"], "printable_height": "180"},
                "large": {"nozzle_diameter": ["0.4"], "printable_area": ["0x0", "256x0", "256x256", "0x256"], "printable_height": "256"}}
    monkeypatch.setattr(b, "machine_of", lambda studio, printer: machines[printer])


def names(plate):
    return [p.label for p in plate.parts]


def test_a_printer_of_two_extruders_has_the_smaller_reach():
    machine = {"extruder_printable_area": ["0x0,256x0,256x250,0x250", "20x0,255x0,255x256,20x256"],
               "extruder_printable_height": ["261", "256"], "nozzle_diameter": ["0.4", "0.4"],
               "extruder_max_nozzle_count": ["1", "6"], "default_nozzle_volume_type": ["Standard", "Standard"]}
    assert b.reach(machine) == (235, 250, 256)
    assert b.reach(machine, "left") == b.reach(machine, 0) == (256, 250, 261)
    assert b.reach(machine, "right") == b.reach(machine, 6) == (235, 256, 256)


def test_plates_hold_one_filament_and_a_share_of_the_bed(beds, items):
    for printer, bed in (("large", 256), ("small", 180)):
        project = b.plan(items, FILAMENTS, None, printer=printer)
        assert sum(len(p.parts) for p in project.plates) == 36
        for plate in project.plates:
            assert len({p.filament for p in plate.parts}) == 1
            taken = sum((SIZES[n][0] + 8) * (SIZES[n][1] + 8) for n in names(plate))
            assert taken <= 0.42 * bed * bed
        assert [names(p) for p in project.plates].count(["mast"]) == 2      # taller than 120: alone
    assert len(project.plates) > len(b.plan(items, FILAMENTS, None, printer="large").plates)


def test_limits_are_arguments(beds, items):
    loose = b.plan(items, FILAMENTS, None, printer="large", fill=0.8, margin=0, alone=200, slender=100)
    assert len(loose.plates) == 2
    assert not any(p.params for plate in loose.plates for p in plate.parts)


def test_a_slender_part_gets_a_brim_unless_it_has_its_own(beds, items):
    own = b.replace(items[2].part, name="own", params={"brim_type": "no_brim"})
    project = b.plan([*items, b.Item(own)], FILAMENTS, None, printer="large")
    params = {p.label: p.params for plate in project.plates for p in plate.parts}
    assert params["pin"] == params["mast"] == b.BRIM
    assert params["own"] == {"brim_type": "no_brim"}
    assert params["bracket"] == {}
    assert items[2].part.params == {}


def test_a_fit_test_comes_first_and_its_corrections_go_into_every_copy(beds, items):
    wanted = b.fit_test(items, ["clip", "pin"]) + items
    project = b.plan(wanted, FILAMENTS, None, printer="large", holes={"clip": 0.05}, outlines={"pin": -0.05})
    first = project.plates[0]
    assert sorted(names(first)) == ["clip", "pin"] and {p.filament for p in first.parts} == {1}
    assert first.name == "1 fit test f1 Bambu PETG Basic"
    copies = [p for plate in project.plates for p in plate.parts]
    assert [p.params.get("xy_hole_compensation") for p in copies if p.label == "clip"] == ["0.05"] * 11
    assert [p.params.get("xy_contour_compensation") for p in copies if p.label == "pin"] == ["-0.05"] * 5
    assert not any("xy_hole_compensation" in p.params for p in copies if p.label != "clip")


def test_groups_never_share_a_plate(beds, items):
    pin = items[2].part
    plates = b.plan([b.Item(pin, 1, "left"), b.Item(pin, 1, "right")], FILAMENTS, None, printer="large").plates
    assert [p.name for p in plates] == ["1 left f1 Bambu PETG Basic", "2 right f1 Bambu PETG Basic"]


def test_a_brim_width_or_type_that_was_set_is_kept(beds, items):
    pin = b.replace(items[2].part, params={"brim_width": "10"})

    def params(**process):
        return b.plan([b.Item(pin)], FILAMENTS, None, printer="large", process=process).plates[0].parts[0].params
    assert params() == {**b.BRIM, "brim_width": "10"}
    assert params(brim_object_gap="0.1") == {"brim_type": "outer_only", "brim_width": "10"}
    assert params(brim_type="no_brim") == {"brim_width": "10"}


def test_parts_are_measured_as_they_lie(beds, items):
    lying = b.replace(items[3].part, down=(1, 0, 0))
    [plate] = b.plan([b.Item(lying, 2)], FILAMENTS, None, printer="large").plates
    assert [p.params for p in plate.parts] == [{}, {}]


def test_projects_of_one_build_share_the_corrections(beds, items, capsys):
    project = b.plan(b.fit_test(items, ["pin"]), FILAMENTS, None, printer="large", holes={"pin": 0.05, "clip": 0.1})
    assert project.plates[0].parts[0].params["xy_hole_compensation"] == "0.05"
    assert "for no part here: clip" in capsys.readouterr().err


@pytest.mark.parametrize("change, own, words", [
    (dict(count=0), {}, "a count of 0"),
    (dict(filament=3), {}, "filament 3, but the project has 2"),
    (dict(at=(9, 9)), {}, "places loose parts"),
    (dict(together=1), {}, "places loose parts"),
    (dict(name="arm"), {}, "two parts are called arm"),
    (dict(down=(1, 0, 0)), {}, "two parts are called bracket"),
    (dict(turn=90), {}, "two parts are called bracket"),
])
def test_what_cannot_be_planned_stops(beds, items, change, own, words):
    change = dict(change)
    count = change.pop("count", 1)
    with pytest.raises(SystemExit, match=words):
        b.plan([*items, b.Item(b.replace(items[0].part, **change), count)], FILAMENTS, None, printer="large", **own)


@pytest.mark.parametrize("size", [(200, 20, 5), (181, 181, 5), (20, 20, 190)])
def test_a_part_larger_than_the_printer_stops(beds, tmp_path, size):
    b.write_tris(c.box((0, 0, 0), size), tmp_path / "big.stl")
    with pytest.raises(SystemExit, match="big is .* small prints 180 x 180 x 180"):
        b.plan([b.Item(b.Part(tmp_path / "big.stl"))], FILAMENTS, None, printer="small")


def test_a_fit_test_of_an_unknown_part_stops(items):
    with pytest.raises(SystemExit, match="no part called nut"):
        b.fit_test(items, ["pin", "nut"])


def test_spools_count_starts_and_spare_over_every_project(capsys):
    def of(filaments, *weights):
        return b.Project([], filaments), [b.Sliced(str(i), 1, 0, {}, {}, w) for i, w in enumerate(weights)]
    white, blue = FILAMENTS
    again = b.Filament("Bambu PETG Basic @BBL P2S", "#ffffff", "left")
    stocks = b.stock(of([white, blue], {1: 500.0}, {2: 30.0}), of([again], {1: 296.0}))
    assert [(s.filament, s.plates, s.sliced, s.used, s.buy, s.spools) for s in stocks] == [
        (white, 2, 796, 800, 1000, 1), (blue, 1, 30, 32, 40, 1)]
    assert b.stock(of([white], {1: 799.0}))[0].spools == 2
    b.report_stock(stocks)
    assert "to buy: 2 spool(s)" in capsys.readouterr().out


def test_many_parts_come_out_as_sliced_plates_with_a_spool_count(studio, items, tmp_path):
    counts = {}
    for printer in (P2S, A1_MINI):
        out = tmp_path / f"{printer}.3mf"
        project = b.plan(items, FILAMENTS, studio, printer=printer)
        slices = b.build(project, studio, out)
        assert [s.plate for s in slices] == [p.name for p in project.plates]
        assert all(s.minutes > 0 and len(s.weights) == 1 for s in slices)
        assert sum(s.grams for s in slices) == pytest.approx(sum(s.sliced for s in b.stock((project, slices))), abs=0.1)
        assert [s.spools for s in b.stock((project, slices))] == [1, 1]
        assert b.verify(out, items) == []
        counts[printer] = len(slices)
    assert counts[A1_MINI] > counts[P2S]


def without(path, out, edit):
    with zipfile.ZipFile(path) as z, zipfile.ZipFile(out, "w") as o:
        for name in z.namelist():
            data = edit(name, z.read(name))
            if data is not None:
                o.writestr(name, data)
    return out


def test_a_part_taken_out_of_the_file_is_found(studio, items, tmp_path):
    path = tmp_path / "kit.3mf"
    some = [b.Item(items[2].part, 2, "left & right"), b.Item(b.replace(items[5].part, name='clip "A" & B'), 1)]
    project = b.plan(some, FILAMENTS, studio)
    assert [s.plate for s in b.build(project, studio, path)] == [p.name for p in project.plates]
    assert b.verify(path, some) == []
    assert b.verify(path, some[:1]) == ['kit.3mf: clip "A" & B in filament 2: 0 needed, 1 there']
    lost = ["cut.3mf: pin in filament 1: 2 needed, 1 there"]

    def off_plate(name, data):
        return re.sub(rb"<model_instance>.*?</model_instance>", b"", data, count=1, flags=re.S) \
            if name.endswith("model_settings.config") else data

    def off_build(name, data):
        return re.sub(rb"<item [^>]*>", b"", data, count=1) if name == "3D/3dmodel.model" else data

    def off_print(name, data):
        return data.replace(b'printable="1"', b'printable="0"', 1) if name == "3D/3dmodel.model" else data

    meshes = [n for n in zipfile.ZipFile(path).namelist() if n.startswith("3D/Objects/")]
    for edit in (off_plate, off_build, off_print):
        assert b.verify(without(path, tmp_path / "cut.3mf", edit), some) == lost
    assert b.verify(without(path, tmp_path / "cut.3mf", lambda n, d: None if n in meshes else d), some)


def test_a_plate_filled_past_its_bed_is_named(studio, items, tmp_path):
    with pytest.raises(SystemExit, match="plate 'full' does not hold its parts"):
        b.build(b.Project([b.Plate("full", [b.replace(items[4].part, filament=1)] * 14)], [FILAMENTS[1]]), studio,
                tmp_path / "p.3mf")


def test_a_part_is_held_to_the_bed_of_its_filaments_extruder(studio, tmp_path):
    b.write_tris(c.box((0, 0, 0), (245, 245, 5)), tmp_path / "wide.stl")

    def planned(nozzle):
        return b.plan([b.Item(b.Part(tmp_path / "wide.stl"))], [b.Filament("Bambu PLA Basic", nozzle=nozzle)], studio,
                      printer="Bambu Lab X2D 0.4 nozzle")
    assert len(planned("left").plates) == 1
    for nozzle in ("right", ""):
        with pytest.raises(SystemExit, match="wide is"):
            planned(nozzle)


@pytest.mark.parametrize("first, second", [(1, 2), (2, 1)])
def test_an_object_of_several_parts_reads_back_as_its_first(studio, items, tmp_path, first, second):
    parts = [b.replace(items[0].part, filament=first, together=1), b.replace(items[4].part, filament=second, together=1)]
    b.export(b.Project([b.Plate("both", parts)], FILAMENTS), studio, tmp_path / "p.3mf")
    assert b.verify(tmp_path / "p.3mf", [b.Item(parts[0])]) == []
    with zipfile.ZipFile(tmp_path / "p.3mf") as z:
        [seen] = r.objects(z.read("Metadata/model_settings.config").decode())
    assert [seen["filament"], *(p["filament"] for p in seen["parts"])] == [str(first), str(first), str(second)]
