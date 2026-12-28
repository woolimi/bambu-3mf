"""The summary page: its drawings and 3D views, what it says of the check beside it, and its numbers against real slices."""
import base64
import json
import re
import shutil
import subprocess
import sys
from collections import Counter

import numpy as np
import pytest

import bambu3mf as b
import build_agensi as g
import check_printers as c
import summary_page as s
from conftest import ROOT
from test_agensi import ARM, alone, loaded, prism

L = prism([(0, 0), (60, 0), (60, 8), (8, 8), (8, 45), (0, 45)], [(0, 1, 2), (0, 2, 3), (0, 3, 4), (0, 4, 5)], 24)


def standing_l():
    """The L as seen from above when it lies on its side."""
    return L[:, :, [0, 2, 1]][:, ::-1]


def area(loops):
    return sum(b.loop_area(loop) for loop in loops)


def test_a_footprint_follows_the_part_and_its_number_lies_on_it():
    loops, inside = s.footprint(standing_l())
    assert len(loops) == 1 and area(loops) == pytest.approx(60 * 8 + 8 * 37, rel=0.02)
    assert np.concatenate(loops).min(0) == pytest.approx([0, 0], abs=0.3)
    assert np.concatenate(loops).max(0) == pytest.approx([60, 45], abs=0.3)
    assert inside[0] < 8 or inside[1] < 8


def test_a_footprint_keeps_its_holes_and_a_thin_sheet_its_box():
    four = [c.box((0, 0, 0), (30, 5, 2)), c.box((0, 25, 0), (30, 30, 2)), c.box((0, 0, 0), (5, 30, 2)), c.box((25, 0, 0), (30, 30, 2))]
    loops, _ = s.footprint(np.concatenate(four))
    assert len(loops) == 2 and area(loops) == pytest.approx(900 - 400, rel=0.02)
    loops, inside = s.footprint(c.box((10, 0, 0), (10.1, 20, 30)))
    assert len(loops) == 1 and area(loops) == pytest.approx(2, rel=0.01) and inside == pytest.approx([10.05, 10])


def test_a_face_on_another_part_of_the_object_is_no_overhang():
    base, on, off = c.box((0, 0, 0), (40, 40, 2)), c.box((5, 5, 2), (25, 25, 4)), c.box((5, 5, 8), (25, 25, 10))
    assert b.overhang([base]) == 0
    assert b.overhang([base, on]) == pytest.approx(0, abs=0.05)
    assert b.overhang([base, off]) == pytest.approx(4, abs=0.05)
    # two large faces together, and an arm out over the bed
    wide, arm = c.box((0, 0, 0), (200, 200, 2)), c.box((200, 0, 1), (215, 10, 2))
    assert b.overhang([wide, wide + [0, 0, 2], arm]) == pytest.approx(1.5, abs=0.05)
    assert b.overhang([np.concatenate([base, off])]) == pytest.approx(4)


@pytest.mark.parametrize("minutes, told", [(0.4, "0 min"), (59.4, "59 min"), (59.6, "1 h 00 min"), (125, "2 h 05 min")])
def test_a_time_is_told_in_hours_and_minutes(minutes, told):
    assert s.duration(minutes) == told


def test_what_is_not_checked_names_the_other_skill_or_the_check_beside_it(tmp_path):
    for name in ("bambu3mf.py", "summary_page.py"):
        shutil.copyfile(ROOT / "templates" / name, tmp_path / name)
    page = loaded(tmp_path / "summary_page.py")
    without = page.unchecked(tmp_path / "my rig.3mf")
    assert page.PRO in without and "<details>" in without and "preflight.py" not in without
    (tmp_path / "preflight.py").touch()
    beside = page.unchecked(tmp_path / "my rig.3mf")
    assert "python3 preflight.py &#x27;my rig.3mf&#x27;" in beside
    assert "Agensi" not in beside and "Pro" not in beside and "<table" not in beside
    for text in (without, beside):
        assert all(what in text for what in page.UNCHECKED)
        assert "$" not in text and "<a" not in text and "<button" not in text


def test_the_readme_compares_the_same_features():
    readme = (ROOT / "README.md").read_text()
    rows = "\n".join(f"| {name} | {'Yes' if free else 'No'} | Yes |" for name, free in s.FEATURES)
    assert f"|---|---|---|\n{rows}\n\n" in readme and s.PRO in " ".join(readme.split())


