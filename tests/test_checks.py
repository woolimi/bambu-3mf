"""What may go wrong on the bed, the support a part takes and what a print costs."""
import json
import re
import zipfile

import numpy as np
import pytest

import bambu3mf as b
import check_printers as c
import review_3mf as r

PLA, ABS, PETG = "Bambu PLA Basic", "Bambu ABS", "Bambu PETG Basic"


def risks(tris, kind="PLA", brim=0.0, open_printer=False):
    return b.adhesion("it", tris, 0.2, [kind], brim, "brim ?", open_printer)


def post(points, height):
    """An upright solid over a convex outline, counter-clockwise."""
    p = np.asarray(points, float)
    q = np.roll(p, -1, 0)
    at = lambda xy, z: np.column_stack([xy, np.full(len(xy), z)])  # noqa: E731
    middle = np.tile(p.mean(0), (len(p), 1))
    return np.concatenate([np.stack(t, 1) for t in (
        (at(middle, 0), at(q, 0), at(p, 0)), (at(middle, height), at(p, height), at(q, height)),
        (at(p, 0), at(q, 0), at(q, height)), (at(p, 0), at(q, height), at(p, height)))])


def rounded(length, width, radius):
    """A rectangle's outline with its corners rounded, six steps a corner."""
    turn = np.radians(np.arange(0, 91, 15))
    return np.concatenate([np.array([x, y]) + radius * np.stack([np.cos(turn + k * np.pi / 2),
                                                               np.sin(turn + k * np.pi / 2)], 1)
                           for k, (x, y) in enumerate([(length - radius, width - radius), (radius, width - radius),
                                                       (radius, radius), (length - radius, radius)])])


# --- lifting and falling


def test_a_tall_thin_part_is_told_with_its_numbers_and_a_remedy():
    [risk] = risks(c.box((0, 0, 0), (8, 8, 90)))
    assert "90 mm tall on 0.64 cm², 11.3 times" in risk and "brim_width 8" in risk and "lay it" in risk
    assert risks(c.box((0, 0, 0), (8, 8, 90)), brim=5) == []
    assert risks(c.box((0, 0, 0), (40, 40, 90))) == []


@pytest.mark.parametrize("kind, length, brim, open_printer, told", [
    ("ABS", 200, 0, False, "chamber at 40"), ("ABS", 200, 5, False, "brim_width 8"), ("ABS", 200, 8, False, None),
    ("ABS", 200, 8, True, "this printer is open"), ("ABS", 80, 0, False, None), ("ASA", 200, 0, False, "ASA"),
    ("PA6-CF", 120, 0, False, "PA6-CF"), ("PET-CF", 120, 0, False, "PET-CF"), ("PC", 60, 0, False, "from 40 mm"),
    ("PLA", 250, 0, True, None), ("PCTG", 250, 0, False, None),
    ("PETG", 150, 0, False, None), ("PETG", 210, 0, False, "brim_width 8"), ("PETG", 210, 8, True, None)])
def test_a_long_part_of_a_material_that_shrinks_is_told(kind, length, brim, open_printer, told):
    found = risks(c.box((0, 0, 0), (length, 20, 6)), kind, brim, open_printer)
    assert len(found) == (told is not None)
    if told:
        assert told in found[0] and "4 sharp corner" in found[0]
        assert ("glue" in found[0].lower()) == (kind != "PETG")


def test_corners_are_sharp_unless_rounded_wider_than_the_reach():
    [square] = b.outline(c.box((0, 0, 0), (200, 20, 6)), 0.1)
    assert b.sharp_corners(square) == 4 and b.loop_area(square) == pytest.approx(4000)
    assert b.sharp_corners(rounded(200, 20, 1)) == 4
    assert b.sharp_corners(rounded(200, 20, 8)) == 0
    assert risks(post(rounded(210, 20, 8), 6), "PETG") == []
    assert "0 sharp corner" in risks(post(rounded(210, 20, 8), 6), "ABS")[0]


def test_an_outline_takes_its_holes_out():
    ring = np.concatenate([c.box((0, 0, 0), (20, 20, 5)), c.box((5, 5, -1), (15, 15, 6))[:, ::-1]])
    assert sorted(b.loop_area(loop) for loop in b.outline(ring, 2.5)) == pytest.approx([-100, 400])
    assert b.outline(ring, 50) == []


