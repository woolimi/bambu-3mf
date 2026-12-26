"""Presets from a printer and a material, and what a printer refuses, on made-up profiles."""
import pytest

import bambu3mf as b


def project(*filaments, **own):
    return b.Project([], [b.Filament(f) for f in filaments], **{"printer": "One 0.4", **own})


def test_a_printer_and_a_material_name_the_presets(shelf):
    r = b.resolved(project("PLA", "pa/pet"), shelf)
    assert r.base_process == "Std @Z"
    # "PLA @One 0.4" is the 0.6's, whatever its name says
    assert [f.profile for f in r.filaments] == ["PLA @Y", "PA/PET @Y"]


def test_a_process_goes_by_its_short_name(shelf):
    assert b.resolved(project(base_process="Fine"), shelf).base_process == "Fine @Q"


def test_whole_preset_names_are_kept(shelf, capsys):
    r = b.resolved(project("PLA @Y", base_process="Fine @Q"), shelf)
    assert (r.base_process, r.filaments[0].profile) == ("Fine @Q", "PLA @Y")
    assert not capsys.readouterr().err


def test_a_preset_of_another_printer_is_kept_with_a_warning(shelf, capsys):
    assert b.resolved(project("PLA @One 0.4"), shelf).filaments[0].profile == "PLA @One 0.4"
    assert "does not list One 0.4" in capsys.readouterr().err


@pytest.mark.parametrize("own, words", [
    ({"printer": "one"}, "One 0.4, One 0.6"),
    ({"filaments": [b.Filament("ABS")]}, "it takes: PA/PET, PLA, Twin"),
    ({"filaments": [b.Filament("Twin")]}, "Twin @1, Twin @2"),
    ({"filaments": [b.Filament("PLA @nowhere")]}, "no filament profile"),
])
def test_what_fits_nothing_stops(shelf, own, words):
    with pytest.raises(SystemExit, match=words):
        b.resolved(b.Project(**{"plates": [], "filaments": [], "printer": "One 0.4", **own}), shelf)


def test_refused_plates_are_read_from_the_gui_names(shelf):
    refused = b.refused_beds(shelf, b.flattened(shelf, "machine", "One 0.4"))
    assert refused & set(b.BED_HEAT) == {"Cool Plate", "High Temp Plate"}


ONE = {"nozzle_diameter": ["0.4"]}
TWO = {"nozzle_diameter": ["0.4", "0.4"], "extruder_max_nozzle_count": ["1", "1"],
       "default_nozzle_volume_type": ["Standard", "Standard"], "extruder_type": ["Direct Drive", "Bowden"]}
H2C = {**TWO, "extruder_max_nozzle_count": ["1", "6"]}
H3C = {**ONE, "extruder_max_nozzle_count": ["9"], "default_nozzle_volume_type": ["Standard"] * 7 + ["TPU285", "Standard"]}


def test_nozzle_kinds():
    assert b.nozzle_kinds(ONE) == [["Standard"]]
    assert b.nozzle_kinds(H2C) == [["Standard"], ["Standard"] * 6]
    assert b.nozzle_kinds(H3C) == [["Standard"] * 7 + ["TPU285", "Standard"]]


def check(machine, *nozzles, bed="Textured PEI Plate", **filament):
    p = b.Project([], [b.Filament("PLA", nozzle=n) for n in nozzles], bed_type=bed)
    b.check_printer(p, machine, [filament] * len(nozzles), {"Cool Plate"})


@pytest.mark.parametrize("machine, nozzles", [
    (ONE, ("", "")), (TWO, ("right", "left")), (H2C, ("left", "right")), (H2C, (0, 6)), (H3C, (0, 7)), (H3C, (3, 3))])
def test_nozzles_a_printer_has(machine, nozzles):
    check(machine, *nozzles)


@pytest.mark.parametrize("machine, nozzles, words", [
    (ONE, ("left",), "has one nozzle"), (TWO, (0, 1), '"left" or "right"'), (TWO, ("left", ""), '"left" or "right"'),
    (H2C, (0, "right"), "in one way"), (H2C, (0, 7), "from 0 to 6"), (H3C, (0, 8), "from 0 to 7"),
    (H3C, ("left", "right"), "from 0 to 7")])
def test_nozzles_a_printer_does_not_have(machine, nozzles, words):
    with pytest.raises(SystemExit, match=words):
        check(machine, *nozzles)


def test_a_plate_the_printer_does_not_take_stops():
    with pytest.raises(SystemExit, match="does not take the Cool Plate"):
        check(ONE, "", bed="Cool Plate")


def test_a_filament_of_another_kind_of_nozzle_stops():
    with pytest.raises(SystemExit, match="Direct Drive TPU285"):
        check(H3C, "", filament_extruder_variant=["Direct Drive TPU285"])


def test_a_filament_on_an_extruder_not_made_for_it_is_told():
    plate = ('<filament id="1" type="PLA" group_id="3"/><filament id="2" type="TPU" group_id="0"/>'
             '<nozzle id="0" extruder_id="1"/><nozzle id="3" extruder_id="2"/>')
    assert b.filament_nozzles(plate) == {1: 3, 2: 0}
    [told] = b.misplaced(plate, {"unprintable_filament_types": ["TPU", "PPA-CF,PPS-CF"]}, [{}, {}])
    assert "filament 2 (TPU) is on the left extruder" in told
    assert b.misplaced(plate, {}, []) == []


def test_a_filament_on_a_drive_its_preset_has_no_values_for_is_told():
    plate = ('<filament id="1" type="PLA" group_id="0"/><filament id="2" type="PLA" group_id="1"/>'
             '<nozzle id="0" extruder_id="1"/><nozzle id="1" extruder_id="2"/>')
    direct = {"filament_extruder_variant": ["Direct Drive Standard"]}
    both = {"filament_extruder_variant": ["Direct Drive Standard", "Bowden Standard"]}
    assert b.misplaced(plate, TWO, [direct, both]) == []
    # another kind of nozzle on the right drive is no fault of the extruder
    assert b.misplaced(plate, TWO, [{"filament_extruder_variant": ["Direct Drive TPU285"]}, both]) == []
    [told] = b.misplaced(plate, TWO, [both, direct])
    assert "filament 2 (PLA) is on the Bowden extruder" in told