@pytest.fixture(scope="module")
def rig(studio, tmp_path_factory):
    """Two plates of two filaments: copies laid on their side, arms on support, and an object of two parts."""
    d = tmp_path_factory.mktemp("rig")
    for name, tris in (("bracket", L), ("arm", ARM), ("base", c.box(*c.PLATE)),
                       ("marks", np.concatenate([c.box(*block) for block in c.BLOCKS]))):
        b.write_tris(tris, d / f"{name}.stl")
    bracket = b.Part(d / "bracket.stl", down=(0, 1, 0), params={"wall_loops": "5"}, role="holds <the> servo & its horn")
    arm = b.Part(d / "arm.stl", params={"brim_type": "outer_only", "brim_width": "3"})
    arm_supported = b.Part(d / "arm.stl", 2, params={"enable_support": "1", "brim_type": "no_brim"}, name="held")
    project = b.Project([b.Plate("one", [bracket, bracket, arm]),
                         b.Plate("two", [arm_supported, b.Part(d / "base.stl", 1, together=1),
                                         b.Part(d / "marks.stl", 2, together=1)])],
                        [b.Filament("Bambu PLA Basic", "#FFFFFF"), b.Filament("Bambu PETG Basic", "#2A66C8")],
                        {"wall_loops": "3", "sparse_infill_density": "20%", "sparse_infill_pattern": "gyroid"})
    out = d / "rig.3mf"
    slices = b.build(project, studio, out)
    prices = {"spool_price": {"Bambu PLA Basic": 20}, "hour_price": 0.5}
    return out, project, slices, prices, s.write_summary(out, project, slices, prices)


def test_the_numbers_are_those_of_the_slices(rig):
    out, project, slices, prices, path = rig
    assert path == out.with_name("rig-summary.html")
    text = path.read_text(encoding="utf-8")
    costs = b.cost((project, slices), **prices)
    assert f"<dt>Print time</dt><dd>{s.duration(sum(p.minutes for p in slices))}</dd>" in text
    assert f"<dt>Filament</dt><dd>{sum(p.grams for p in slices):.1f} g</dd>" in text
    assert f"<dt>Cost</dt><dd>{sum(p.total for p in costs):.2f}<small>Without Bambu PETG Basic: no price" in text
    for plate, cost in zip(slices, costs):
        assert (f'<h3>Plate {plate.plate}</h3><p class="numbers">{s.duration(plate.minutes)} · {plate.grams:.1f} g · '
                f"cost {cost.total:.2f}</p>") in text
    assert "Bambu Lab P2S 0.4 nozzle" in text
    unpriced = s.summary_html(out, project, slices)
    assert "No prices given" in unpriced and "· cost" not in unpriced


def test_every_part_has_its_footprint_on_the_bed(rig):
    out, project, slices, _, path = rig
    drawings = re.findall(r"<svg viewBox.*?</svg>", path.read_text(encoding="utf-8").split("<h2>Parts")[0], re.S)
    assert [d.count('<path class="part"') for d in drawings] == [len(p.parts) for p in project.plates] == [3, 3]
    for d in drawings:
        points = np.array(re.findall(r"[ML]([\d.-]+) ([\d.-]+)", "".join(re.findall(r'class="part" d="([^"]+)"', d))), float)
        assert (points >= 0).all() and (points <= 256).all()
    # the objects of the page are those of the slice, in the same order
    _, placed = s.placed(out)
    assert [[own["name"] for own, _ in objects] for objects in placed] == [[m.name for m in p.parts] for p in slices]


def test_each_part_is_listed_once_with_its_own_settings_and_reason(rig):
    text = rig[4].read_text(encoding="utf-8")
    rows = re.findall(r'<tr><th scope="row"><span.*?</tr>', text)
    cells = [re.findall(r"<td[^>]*><span>(?:<i[^>]*></i>)?(.*?)</span>", row) for row in rows]
    assert len(rows) == 5
    by = {re.search(r"</span> (\w+)", row).group(1): (row, cell) for row, cell in zip(rows, cells)}
    assert "bracket × 2" in by["bracket"][0] and "holds &lt;the&gt; servo &amp; its horn" in by["bracket"][0]
    assert by["bracket"][1] == ["Bambu PLA Basic", "5", "20% gyroid", "Off", "Automatic"]
    assert by["arm"][1][-1] == "Outer, 3 mm" and "No reason noted" in by["arm"][0]
    held = next(m for m in rig[2][1].parts if m.name == "held")
    assert by["held"][1] == ["Bambu PETG Basic", "3", "20% gyroid", f"Tree, {sum(held.support.values()):.1f} g", "None"]


def test_the_warnings_are_the_builds(rig):
    text = rig[4].read_text(encoding="utf-8").split("<h2>Warnings")[1]
    risks = [risk for plate in rig[2] for made in plate.parts for risk in made.risks]
    assert risks and text.count("<li><svg") == len(risks) + 1
    assert "Plate one: arm: support off over 3.0 cm² of faces turned down" in text
    assert "Plate two: held: support" in text and "holds up" in text