def test_a_first_layer_too_small_is_told():
    foot = np.concatenate([c.box((0, 0, 0), (4, 4, 3)), c.box((0, 0, 3), (30, 30, 8))])
    [risk] = risks(foot)
    assert "first layer is 0.16 cm² under an outline of 9.0 cm²" in risk and "larger face" in risk
    table = np.concatenate([c.box((x, y, 0), (x + 5, y + 5, 20)) for x in (0, 75) for y in (0, 75)] +
                           [c.box((0, 0, 20), (80, 80, 24))])
    assert "too small to hold" in risks(table)[0]
    assert risks(foot, brim=8) == []


# --- the G-code


GCODE = """\
  T1
G1 X0 Y0 Z.2 F600
; FEATURE: Custom
G1 X9 Y0 E5
; OBJECT_ID: 7
; start printing object, unique label id: 7
G1 X0 Y0 F600
; FEATURE: Outer wall
G1 X10 Y0 E1
G3 X10 Y10 I0 J5 E2
G2 X10 Y10 I0 J-5 E1
G1 X12 Y10 E-.5
G1 E.5
; FEATURE: Support interface
G1 X20 Y10 Z.4 E.25
; OBJECT_ID: 8
; stop printing object, unique label id: 7
; FEATURE: Brim
T0 H1
G1 X30 Y10 E3
; stop printing object, unique label id: 8
; FEATURE: Prime tower
G1 X40 Y10 E9
; T65535 X
T65535
;G1 X50 Y{none} E1
G1 X[template] Y0 E1
"""


def test_the_gcode_is_read_by_object_and_filament():
    traces = b.traced(GCODE.splitlines(keepends=True))
    assert set(traces) == {"7", "8"}
    seven, eight = traces["7"], traces["8"]
    assert seven.fed == {2: 4.25} and seven.support == {2: 0.25} and eight.fed == {1: 3}
    assert seven.lines == [(12, 10, 20, 10, 0.4)]
    # 10 along, a half and a whole turn of radius 5, 2 and 8, at 10 mm/s
    assert seven.seconds == pytest.approx((10 + 15 * np.pi + 2 + 8) / 10)
    assert eight.brim == [20, 10, 30, 10]
    # the box takes in how far the arcs swing, and the brim is measured from the lowest layer's alone
    assert seven.walls == pytest.approx([0, 0, 15, 10], abs=0.1) and seven.foot == seven.walls and seven.low == 0.2


def test_support_laid_in_arcs_is_followed_and_a_wide_top_is_not_the_foot():
    t = b.traced([f"{line}\n" for line in (
        "; OBJECT_ID: 1", "; FEATURE: Outer wall", "G1 X10 Y0 Z.2 F600", "G1 X20 Y0 E1", "G1 X-50 Y0 Z.4",
        "G1 X80 Y0 E1", "; FEATURE: Support", "; LAYER_HEIGHT: 0.28", "G1 X5 Y0", "G3 X5 Y0 I-5 J0 E1")])["1"]
    assert t.foot == [10, 0, 20, 0] and t.walls == [-50, 0, 80, 0] and t.thick == 0.28
    points = np.array(t.lines)[:, :2]
    assert np.allclose(np.hypot(*points.T), 5) and np.allclose(points.min(0), -5, atol=0.1)


# --- cost


def made(name, weights, seconds):
    return b.Made(name, weights, {}, seconds, 0.0, [], [], [])


def two_plates():
    project = b.Project([], [b.Filament(PLA + " @BBL P2S"), b.Filament(PETG)])
    return project, [
        b.Sliced("one", 120, 98, {}, {}, {1: 98.0}, [made("a", {1: 70.0}, 300), made("b", {1: 28.0}, 100)]),
        b.Sliced("two", 60, 60, {}, {}, {1: 18.0, 2: 42.0}, [made("a", {1: 10.0, 2: 20.0}, 50),
                                                               made("c", {2: 20.0}, 150)])]