def test_the_page_fetches_nothing(rig):
    text = rig[4].read_text(encoding="utf-8")
    # its scripts are its own, and ask for nothing
    assert not re.search(r"https?:|//\w|\bsrc=|\bhref=|url\(|@import|<link", text)
    assert not re.search(r"\bfetch\b|XMLHttpRequest|WebSocket|EventSource|sendBeacon|\bimport\b|\bWorker\b", s.VIEW)
    assert re.findall(r"<script[^>]*>", text) == ['<script type="application/json" id="solids">', "<script>"]


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_the_views_script_is_whole(tmp_path):
    (tmp_path / "view.js").write_text(s.VIEW)
    done = subprocess.run(["node", "--check", tmp_path / "view.js"], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


def decoded(text):
    """The 3D views' data of a page, and each shape's corners in millimetres and faces."""
    data = json.loads(re.search(r'<script type="application/json" id="solids">(.*?)</script>', text, re.S).group(1))
    shapes = []
    for shape in data["shapes"]:
        points, faces = (np.frombuffer(base64.urlsafe_b64decode(shape[k]), "<u2").reshape(-1, 3) for k in "vt")
        assert faces.max() == len(points) - 1
        shapes.append((points / 65535 * shape["size"], faces))
    return data, shapes


def test_the_3d_data_is_the_plates_parts_where_they_stand(rig):
    text = rig[4].read_text(encoding="utf-8")
    data, shapes = decoded(text)
    cfg, plates = s.placed(rig[0])
    assert data["bed"] == list(np.ptp(s.bed_area(cfg), axis=0))
    assert len(data["plates"]) == len(plates) == text.count('<div class="view"><svg viewBox') == 2
    for plate, objects in zip(data["plates"], plates):
        solids = [solid for _, parts in objects for solid in parts]
        assert len(plate) == len(solids)
        for (i, x, y, z, _, colour), solid in zip(plate, solids):
            points = shapes[i][0] + [x, y, z]
            assert points.min(0) == pytest.approx(solid.tris.min((0, 1)), abs=0.02)
            assert points.max(0) == pytest.approx(solid.tris.max((0, 1)), abs=0.02)
            assert colour == cfg["filament_colour"][solid.filament - 1]
    # each figure lists the numbers its solids go by, and a copy shares its mesh
    listed = [set(re.findall(r"<li><b>(\d+)</b>", f)) for f in re.findall(r"<figure>.*?</figure>", text, re.S)]
    assert listed == [{str(row[4]) for row in plate} for plate in data["plates"]]
    assert data["plates"][0][0][0] == data["plates"][0][1][0]


def ball(n, r=20.0):
    """A closed ball of about 2 n² triangles."""
    up, round_ = np.linspace(0, np.pi, n + 1), np.linspace(0, 2 * np.pi, n + 1)
    at = r * np.array([[(np.sin(u) * np.cos(v), np.sin(u) * np.sin(v), np.cos(u)) for v in round_] for u in up])
    a, b_, c_, d = at[:-1, :-1], at[1:, :-1], at[1:, 1:], at[:-1, 1:]
    tris = np.concatenate([np.stack([a, b_, c_], 2).reshape(-1, 3, 3), np.stack([a, c_, d], 2).reshape(-1, 3, 3)]).round(4)
    return tris - tris.min((0, 1))


def volume(points, faces):
    a, b_, c_ = (points[faces[:, k]] for k in range(3))
    return (a * np.cross(b_, c_)).sum() / 6


def test_a_lighter_mesh_keeps_its_shape_and_bounds():
    shape = s.shaped(ball(60))
    points = shape.points / 65535 * shape.size
    faces = s.lighter(points, shape.faces, 1000)
    assert 900 < len(faces) <= 1000
    assert volume(points, faces) == pytest.approx(volume(points, shape.faces), rel=0.02)
    used = points[np.unique(faces)]
    assert np.array_equal(used.min(0), points.min(0)) and np.array_equal(used.max(0), points.max(0))
    # flat faces cost nothing: a box cut into many comes back to its twelve
    n = 12
    grid = np.array([(x, y) for x in range(n) for y in range(n)], float)
    tiles = np.concatenate([np.stack([grid, grid + [1, 0], grid + [1, 1]], 1), np.stack([grid, grid + [1, 1], grid + [0, 1]], 1)])
    top = np.concatenate([tiles, np.full((*tiles.shape[:2], 1), float(n))], 2)
    sides = [np.roll(top, k, 2) for k in range(3)]
    cut = s.shaped(np.concatenate([*sides, *(n - side for side in sides)]))
    points = cut.points / 65535 * cut.size
    assert volume(points, s.lighter(points, cut.faces, 40)) == pytest.approx(volume(points, cut.faces), rel=1e-3)


def test_many_loose_pieces_still_come_under_the_cap():
    boxes = s.shaped(np.concatenate([c.box((x, y, 0), (x + 1, y + 1, 1)) for x in range(0, 40, 2) for y in range(0, 40, 2)]))
    assert len(boxes.faces) == 4800
    assert 0 < len(s.lighter(boxes.points / 65535 * boxes.size, boxes.faces, 500)) <= 500


def test_the_faces_are_shared_out_under_every_cap():
    # few keep theirs, the others share alike
    assert s.allowed([500, 50_000, 90_000], [Counter([0, 1, 2])]) == [500, 9750, 9750]
    # copies count for what is drawn, not for what the page holds
    assert s.allowed([50_000], [Counter({0: 3})]) == [s.PLATE_FACES]
    assert s.allowed([50_000], [Counter({0: 40})]) == [s.DRAWN_FACES // 40]
    many = s.allowed([50_000] * 10, [Counter([i]) for i in range(10)])
    assert sum(many) <= s.PAGE_FACES and set(many) == {s.PAGE_FACES // 10}


def test_the_page_holds_no_more_than_the_cap():
    balls = [b.Solid(str(k), 1, ball(110) * (1 + k / 10), *[np.zeros(3)] * 3, "") for k in range(2)]
    # a copy moved elsewhere is no new shape
    copy = b.Solid("copy", 1, balls[0].tris + [100, 50, 0], *[np.zeros(3)] * 3, "")
    text = s.views([[(balls[0], 1), (balls[1], 2), (copy, 1)]], ["#</script>"], np.array([(0, 0), (256, 0), (256, 256), (0, 256)]))
    assert "<" not in text and "/" not in re.sub(r'"#[^"]*"', "", text)
    data, shapes = decoded(f'<script type="application/json" id="solids">{text}</script>')
    assert len(shapes) == 2 and [row[0] for row in data["plates"][0]] == [0, 1, 0]
    assert 0.9 * s.PLATE_FACES < sum(len(faces) for _, faces in shapes) <= s.PLATE_FACES


def test_the_package_writes_the_page_unless_told_not_to(studio, tmp_path):
    g.build(tmp_path / "pkg")
    script = tmp_path / "pkg/make_3mf.py"
    b.write_tris(c.box(*c.PLATE), tmp_path / "plate.stl")
    (tmp_path / "p.json").write_text('{"parts": [{"stl": "plate.stl", "role": "a sheet"}]}')
    off = alone(script, "p.json", "--no-summary", cwd=tmp_path)
    assert off.returncode == 0 and (tmp_path / "p.3mf").is_file() and not list(tmp_path.glob("*.html"))
    (tmp_path / "pkg/preflight.py").touch()
    on = alone(script, "p.json", "--spool-price", "20", cwd=tmp_path)
    assert on.returncode == 0, on.stderr
    text = (tmp_path / "p-summary.html").read_text(encoding="utf-8")
    minutes, grams = re.search(r"plate 1: 0 h (\d\d) min, ([\d.]+) g", on.stdout).groups()
    total = re.search(r"^total: ([\d.]+)", on.stdout, re.M).group(1)
    assert f"{int(minutes)} min · {grams} g · cost {total}" in text and "a sheet" in text
    assert "python3 preflight.py p.3mf" in text and s.PRO not in text


def test_the_template_writes_the_page_unless_told_not_to(studio, tmp_path):
    for name in ("bambu3mf.py", "summary_page.py", "make_3mf.py"):
        shutil.copyfile(ROOT / "templates" / name, tmp_path / name)
    (tmp_path / "config.py").write_text(
        "from pathlib import Path\nclass SETTINGS:\n"
        f"    studio, studio_profiles, print = Path({str(studio.app)!r}), Path({str(studio.profiles)!r}), Path({str(tmp_path)!r})\n")
    for name in ("bracket", "cover"):
        b.write_tris(c.box(*c.PLATE), tmp_path / f"{name}.stl")
    for option, pages in (["--no-summary"], []), ([], ["parts-summary.html"]):
        done = subprocess.run([sys.executable, "make_3mf.py", "parts", *option], cwd=tmp_path, capture_output=True, text=True)
        assert done.returncode == 0, done.stderr
        assert [p.name for p in tmp_path.glob("*.html")] == pages