def test_a_two_plate_two_filament_project_adds_up_by_hand():
    built = two_plates()
    one, two = b.cost(built, spool_price={PLA: 20, PETG: 30}, watts=200, kwh_price=0.25, hour_price=1.5,
                      failure=0.1, margin=0.5)
    # plate one: 100 g of PLA with its start at 0.02, 2 h at 0.2 kW and 0.25, 2 h at 1.5
    assert (one.material, one.electricity, one.machine) == pytest.approx((2.0, 0.1, 3.0))
    assert (one.failure, one.margin, one.total) == pytest.approx((0.51, 2.805, 8.415))
    # plate two: 20 g of PLA and 44 g of PETG at 0.03, an hour
    assert (two.material, two.electricity, two.machine) == pytest.approx((0.4 + 1.32, 0.05, 1.5))
    assert two.total == pytest.approx(3.27 * 1.1 * 1.5)
    # part a on plate one: 70 of 98 g and 300 of 400 s; on plate two all the PLA, half the PETG, a quarter of the time
    assert one.parts[0].material == pytest.approx(2.0 * 70 / 98) and one.parts[0].machine == pytest.approx(2.25)
    assert two.parts[0].material == pytest.approx(0.4 + 0.66) and two.parts[0].machine == pytest.approx(0.375)
    for plate in (one, two):
        assert sum(p.total for p in plate.parts) == pytest.approx(plate.total)
    # the same grams as the spool count, before its spare
    assert sum(s.used for s in b.stock(built)) == pytest.approx(100 + 20 + 44)


def test_what_is_not_given_is_left_out(capsys):
    built = two_plates()
    assert [p.total for p in b.cost(built)] == [0, 0]
    costs = b.cost(built, spool_price={PLA: 20})
    assert [p.unpriced for p in costs] == [(), (PETG,)] and costs[1].parts[1].unpriced == (PETG,)
    assert [p.total for p in costs] == pytest.approx([2.0, 0.4])
    b.report_cost(costs)
    printed = capsys.readouterr().out
    assert "plate one: 2.00 (material 2.00)" in printed and "total: 2.40" in printed
    assert f"left out: {PETG}" in printed
    with pytest.raises(SystemExit, match="both"):
        b.cost(built, watts=100)
    for wrong in ({"spool": 0}, {"spool_price": -1}, {"spool_price": {PLA: -1}}, {"failure": -0.1}):
        with pytest.raises(SystemExit, match="below 0"):
            b.cost(built, **wrong)


def test_a_filament_no_part_has_is_shared_by_time():
    project, _ = two_plates()
    plate = b.Sliced("p", 60, 8, {}, {}, {1: 8.0, 2: 3.0}, [made("a", {1: 4.0}, 30), made("b", {1: 4.0}, 10)])
    [cost] = b.cost((project, [plate]), spool_price=100)
    assert [p.material for p in cost.parts] == pytest.approx([0.5 + 0.375, 0.5 + 0.125])
    assert sum(p.total for p in cost.parts) == pytest.approx(cost.total)


def test_copies_are_priced_together(capsys):
    project, _ = two_plates()
    b.report_cost(b.cost((project, [b.Sliced("p", 60, 8, {}, {}, {1: 8.0}, [made("a", {1: 4.0}, 9)] * 2)]),
                         hour_price=3))
    assert "2 x a: 1.50 each" in capsys.readouterr().out


def test_spool_prices_are_one_or_by_material():
    assert r.spool_prices([]) is None and r.spool_prices(["20"]) == 20
    assert r.spool_prices([f"{PLA}=20", f"{PETG}=25.5"]) == {PLA: 20, PETG: 25.5}
    with pytest.raises(ValueError):
        r.spool_prices(["20", f"{PLA}=20"])


# --- projects as the GUI writes them, without a slice but for a line or two of G-code


def project_file(path, objects, items, gcode="", instances=None, components=True):
    """A .3mf of boxes: `objects` is each object's parts as (kind, box or triangles, keys), `items` its places on the
    plate."""
    meshes, settings, holders = "", "", ""
    for number, parts in objects.items():
        held = ""
        for k, (kind, box, keys) in enumerate(parts, start=1):
            tris = box if isinstance(box, np.ndarray) else c.box(*box)
            # indexed as the studio writes it: a corner triangles share is one vertex
            at, corners = np.unique(tris.reshape(-1, 3), axis=0, return_inverse=True)
            mesh = "<mesh><vertices>" + "".join(f'<vertex x="{x}" y="{y}" z="{z}"/>' for x, y, z in at) + \
                "</vertices><triangles>" + "".join(f'<triangle v1="{i}" v2="{j}" v3="{k}"/>'
                                                   for i, j, k in corners.reshape(-1, 3)) + "</triangles></mesh>"
            part = f"{number}{k}"
            if components:
                meshes += f'<object id="{part}" type="model">{mesh}</object>'
                held += f'<component objectid="{part}"/>'
            else:
                holders += f'<object id="{number}" type="model">{mesh}</object>'
            settings += "" if k > 1 else f'<object id="{number}"><metadata key="name" value="o{number}"/>' \
                '<metadata key="extruder" value="2"/>'
            settings += f'<part id="{part}" subtype="{kind}">' + \
                "".join(f'<metadata key="{a}" value="{v}"/>' for a, v in keys.items()) + "</part>"
        settings += "</object>"
        if components:
            holders += f'<object id="{number}" type="model"><components>{held}</components></object>'
    build = "".join(f'<item objectid="{n}" transform="{t}" printable="{p}"/>' for n, t, p in items)
    plate = "".join(f'<model_instance><metadata key="object_id" value="{n}"/><metadata key="instance_id" value="{i}"/>'
                    f'<metadata key="identify_id" value="{k}"/></model_instance>'
                    for k, (n, i) in enumerate(instances or [(n, 0) for n, _, _ in items], start=1))
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("3D/3dmodel.model", '<model xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">'
                   f"<resources>{meshes}{holders}</resources><build>{build}</build></model>")
        z.writestr("Metadata/model_settings.config",
                   f'<config>{settings}<plate><metadata key="plater_id" value="1"/>{plate}</plate></config>')
        if gcode:
            z.writestr("Metadata/plate_1.gcode", gcode)
    return zipfile.ZipFile(path)


HERE, MIRRORED = "1 0 0 0 1 0 0 0 1 100 100 0", "-2 0 0 0 1 0 0 0 1 100 100 0"
CFG = {"filament_type": ["PLA", "ABS"], "filament_diameter": ["1.75"] * 2, "filament_density": ["1.24"] * 2}
SLAB = [("normal_part", ((0, 0, 0), (60, 60, 20)), {})]


def test_modifiers_filaments_and_offsets_are_read_from_the_file(tmp_path):
    z = project_file(tmp_path / "p.3mf", {"1": [
        ("normal_part", ((0, 0, 0), (10, 10, 10)), {"extruder": "1", "source_offset_x": "5", "name": "own"}),
        ("normal_part", ((10, 0, 0), (20, 10, 10)), {"extruder": "0"}),
        ("modifier_part", ((0, 0, 0), (90, 90, 90)), {}), ("negative_part", ((0, 0, 0), (5, 5, 5)), {})]},
        [("1", HERE, "1")])
    own, parts = b.solids(z)["1", 0]
    assert [(p.name, p.filament) for p in parts] == [("own", 1), ("o1", 2)]
    assert parts[0].offset.tolist() == [5, 0, 0] and parts[1].offset.tolist() == [0, 0, 0]
    assert parts[0].tris.min((0, 1)).tolist() == [100, 100, 0]


def test_a_corner_two_triangles_share_stays_one_where_the_part_stands(tmp_path):
    turn = np.radians(np.arange(0, 360, 5))
    disc = post(21.3 * np.stack([np.cos(turn), np.sin(turn)], 1), 4)
    cos, sin = np.cos(2.5), np.sin(2.5)
    placed = f"{cos} {sin} 0 {-sin} {cos} 0 0 0 1 101.3 97.7 0"
    z = project_file(tmp_path / "p.3mf", {"1": [("normal_part", disc, {})]}, [("1", placed, "1")])
    [part] = b.solids(z)["1", 0][1]
    [loop] = b.outline(part.tris, 0.1)
    assert b.loop_area(loop) == pytest.approx(36 * 21.3 ** 2 * np.sin(np.radians(5)))      # the 72 sides' area
    assert len(np.unique(part.tris.reshape(-1, 3), axis=0)) == len(np.unique(disc.reshape(-1, 3), axis=0))
    [seen] = b.plates_made(z, CFG, {})["1"]
    assert seen.risks == []


def test_a_mirrored_part_keeps_its_outside_out(tmp_path, capsys):
    z = project_file(tmp_path / "p.3mf", {"1": SLAB}, [("1", MIRRORED, "1")])
    [seen] = b.plates_made(z, CFG, {})["1"]
    assert len(seen.risks) == 1 and "134 mm of ABS" in seen.risks[0]      # 120 x 60, and no word of its first layer
    assert r.shapes(z)["1"]["footprint_cm2"] == 72


def test_support_under_a_mirrored_part_is_told_as_it_was_drawn(tmp_path):
    # an arm from x 0 to 40, 10 mm up, mirrored and stretched to 100 down to 20; support under its far end
    arm = [("normal_part", ((0, 0, 0), (10, 20, 12)), {}), ("normal_part", ((10, 0, 10), (40, 20, 12)), {})]
    lines = ["; OBJECT_ID: 1", "; FEATURE: Outer wall", "G1 X100 Y100 Z.2 F600", "G1 X80 Y120 E1", "G1 Z12",
             "G1 X20 Y100 E1", "G1 X100 Y120 E1", "; LAYER_HEIGHT: 0.2", "; FEATURE: Support"]
    for k in range(1, 50):
        for y in range(101, 120):
            lines += [f"G1 X22 Y{y} Z{k * 0.2:.1f}", f"G1 X58 Y{y} E1"]
    z = project_file(tmp_path / "p.3mf", {"1": arm}, [("1", MIRRORED, "1")], "\n".join(lines))
    [seen] = b.plates_made(z, CFG, {})["1"]
    [under] = seen.under
    assert under.faces == (0, 0, -1) and near(under, (21, 0, 10), (39, 20, 10)) and seen.on_part == []
    assert under.cm2 == pytest.approx(3.6 * 1.9, rel=0.1)


@pytest.mark.parametrize("layer", ["0.08", "0.12", "0.2"])
def test_support_on_the_bed_is_found_under_thin_layers(tmp_path, layer):
    lines = ["; OBJECT_ID: 1", "; FEATURE: Outer wall", "G1 X100 Y100 Z.2 F600", "G1 X160 Y160 E1",
             "; FEATURE: Support", "G1 X170 Y100", "G1 X190 Y100 E1"]
    z = project_file(tmp_path / "p.3mf", {"1": SLAB}, [("1", HERE, "1")], "\n".join(lines))
    [seen] = b.plates_made(z, {**CFG, "layer_height": layer}, {})["1"]
    assert seen.on_bed == pytest.approx(0.1, abs=0.01)


def test_the_studios_brim_is_measured_from_the_foot(tmp_path):
    post = [("normal_part", ((0, 0, 0), (10, 10, 40)), {}), ("normal_part", ((-30, -30, 40), (40, 40, 44)), {})]
    lines = ["; OBJECT_ID: 1", "; FEATURE: Brim", "G1 X93 Y93 Z.2 F600", "G1 X117 Y117 E1", "; FEATURE: Outer wall",
             "G1 X100 Y100", "G1 X110 Y110 E1", "G1 X70 Y70 Z42", "G1 X140 Y140 E1"]
    path = tmp_path / "p.3mf"
    for kind, held in (("auto_brim", True), ("brim_ears", True), ("outer_only", False), ("inner_only", False)):
        z = project_file(path, {"1": post}, [("1", HERE, "1")], "\n".join(lines))
        [seen] = b.plates_made(z, {**CFG, "brim_type": kind, "brim_width": "3"}, {})["1"]
        assert (seen.risks == []) == held
    assert "brim inner_only" in seen.risks[0]


def test_what_does_not_print_or_has_no_mesh_is_left_out(tmp_path, capsys):
    z = project_file(tmp_path / "p.3mf", {"1": SLAB, "2": [("modifier_part", ((0, 0, 0), (9, 9, 9)), {})]},
                     [("1", HERE, "0"), ("1", HERE, "1"), ("2", HERE, "1")], instances=[("1", 0), ("1", 1), ("2", 0)])
    assert [m.name for m in b.plates_made(z, CFG, {})["1"]] == ["o1"]
    assert "object o2 has no mesh" in capsys.readouterr().err


def test_an_object_that_holds_its_mesh_itself_is_read(tmp_path):
    z = project_file(tmp_path / "p.3mf", {"1": SLAB}, [("1", HERE, "1")], components=False)
    assert b.solids(z)["1", 0][1][0].tris.max((0, 1)).tolist() == [160, 160, 20]


def test_open_printers_and_rafts(tmp_path):
    bar = [("normal_part", ((0, 0, 0), (200, 20, 8)), {})]
    z = project_file(tmp_path / "p.3mf", {"1": bar}, [("1", HERE, "1")])
    wide = {**CFG, "brim_type": "outer_only", "brim_width": "10"}

    def told(machine, cfg=wide):
        return b.plates_made(z, cfg, machine)["1"][0].risks
    assert told({}) == told({"printer_structure": "corexy", "printer_model": "Bambu Lab P2S"}) == []
    for machine in ({"printer_structure": "i3"}, {"printer_structure": "corexy", "printer_model": "Bambu Lab P1P"}):
        assert "this printer is open" in told(machine)[0]
    assert told({}, CFG) and told({}, {**CFG, "raft_layers": "2"}) == []


# --- on the studio


@pytest.fixture(scope="module")
def parts(tmp_path_factory):
    d = tmp_path_factory.mktemp("checks")
    shapes = {"thin": [((0, 0, 0), (8, 8, 90))], "bar": [((0, 0, 0), (200, 20, 8))],
              # a C on its back: a foot, a post and an arm 25 mm over the foot and past it
              "arm": [((0, 0, 0), (60, 20, 5)), ((0, 0, 5), (10, 20, 30)), ((0, 0, 30), (90, 20, 35))],
              "bracket": [((0, 0, 0), (60, 40, 12))], "cover": [((0, 0, 0), (90, 70, 4))],
              "white": [((0, 0, 0), (40, 40, 1))],
              "black": [((x, y, 1), (x + 10, y + 10, 1.4)) for x in (0, 20) for y in (10, 30)]}
    for name, boxes in shapes.items():
        b.write_tris(np.concatenate([c.box(*box) for box in boxes]), d / f"{name}.stl")
    return d


def near(touch, lo, hi, within=1.0):
    return np.allclose(touch.lo, lo, atol=within) and np.allclose(touch.hi, hi, atol=within)


def test_the_build_and_the_review_tell_a_thin_part_and_an_abs_bar(studio, parts, tmp_path, capsys):
    out = tmp_path / "p.3mf"
    project = b.Project([b.Plate("p", [b.Part(parts / "thin.stl", 1, params={"brim_type": "no_brim"}),
                                       b.Part(parts / "thin.stl", 1, name="held")]),
                         b.Plate("q", [b.Part(parts / "bar.stl", 2)])],
                        [b.Filament(PLA), b.Filament(ABS)])
    slices = b.build(project, studio, out)
    # the studio's own brim holds the second thin part, and gives the bar none
    thin, held, bar = (m.risks for plate in slices for m in plate.parts)
    assert len(thin) == len(bar) == 1 and held == []
    assert "90 mm tall" in thin[0] and "brim no_brim" in thin[0] and "brim_width 8" in thin[0]
    assert "201 mm of ABS" in bar[0] and "gives it none" in bar[0] and "brim_width 8" in bar[0]
    b.report(out, project, slices)
    assert f"! {bar[0]}" in capsys.readouterr().out
    assert r.review(out, studio)["flags"] == thin + bar


def test_the_template_cases_raise_nothing(studio, parts, tmp_path):
    process = {"wall_loops": "4", "sparse_infill_density": "20%", "sparse_infill_pattern": "gyroid",
               "enable_support": "1", "seam_position": "back"}
    bracket = b.Part(parts / "bracket.stl", down=(0, 0, -1))
    cover = b.Part(parts / "cover.stl", 2, down=(0, 0, 1), params={"wall_loops": "2"})
    white, black = (b.Part(parts / f"{n}.stl", k, together=1, at=(128, 128)) for k, n in ((1, "white"), (2, "black")))
    cases = [b.Project([b.Plate("parts", [bracket, b.replace(cover, filament=1)])], [b.Filament(PLA)], process),
             b.Project([b.Plate("1", [bracket]), b.Plate("2", [cover])], [b.Filament(PLA), b.Filament(PETG)], process),
             b.Project([b.Plate("tiles", [white, black], (30, 180))], [b.Filament(PLA), b.Filament(PLA, "#000000")],
                       {"brim_type": "no_brim"})]
    for project in cases:
        for plate in b.build(project, studio, tmp_path / "p.3mf"):
            assert [m.risks for m in plate.parts] == [[] for _ in plate.parts]
    # the tile's two colours, less the tower the plate has them share
    tile = plate.parts[0]
    assert set(tile.weights) == {1, 2} and all(tile.weights[n] < plate.weights[n] for n in (1, 2))


@pytest.fixture(scope="module")
def held_arm(studio, parts, tmp_path_factory):
    """The arm with support and without, on two plates, and stood on its end on the second."""
    out = tmp_path_factory.mktemp("arm") / "p.3mf"
    on = {"enable_support": "1", "support_type": "normal(auto)"}
    project = b.Project([b.Plate("bare", [b.Part(parts / "arm.stl")]),
                         b.Plate("held", [b.Part(parts / "arm.stl", params=on)]),
                         b.Plate("end", [b.Part(parts / "arm.stl", down=(-1, 0, 0), turn=30, params=on)])],
                        [b.Filament(PLA)])
    return project, b.build(project, studio, out), out


def test_the_support_told_is_the_support_sliced(held_arm):
    bare, held, _ = held_arm[1]
    [without], [arm] = bare.parts, held.parts
    assert without.support == {} and b.support_lines(without) == []
    # all the G-code lays down is the plate's weight, and what support added to the plate is the support told
    assert sum(arm.weights.values()) == pytest.approx(held.grams, abs=0.05)
    assert arm.support[1] == pytest.approx(held.grams - bare.grams, rel=0.05)


def test_support_is_told_by_the_faces_it_touches(held_arm):
    _, held, end = held_arm[1]
    [arm] = held.parts
    # on the foot's top and on the bed past it, up to the arm's underside, in the STL's own millimetres
    [foot], [under] = arm.on_part, arm.under
    assert foot.faces == (0, 0, 1) and near(foot, (10, 0, 5), (60, 20, 5)) and foot.cm2 == pytest.approx(10, rel=0.1)
    assert under.faces == (0, 0, -1) and under.lo[2] == under.hi[2] == 30 and under.hi[0] == pytest.approx(90, abs=1)
    assert 5 < arm.on_bed < 15
    assert "stands on the bed" in b.support_lines(arm)[0] and "facing -z" in b.support_lines(arm)[-1]
    # stood on its end the arm needs none
    assert end.parts[0].under == []


def test_support_of_a_part_that_was_laid_down_is_told_as_it_was_drawn(studio, parts, tmp_path):
    out = tmp_path / "p.3mf"
    laid = b.Part(parts / "arm.stl", down=(1, 0, 0), turn=30,
                  params={"enable_support": "1", "support_type": "normal(auto)"})
    [plate] = b.build(b.Project([b.Plate("p", [laid])], [b.Filament(PLA)]), studio, out)
    # the arm's end is down: the foot's end and the post's inner wall hang over the bed
    post_wall, foot_end = plate.parts[0].under
    assert post_wall.faces == foot_end.faces == (1, 0, 0)
    assert near(post_wall, (10, 0, 5), (10, 20, 30)) and near(foot_end, (60, 0, 0), (60, 20, 5))
    # a review knows the file the studio was given, laid on its face
    [seen] = r.review(out, studio)["slice"]["plates"][0]["parts"]
    assert [t.lo[2] for t in seen.under] == pytest.approx([80, 30], abs=0.1)
    assert seen.support == pytest.approx(plate.parts[0].support)


def test_two_filaments_changed_between_nozzles_go_to_their_parts(studio, parts, tmp_path):
    [plate] = b.build(b.Project([b.Plate("p", [b.Part(parts / "bracket.stl", 1), b.Part(parts / "cover.stl", 2)])],
                                [b.Filament(PLA), b.Filament(PLA, "#000000")], printer="Bambu Lab H2D 0.4 nozzle"),
                      studio, tmp_path / "p.3mf")
    assert [set(m.weights) for m in plate.parts] == [{1}, {2}]


@pytest.mark.parametrize("params", [{"layer_height": "0.08"}, {"raft_layers": "2"}])
def test_thin_layers_and_a_raft_leave_the_faces_where_they_are(studio, parts, tmp_path, params):
    arm = b.Part(parts / "arm.stl", params={"enable_support": "1", "support_type": "normal(auto)", **params})
    [plate] = b.build(b.Project([b.Plate("p", [arm])], [b.Filament(PLA)]), studio, tmp_path / "p.3mf")
    [seen] = plate.parts
    assert [t.lo[2] for t in seen.on_part] == [5]
    assert {t.lo[2] for t in seen.under} == ({0, 30} if "raft_layers" in params else {30})
    assert seen.on_bed > 5


def edited(path, out, edit):
    with zipfile.ZipFile(path) as z, zipfile.ZipFile(out, "w") as o:
        for name in z.namelist():
            o.writestr(name, edit(name, z.read(name).decode()) if name.endswith((".config", "3dmodel.model"))
                       else z.read(name))
    return out


def test_copies_of_one_object_are_read_each_where_it_stands(studio, parts, tmp_path):
    out = tmp_path / "p.3mf"
    b.export(b.Project([b.Plate("p", [b.Part(parts / "arm.stl", at=(80, 60), params={"enable_support": "1"})])],
                       [b.Filament(PLA)]), studio, out)

    def twice(name, text):
        if name == "3D/3dmodel.model":
            item = re.search(r"<item [^>]*/>", text).group(0)
            moved = re.sub(r'transform="[^"]*"', 'transform="0 1 0 -1 0 0 0 0 1 250 80 0"', item)
            return text.replace(item, item + re.sub(r'p:UUID="0', 'p:UUID="1', moved))
        if name.endswith("model_settings.config"):
            one = re.search(r"<model_instance>.*?</model_instance>", text, re.S).group(0)
            two = one.replace('"instance_id" value="0"', '"instance_id" value="1"')
            two = re.sub(r'("identify_id" value=")\d+', r"\g<1>9999", two)
            return text.replace(one, one + two)
        return text
    first, second = b.sliced(edited(out, tmp_path / "two.3mf", twice), studio)[0].parts
    assert first.name == second.name == "arm"
    for copy in (first, second):
        assert near(copy.under[0], (-35, -10, 30), (45, 10, 30), 3)


def test_a_project_that_does_not_slice_is_still_checked(studio, parts, tmp_path, capsys):
    out = tmp_path / "p.3mf"
    b.export(b.Project([b.Plate("p", [b.Part(parts / "bar.stl", at=(250, 250))])], [b.Filament(ABS)]), studio, out)
    review = r.review(out, studio, {"hour_price": 1.0})
    assert not review["slice"]["ok"] and review["cost"] == []
    assert any("of ABS" in f and "not sliced" in f for f in review["flags"])
    r.show(review)
    assert "no cost: it takes the slice" in capsys.readouterr().out
    r.show({**review, "cost": None})
    assert "no cost" not in capsys.readouterr().out


def test_the_review_tells_what_is_worth_checking(studio, held_arm, capsys):
    r.show(r.review(held_arm[2], studio))
    told = capsys.readouterr().out
    assert "  ? arm: support stands on the part" in told and f"  ? {b.QUICK}\n" in told


def test_the_review_prices_a_project(studio, held_arm, monkeypatch, capsys):
    _, slices, out = held_arm
    monkeypatch.setattr("sys.argv", ["review_3mf.py", str(out), "--spool-price", f"{PLA}=20"])
    r.main()
    printed = capsys.readouterr().out
    total = sum(s.grams + 2 for s in slices) * 0.02
    assert f"total: {total:.2f}" in printed and "arm: support" in printed
    monkeypatch.setattr("sys.argv", ["review_3mf.py", str(out), "--hour-price", "1", "--json"])
    r.main()
    told = json.loads(capsys.readouterr().out)
    assert told["cost"][0]["machine"] == pytest.approx(slices[0].minutes / 60, abs=0.01)
    assert told["cost"][0]["total"] == told["cost"][0]["parts"][0]["total"] == told["cost"][0]["machine"]
    assert told["slice"]["plates"][1]["parts"][0]["under"][0]["faces"] == [0, 0, -1]


@pytest.mark.parametrize("arguments, words", [(["--watts", "100"], "both"),
                                              (["--margin", "0.3"], "need a price"), (["--spool", "750"], "need a price"),
                                              (["--spool-price", "20", "--spool", "0"], "above 0 g"),
                                              (["--spool-price", "20", "--spool-price", "3"], "MATERIAL=PRICE")])
def test_prices_that_do_not_fit_stop(monkeypatch, capsys, arguments, words):
    monkeypatch.setattr("sys.argv", ["review_3mf.py", "p.3mf", *arguments])
    with pytest.raises(SystemExit):
        r.main()
    assert words in capsys.readouterr().err
