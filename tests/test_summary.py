"""The summary page: its drawings and 3D views, what it says of the check beside it, and its numbers against real slices."""
import base64
import copy
import json
import html
import os
import re
import shlex
import shutil
import subprocess
import sys
from collections import Counter
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

import bambu3mf as b
import build_agensi as g
import check_printers as c
import summary_page as s
from conftest import ROOT
from test_agensi import ARM, alone, ascii_stl, loaded, prism

#: what the rig's slice is worth checking for: whose it is, and what kind
DOUBTS = [("held", "side")]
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
    out = tmp_path / "my rig.3mf"
    of = out, 6, 5, 2, "0.4"
    of = out, [], *of[1:]
    without, short = page.unchecked(*of), page.card(out, [], 3)
    # the skill and the line to give an agent in both, the comparison, open, in the section alone
    for text in (without, short):
        assert f">{page.PRO}</h3>" in text and f"<code>{page.ASK}</code>" in text and "preflight.py" not in text and "<details" not in text
    assert without.count("<tbody><tr>") == 1 and without.count('aria-label="Yes"') == \
        len(page.FEATURES) + sum(free for _, free in page.FEATURES)
    assert "<table" not in short and "<li>" not in short and '<a class="what" href="#unchecked">What Pro checks</a>' in short
    assert "3 places worth checking on this project, 4 checks not run</h2>" in short and "4 checks not run on this project</h2>" in page.card(out, [], 0)
    (tmp_path / "preflight.py").touch()
    beside, command = page.unchecked(*of), page.card(out, [], 3)
    for text in (beside, command):
        assert "<h2>Next: run the check</h2>" in text and "python3 preflight.py &#x27;my rig.3mf&#x27;</code>" in text and page.NO_STL in text
        assert "Agensi" not in text and "Pro" not in text and "PRO" not in text and "<table" not in text
    for text in (without, beside):
        assert all(f"<h3>{what}</h3>" in text for what in page.UNCHECKED) and text.count("<li>") == len(page.UNCHECKED)
        assert "6 parts on 2 plates, none checked" in text and "0.4 mm nozzle" in text and "5 different parts" in text and "need" in text.split("STL files in their assembled places")[0] and "<a" not in text
    assert all("$" not in text and text.count('class="copy"') == 1 for text in (without, short, beside, command))


def test_each_kind_of_thing_worth_checking_is_told_what_the_check_does_about_it():
    told = {"thin": s.SHAPES, "gap": s.SHAPES, "neck": s.SHAPES, "side": s.SIDES, "support": s.STANDS}
    for kind, lines in told.items():
        for checker in (False, True):
            assert f'<p class="with">{lines[checker]}</p>' in s.doubt_item("", "arm", 1, b.Doubt(kind, "seen"), 1, checker)


def printed(page):
    """The command of a page's text as its buttons copy it: the sidebar's has it, the last section's takes the line beside it."""
    [beside] = re.findall('data-copy="(.*?)"', page)
    [whole] = re.findall('<div class="ask"><code>(.*?)</code>', page)
    assert html.unescape(beside) == html.unescape(re.sub("<.*?>", "", whole))
    return html.unescape(beside)


@pytest.mark.parametrize("home, skill", [("home", "home/a skill"), ("elsewhere", "home/a skill"), ("home", "home/prints/my rig")])
def test_the_command_of_the_check_runs_as_it_is_copied(tmp_path, monkeypatch, home, skill):
    home, skill, folder = tmp_path / home, tmp_path / skill, tmp_path / "home/prints/my rig"
    for d in (home, skill, folder / "stl", tmp_path / "home/cad", tmp_path / "other"):
        d.mkdir(parents=True, exist_ok=True)
    for name in ("bambu3mf.py", "summary_page.py"):
        shutil.copyfile(ROOT / "templates" / name, skill / name)
    (skill / "preflight.py").write_text("import json, os, sys\nprint(json.dumps([os.getcwd(), *sys.argv[1:]]))\n")
    stls = [folder / "stl/arm.stl", folder / "it's a cover.stl", folder / "-foot.stl", tmp_path / "home/cad/post $1.stl", tmp_path / "other/foot.stl"]
    out = folder / "my rig.3mf"
    for path in (out, *stls):
        path.touch()
    monkeypatch.setenv("HOME", str(home))
    page = loaded(skill / "summary_page.py")
    # a part twice and one beside it: each file once
    project = b.Project([b.Plate("1", [b.Part(p) for p in (*stls[:3], stls[0])]), b.Plate("2", [b.Part(p) for p in stls[3:]])], [])
    of = page.lasting(project, None)
    text = page.unchecked(out, of, 5, 4, 2, "0.4") + page.card(out, of, 0)
    command = printed(text)
    # from its folder, and from anywhere
    for cwd in (folder, tmp_path):
        done = subprocess.run(["sh", "-c", command], cwd=cwd, capture_output=True, text=True, env={"HOME": str(home), "PATH": os.environ["PATH"]})
        assert done.returncode == 0, done.stderr
        where, project_file, option, *given = json.loads(done.stdout)
        assert [(Path(where) / g).resolve() for g in (project_file, *given)] == [p.resolve() for p in (out, *stls)]
        assert option == "--assembled" and all((Path(where) / g).is_file() for g in given)
    assert "stl/arm.stl" in shlex.split(command) and page.NO_STL not in text
    # beside the plates its start shows, on a line cut short, and no STL file
    card = page.card(out, of, 0)
    shown = html.unescape(re.sub("<.*?>", " ", card))
    assert '<code class="cut">cd ' in card and "my rig.3mf" in shown and "Copy command" in shown
    assert ".stl" not in shown and "--assembled" not in shown and command.startswith(re.search("cd .*?my rig.3mf'", shown).group())
    if home.name == "home":
        assert str(home) not in text and command.startswith("cd ~/") and "~/'cad/post $1.stl'" in command


def test_files_that_are_not_there_or_go_away_are_not_named(tmp_path):
    stl, work = tmp_path / "arm.stl", tmp_path / "work"
    work.mkdir()
    (work / "cup.stl").touch()
    stl.touch()
    def named(*paths):
        return s.lasting(b.Project([b.Plate("1", [b.Part(p) for p in paths])], []), work)
    assert named(stl) == [stl.resolve()]
    assert named(stl, tmp_path / "gone.stl") == [] == named(stl, work / "cup.stl")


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
        assert (f'<h3>Plate {plate.plate}</h3><p class="numbers"><span>{s.duration(plate.minutes)}</span>'
                f"<span>{plate.grams:.1f} g</span><span>cost {cost.total:.2f}</span></p>") in text
    assert "Bambu Lab P2S 0.4 nozzle" in text
    unpriced = s.summary_html(out, project, slices)
    assert "No prices given" in unpriced and "<span>cost" not in unpriced
    warned = re.search(r'<dt>Warnings</dt><dd><a class="(\w+)" href="#warnings">(\d+)</a>', text).groups()
    assert warned == ("bad", str(text.split('id="doubts"')[0].count('<li><svg')))
    assert f"<dt>Plates</dt><dd>{len(slices)}</dd>" in text
    assert f'<dt>Parts</dt><dd><a href="#parts">{sum(len(p.parts) for p in project.plates)}</a><small>5 different</small></dd>' in text


def test_what_is_worth_checking_is_the_slices_and_lies_on_its_part(rig):
    out, project, slices, _, path = rig
    assert [(made.name, doubt.kind) for p in slices for made, doubt, _ in b.worth_checking(p.parts)] == DOUBTS
    # a place on the bracket's copies and one on the second part of the object of two
    one, two = (copy.deepcopy(p) for p in slices)
    for made in one.parts[:2]:
        made.doubts.append(b.Doubt("thin", "thin <place>, 0.6 mm near z 5 mm", 0, (1.0, 2.0, 5.0)))
    two.parts[1].doubts.append(b.Doubt("neck", "narrow section at z 3 mm", 1, (4.0, 4.0, 3.0), 2.5))
    text = s.summary_html(out, project, [one, two])
    items = [html.unescape(re.sub("<[^>]*>", " ", item)) for item in re.findall("<li><svg.*?</li>", text.split('id="doubts"')[1])]
    want = [("Plate one", "2 x bracket", "Thin <place>, 0.6 mm near z 5 mm"), ("Plate two", "held", two.parts[0].doubts[0].text),
            ("Plate two", two.parts[1].name, "Narrow section at z 3 mm")]
    assert len(items) == len(want) and '<a class="maybe" href="#doubts">3</a>' in text
    for item, words, does in zip(items, want, (s.SHAPES, s.SIDES, s.SHAPES)):
        assert all(word in " ".join(item.split()) for word in words) and does[0] in item
    marks = decoded(text)[0]["marks"]
    _, there = s.placed(out)
    rows = {re.search(r"</span> (\w+)", row).group(1): (int(re.search(r">(\d+)<", row).group(1)), s.DOT in row)
            for row in re.findall(r'<tbody><tr><th scope="row"><span.*?</th>', text)}
    assert {name for name, (_, dot) in rows.items() if dot} == {"bracket", "held", "marks"}
    assert [m[0] for m in marks[0]] == [rows["bracket"][0]] * 2 and [m[0] for m in marks[1]] == [rows["marks"][0]]
    for mark, (_, solids) in zip(marks[0], there[0]):
        assert mark[1:4] == pytest.approx(solids[0].tris.min((0, 1)) + [1, 2, 5], abs=0.02)
    assert marks[1][0][4] == 2.5
    # its number in the list of each plate has the dot too
    listed = [set(re.findall(r"<li><b>(\d+)</b>[^<]*<i class=\"dot", f)) for f in re.findall(r"<figure .*?</figure>", text, re.S)]
    assert listed == [{str(rows["bracket"][0])}, {str(rows[name][0]) for name in ("held", "marks")}]


def test_the_bars_add_up_to_the_totals(rig):
    _, _, slices, _, path = rig
    text = path.read_text(encoding="utf-8")
    time, grams = (re.search(rf'<div class="bar {kind}"[^>]*>(.*?)</div>', text).group(1) for kind in ("time", "grams"))
    minutes = [float(v) for v in re.findall(r"flex-grow:([\d.]+)", time)]
    assert minutes == pytest.approx([100 * p.minutes / sum(p.minutes for p in slices) for p in slices], abs=0.001)
    # each leads to its plate, and is told in words too
    for i, plate in enumerate(slices, 1):
        assert text.count(f'href="#plate-{i}"') == 2 and text.count(f'<figure id="plate-{i}">') == 1
        assert f"<span>Plate {plate.plate}</span><b>{s.duration(plate.minutes)}</b>" in text
    weights = [float(v) for v in re.findall(r"flex-grow:([\d.]+)", grams)]
    used = [sum(p.weights.get(n, 0) for p in slices) for n in (1, 2)]
    assert weights == pytest.approx([100 * g / sum(used) for g in used], abs=0.001) and sum(used) == pytest.approx(sum(p.grams for p in slices), abs=0.1)
    for weight, name, colour in zip(used, ("Bambu PLA Basic", "Bambu PETG Basic"), ("#FFFFFF", "#2A66C8")):
        assert f"background:{colour}" in grams and f"<span>{name}</span><b>{weight:.1f} g</b>" in text

def test_every_part_has_its_footprint_on_the_bed(rig):
    out, project, slices, _, path = rig
    drawings = re.findall(r"<svg viewBox.*?</svg>", path.read_text(encoding="utf-8").split('<div class="board">')[1].split('id="parts"')[0], re.S)
    assert [d.count('<path class="part"') for d in drawings] == [len(p.parts) for p in project.plates] == [3, 3]
    for d in drawings:
        points = np.array(re.findall(r"[ML]([\d.-]+) ([\d.-]+)", "".join(re.findall(r'class="part" d="([^"]+)"', d))), float)
        assert (points >= 0).all() and (points <= 256).all()
    # the objects of the page are those of the slice, in the same order
    _, placed = s.placed(out)
    assert [[own["name"] for own, _ in objects] for objects in placed] == [[m.name for m in p.parts] for p in slices]


def test_each_part_is_listed_once_with_its_own_settings_and_reason(rig):
    text = rig[4].read_text(encoding="utf-8")
    rows = re.findall(r'<tbody><tr><th scope="row"><span.*?</tbody>', text)
    cells = [re.findall(r"<td[^>]*><span>(?:<i[^>]*></i>)?(.*?)</span>", row) for row in rows]
    assert len(rows) == 5
    by = {re.search(r"</span> (\w+)", row).group(1): (row, cell) for row, cell in zip(rows, cells)}
    assert "bracket ×\u00a02" in by["bracket"][0] and "holds &lt;the&gt; servo &amp; its horn" in by["bracket"][0]
    assert by["bracket"][1] == ["one", "Bambu PLA Basic", "5", "20% gyroid", "Off", "Automatic"]
    assert by["arm"][1][-1] == "Outer <small>3\u00a0mm</small>" and "No reason noted" in by["arm"][0]
    held = next(m for m in rig[2][1].parts if m.name == "held")
    assert by["held"][1] == ["two", "Bambu PETG Basic", "3", "20% gyroid", f"Tree <small>{sum(held.support.values()):.1f}\u00a0g</small>", "None"]
    # what a part has of its own is set off, and nothing else
    assert re.findall('data-label="(\\w+)" class="own"', by["bracket"][0]) == ["Walls"]
    assert re.findall('data-label="(\\w+)" class="own"', by["held"][0]) == ["Support", "Brim"]
    assert "own" not in by["base"][0]


def test_what_to_act_on_stands_beside_and_the_rest_under_the_plates(rig, tmp_path):
    out, project, slices, _, path = rig
    for name in ("bambu3mf.py", "summary_page.py"):
        shutil.copyfile(ROOT / "templates" / name, tmp_path / name)
    (tmp_path / "preflight.py").touch()
    beside = loaded(tmp_path / "summary_page.py").summary_html(out, project, slices)
    lead = f"{len(DOUBTS)} place worth checking on this project, 4 checks not run"
    for text, head, last, label in ((path.read_text(encoding="utf-8"), lead, "Not checked on this project", "Not checked"),
                                    (beside, "Next: run the check", "Next: run the check", "To check")):
        # the order of a narrow page and of paper
        assert text.count("<aside") == 1
        above, rest = text.split("<aside")
        aside, board = rest.split("</aside>")
        assert [re.findall("<h2>(.*?)</h2>", part) for part in (above, aside, board)] == [
            ["Time by plate", "Filament by material"], ["Warnings", "Worth checking", head], ["Plates", "Parts", last]]
        assert re.findall('<section[^>]* id="(.*?)"', aside) == ["warnings", "doubts", "next"]
        assert re.findall('<section[^>]* id="(.*?)"', board) == ["parts", "unchecked"]
        held = sum(sum(made.support.values()) for plate in slices for made in plate.parts)
        assert f'<details class="support"><summary>Support, {held:.1f} g in all</summary>' in aside.split("<h2>Worth")[0]
        free = label == "Not checked"
        for part in (aside, board):
            assert ("preflight.py" in part) != free and (s.PRO in part) == (s.ASK in part) == free
        assert '<th scope="col">Pro' not in aside and ('<th scope="col">Pro' in board) == free
        # the figures lead to their sections, the last two to what is worth checking and to the checks not run
        pill = s.PILL if free else ""
        assert '<dt>Parts</dt><dd><a href="#parts">6</a>' in above and f'href="#warnings">' in above
        assert f'<dt>Worth checking</dt><dd><a class="maybe" href="#doubts">{len(DOUBTS)}</a></dd></div>\n<div><dt>{label}{pill}</dt><dd><a href="#unchecked">4</a></dd></div></dl>' in above
        # what is worth checking shows in both, and is told by what would measure it
        items = re.findall("<li><svg.*?</li>", aside.split('id="doubts"')[1].split("</section>")[0])
        assert len(items) == len(DOUBTS) and all(s.SIDES[not free] in item and s.SIDES[free] not in item for item in items)
        rows = re.findall(r'<tbody><tr><th scope="row"><span.*?</tbody>', board)
        assert len(rows) == 5
        for row in rows:
            assert re.findall('data-label="(.*?)"[^>]*><span>.', row) == ["Plate", "Material", "Walls", "Infill", "Support", "Brim"]
            # the reason once for its column and once for the line under a narrow row
            assert re.search('<td class="why">([^<]+)</td></tr><tr class="why"><td colspan="8">\\1</td></tr>', row)


def test_the_page_alone_scrolls():
    assert not re.search(r"overflow(-y)?:(auto|scroll)|max-height", s.STYLE)
    # the sidebar stays only on a wide screen, and only where the script found that it fits
    wide = re.search(r"@media screen and \(min-width:1100px\) \{(.*?\}) \}\n(?=@media)", s.STYLE, re.S)
    assert "aside.stays { position:sticky; top:0; }" in wide.group(1)
    assert s.STYLE.count("sticky") == 1 and "fixed" not in s.STYLE


def test_a_drawn_part_goes_by_the_number_of_its_row(rig):
    text = rig[4].read_text(encoding="utf-8")
    listed = set(re.findall(r'<span class="n">(\d+)</span>', text))
    for figure, plate in zip(re.findall(r"<figure .*?</figure>", text, re.S), decoded(text)[0]["plates"]):
        assert sorted(re.findall(r'<path class="part"[^>]* data-n="(\d+)"', figure)) == sorted(str(row[4]) for row in plate)
    assert listed == {str(row[4]) for plate in decoded(text)[0]["plates"] for row in plate}


def luminance(colour):
    parts = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return np.dot([v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in parts], [0.2126, 0.7152, 0.0722])


def test_a_small_print_fills_its_bars():
    plate = b.Sliced(plate="1", minutes=0.4, grams=0.3, metres={}, weights={1: 0.2, 2: 0.1}, nozzles={}, parts=[])
    text = s.shares([plate], {"filament_colour": ["#fff", "#000"], "filament_settings_id": ["PLA", "PETG"]})
    time, *grams = map(float, re.findall(r"flex-grow:([\d.]+)", text))
    assert time == 100 and grams == pytest.approx([66.667, 33.333], abs=0.01)


def test_support_on_a_part_is_said_to_come_from_the_slice(rig):
    out, project, slices, _, path = rig
    plates = copy.deepcopy(slices)
    plates[0].parts[0].doubts.append(b.Doubt("support", "support stands on the part", 0, (1.0, 1.0, 1.0)))
    text = s.summary_html(out, project, plates)
    assert "is read from the slice" in text and text.count(s.STANDS[0]) == 1
    assert "is read from the slice" not in path.read_text(encoding="utf-8")


def test_a_part_alone_and_in_an_object_of_two_tell_their_own(studio, tmp_path):
    b.write_tris(c.box((0, 0, 0), (20, 20, 5)), tmp_path / "foot.stl")
    b.write_tris(c.box((0, 0, 5), (10, 10, 9)), tmp_path / "knob.stl")
    foot = b.Part(tmp_path / "foot.stl")
    project = b.Project([b.Plate("1", [foot, foot, replace(foot, together=1), b.Part(tmp_path / "knob.stl", together=1)])],
                        [b.Filament("Bambu PLA Basic")])
    slices = b.build(project, studio, tmp_path / "p.3mf")
    assert [made.name for made in slices[0].parts] == ["foot"] * 3
    for made, area in zip(slices[0].parts, (3, 3, 10)):
        made.doubts[:] = [b.Doubt("side", f"{area}.0 cm² of faces turned down")]
    text = s.summary_html(tmp_path / "p.3mf", project, slices).split('id="doubts"')[1]
    assert re.findall(r"</span>([^<]*)</h3><p class=\"cause\">(\S+)", text) == [("2 x foot", "3.0"), ("foot", "10.0")]


def test_a_warning_is_marked_in_red_and_told_in_ink():
    colours = dict(re.findall(r"--(\w+):(#[0-9a-f]{3,6})", s.STYLE))
    red, green, blue = (int(colours["warn"][i:i + 2], 16) for i in (1, 3, 5))
    assert red > 3 * max(green, blue)
    # as text, and as a mark alone on a chosen part's ground
    for ground, least in (("#ffffff", 4.5), (colours["paper"], 4.5), ("#cdeedd", 3)):
        for mark in ("warn", "doubt"):
            assert (luminance(ground) + 0.05) / (luminance(colours[mark]) + 0.05) >= least
    # the mark takes the colour of its style, and nothing else is red
    assert re.search(r"\.risks svg \{[^}]*color:var\(--warn\)", s.STYLE) and s.STYLE.count("var(--warn)") == 2 and ".bad { color:var(--warn); }" in s.STYLE
    assert 'fill="currentColor"' in s.WARNING
    assert not re.search(r"\.risks[^{]*(li|p)\b[^{]*\{[^}]*color:", s.STYLE)


def test_the_warnings_are_the_builds(rig):
    text = rig[4].read_text(encoding="utf-8").split("<h2>Warnings")[1]
    text = text.split('id="doubts"')[0]
    risks = [risk for plate in rig[2] for made in plate.parts for risk in made.risks]
    assert risks and text.count("<li><svg") == len(risks) + 1
    told = [" ".join(html.unescape(re.sub("<[^>]*>", " ", item)).split()) for item in re.findall("<li><svg.*?</li>", text)]
    # every word of the builds' is there
    for plate in rig[2]:
        for made in plate.parts:
            for risk in made.risks:
                assert any(set(re.findall(r"[^\s:]+", risk.replace(". ", " ").lower())) <= set(re.findall(r"[^\s:]+", item.lower())) for item in told), risk
    assert "Plate one: arm Support off over 3.0 cm² of faces turned down Change: look at them in the preview, or set enable_support 1".lower() \
        in [item.lower() for item in told]
    assert "Plate two: held: support" in text and "holds up" in text


@pytest.mark.parametrize("text, cause, numbers, change", [
    ("its first layer is 0.10 cm² under an outline of 4.0 cm², brim no_brim: too small to hold. Lay it on a larger face, or set brim_type outer_only",
     "too small to hold", "its first layer is 0.10 cm² under an outline of 4.0 cm², brim no_brim", "lay it on a larger face, or set brim_type outer_only"),
    ("300 mm of ABS on the bed with 4 sharp corner(s), brim no_brim: ABS shrinks and can lift the ends from 100 mm on. Set brim_width 8; glue the plate",
     "ABS shrinks and can lift the ends from 100 mm on", "300 mm of ABS on the bed with 4 sharp corner(s), brim no_brim", "set brim_width 8; glue the plate"),
    ("300 mm of ABS on the bed: ABS shrinks and can lift the ends from 100 mm on. Glue the plate",
     "ABS shrinks and can lift the ends from 100 mm on", "300 mm of ABS on the bed", "glue the plate"),
    ("said in 1.5 other <words>: all of them", "said in 1.5 other <words>: all of them", "", "")])
def test_a_warning_comes_apart_without_losing_a_word(text, cause, numbers, change):
    item = s.warning("Plate a: b: ", "x: y", text, 2)
    parts = [html.unescape(re.sub("<[^>]*>", "", p)) for p in re.findall("<(?:h3|p)[ >].*?</(?:h3|p)>", item)]
    assert parts == ["Plate a: b: 2 x x: y", cause, *filter(None, [numbers, f"Change: {change}" if change else ""])]

def test_the_page_fetches_nothing(rig):
    text = rig[4].read_text(encoding="utf-8")
    # its scripts are its own, and ask for nothing
    assert not re.search(r'https?:|//\w|\bsrc=|\bhref="(?!#)|url\(|@import|<link', text)
    assert not re.search(r"\bfetch\b|XMLHttpRequest|WebSocket|EventSource|sendBeacon|\bimport\b|\bWorker\b", s.VIEW)
    assert re.findall(r"<script[^>]*>", text) == ['<script type="application/json" id="solids">', "<script>"]


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_the_views_script_is_whole(tmp_path):
    (tmp_path / "view.js").write_text(s.VIEW)
    done = subprocess.run(["node", "--check", tmp_path / "view.js"], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


# the least of a page the choosing of parts needs: two figures, the sidebar and the parts, on a browser without WebGL
STAGE = """
const calls = [], heard = {}, stub = more => ({ addEventListener(k, f) { this.heard = f; }, classList: { toggle() {}, add() {} }, setAttribute() {}, append() {}, prepend() {}, ...more });
const box = (top, bottom) => () => ({ top, bottom, height: bottom - top });
function figure(top) {
  const view = stub({ contains: part => part.view === view, getBoundingClientRect: box(top, top + 400) });
  view.closest = what => what === ".view" ? view : null;
  return stub({ view, querySelector: () => view, scrollIntoView: () => calls.push("page to " + top) });
}
function row(n, figure, top) {
  const r = stub({ n, figure, lit: false, childNodes: [], getBoundingClientRect: box(top, top + 100) });
  r.classList.toggle = (k, on) => { r.lit = on; };
  r.pick = stub({ pressed: false, setAttribute: (k, v) => { r.pick.pressed = v; }, closest: what => what === ".pick" ? r.pick : r });
  r.querySelector = what => what === ".pick" ? r.pick : what === "th, h3" ? null : { textContent: String(n) };
  r.closest = what => what === "figure" ? figure : what === ".parts" ? (figure ? null : r) : what === ".pick" || what === ".doubts" ? null : r;
  r.scrollIntoView = () => calls.push("row of " + n);
  return r;
}
const figures = [figure(0), figure(2000)], lists = [row(1, figures[0], 0), row(2, figures[1], 0)], parts = [row(1, null, 0), row(2, null, 3000)];
const risks = n => { const has = new Set(); return stub({ has, children: Array(n), after: b => { risks.more = b; }, classList: { add: k => has.add(k), contains: k => has.has(k), toggle: k => has.delete(k) || has.add(k) } }); };
const long = risks(7), few = risks(5), aside = stub({ stays: null, tall: 700, grown: 0, on: {}, addEventListener: (k, f) => { aside.on[k] = f; },
  querySelectorAll: () => [few, long], getBoundingClientRect: () => ({ top: aside.stays ? 0 : -aside.grown }) });
Object.defineProperty(aside, "offsetHeight", { get: () => aside.tall });
aside.classList.toggle = (k, on) => { aside.stays = on; };
const drawings = [1, 2].map(n => {
  const d = stub({ dataset: { n }, view: figures[n - 1].view, lit: false, closest: () => d });
  d.classList.toggle = (k, on) => { d.lit = on; };
  return d;
});
let under = null, selected = false, wide = true; const window_ = {};
globalThis.innerHeight = 800; globalThis.addEventListener = (k, f) => { window_[k] = f; }; globalThis.scrollBy = by => calls.push("page by " + by.top);
globalThis.matchMedia = what => ({ get matches() { return /width/.test(what) ? wide : true; } });
globalThis.getSelection = () => ({ isCollapsed: !selected });
globalThis.document = { body: stub(), querySelector: () => aside, getElementById: () => ({ textContent: '{"bed": [1, 1]}' }),
  querySelectorAll: what => what === "[data-n]" ? drawings : /doubts|copy/.test(what) ? [] : [...lists, ...parts],
  createElement: () => stub({ getContext: () => null }), elementFromPoint: () => under, addEventListener: (kind, f) => { heard[kind] = f; } };
const click = (target, over = null) => { calls.length = 0; under = over; heard.click({ target, clientX: 0, clientY: 0 }); };
const marked = () => [[...lists, ...parts].filter(r => r.lit && r.pick.pressed).map(r => r.n), drawings.filter(d => d.lit).map(d => d.dataset.n), calls].join("|");
const told = (name, want) => { if (marked() !== want) throw new Error(`${name}: ${marked()}, not ${want}`); };
"""


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_a_part_chosen_in_one_place_is_marked_in_all(tmp_path):
    (tmp_path / "stage.js").write_text(STAGE + s.VIEW + """
told("at first", "||");
click(lists[1].pick); told("in a list", "2,2|2|");
click(lists[1].pick); told("again", "||");
click(parts[0].pick); told("in the parts, its plate in view", "1,1|1|");
click(parts[1].pick); told("in the parts, its plate far down", "2,2|2|page to 2000");
click(figures[0].view, drawings[0]); told("in a drawing", "1,1|1|");
click(figures[0].view, drawings[1]); told("a drag from one plate to another", "1,1|1|");
click({ closest: () => null }, drawings[1]); told("a selection of text that ends on a part", "1,1|1|");
selected = true;
click(parts[1]); told("a selection of text in a row", "1,1|1|");
click(lists[1].pick); told("a button while text is selected", "2,2|2|");
wide = false;
click(parts[0].pick); click(parts[1].pick); told("in one column", "2,2|2|");
""")
    done = subprocess.run(["node", tmp_path / "stage.js"], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_a_button_copies_its_line_and_the_one_of_a_cut_line_the_whole(tmp_path):
    (tmp_path / "stage.js").write_text(STAGE + """
const last = { textContent: "cd x && run --assembled a.stl" }, line = { textContent: "ask" }, all = document.querySelectorAll, one = document.querySelector;
const button = (label, code, copy) => stub({ textContent: label, dataset: copy ? { copy } : {}, parentNode: { querySelector: () => code } });
const cut = button("Copy command", { textContent: "cd x && run" }, last.textContent), plain = button("Copy", line);
document.querySelectorAll = what => what === ".copy" ? [cut, plain] : all(what);
document.querySelector = what => what === "#unchecked code" ? last : one(what);
document.execCommand = () => allowed;
let got = null, refused = false, allowed = true, later = null;
Object.defineProperty(globalThis, "navigator", { value: { clipboard: { async writeText(text) { if (refused) throw 0; got = text; } } } });
globalThis.getSelection = () => ({ selectAllChildren: of => { got = of.textContent; } });
globalThis.setTimeout = f => { later = f; };
""" + s.VIEW + """
(async () => {
  for (const [b, label, want] of [[cut, "Copy command", last.textContent], [plain, "Copy", "ask"]])
    for ([refused, allowed] of [[false, true], [true, true], [true, false]]) {
      got = null; await b.heard();
      const said = b.textContent; later();
      if (got !== want || said !== (allowed ? "Copied" : "Selected") || b.textContent !== label) throw new Error([label, refused, allowed, got, said, b.textContent]);
    }
})();
""")
    done = subprocess.run(["node", tmp_path / "stage.js"], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_the_sidebar_stays_only_while_it_fits_and_long_lists_open_in_place(tmp_path):
    (tmp_path / "stage.js").write_text(STAGE + s.VIEW + """
const be = (name, is, want) => { if (is !== want) throw new Error(`${name}: ${is}, not ${want}`); };
be("a window that holds it", aside.stays, true);
innerHeight = 600; window_.resize(); be("a lower one", aside.stays, false); be("a resize moves no page", calls.length, 0);
innerHeight = 800; window_.resize(); be("a higher one", aside.stays, true);
be("five are not cut", few.has.has("short"), false); be("seven are", long.has.has("short"), true); be("the button", risks.more.textContent, "Show all 7");
aside.tall = 900; aside.grown = 300; risks.more.heard();
be("open", long.has.has("short"), false); be("too tall now", aside.stays, false); be("it keeps its place", calls.join(), "page by -300");
""")
    done = subprocess.run(["node", tmp_path / "stage.js"], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_a_view_is_drawn_again_when_resized_and_its_loss_leaves_the_drawing(tmp_path):
    """On a WebGL that draws nothing: what the page asks of it, and what is left when it goes."""
    data = {"bed": [100, 100], "shapes": [{"size": [9, 9, 9], "v": s.packed(np.arange(9)), "t": s.packed(np.arange(3))}],
            "plates": [[[0, 0, 0, 0, n, "#112233"]] for n in (1, 2)], "marks": [[[1, 5, 5, 5, 0]], [[2, 5, 5, 5, 3]]]}
    (tmp_path / "stage.js").write_text(STAGE + f"const DATA = {json.dumps(json.dumps(data))};" + """
const nothing = new Proxy({}, { get: (_, k) => k === "fillStyle" ? "#112233" : /^[A-Z]/.test(k) ? 1 : k === "measureText" ? undefined : () => 1, set: () => true });
const hears = more => { const on = {}; return stub({ on, addEventListener: (k, f) => { on[k] = f; }, ...more }); };
const canvases = [], frames = [];
const made = { button: () => stub(), div: () => stub({ style: {}, getBoundingClientRect: box(0, 400) }),
  canvas: () => { const c = hears({ clientWidth: 100, clientHeight: 100, getContext: () => nothing, getBoundingClientRect: () => ({ left: 0, top: 0 }) }); canvases.push(c); return c; } };
document.createElement = kind => made[kind]();
document.getElementById = () => ({ textContent: DATA });
globalThis.devicePixelRatio = 1; globalThis.ResizeObserver = class { observe() {} };
globalThis.requestAnimationFrame = f => frames.push(f); globalThis.cancelAnimationFrame = () => {};
const run = () => { let n = 0; while (frames.length) { if (++n > 20) throw new Error("it draws without end"); frames.shift()(performance.now()); } return n; };
const views = figures.map((f, i) => {
  const classes = new Set(), buttons = [stub(), stub()], svg = stub({ getAttribute: () => "Plate from above" });
  const view = Object.assign(f.view, hears({ className: "view", appendChild: x => x, querySelector: () => svg }));
  view.classList = { add: k => classes.add(k), contains: k => classes.has(k), toggle: (k, on) => on ? classes.add(k) : classes.delete(k) };
  view.closest = what => what === "figure" ? f : view;
  view.replaceWith = other => { f.view = other; };
  f.querySelector = what => what === ".ways" ? stub({ querySelectorAll: () => buttons }) : f.view.className === "view" ? f.view : null; f.querySelectorAll = () => [lists[i]];
  return { view, buttons };
});
const others = document.querySelectorAll;
document.querySelectorAll = what => what === ".view" ? views.map(v => v.view) : others(what);
""" + s.VIEW + """
const [shared, face] = canvases;
face.focus = () => {}; views[0].buttons[1].onclick(); run();
if (face.width !== 100) throw new Error("not drawn: " + face.width);
globalThis.devicePixelRatio = 1.5;
views[0].view.on.pointermove({ pointerType: "mouse", buttons: 0, pointerId: 1, clientX: 50, clientY: 50 });
frames.shift()();
if (face.width !== 150 || !frames.length) throw new Error("its size changed and it is left blank");
run();
shared.on.webglcontextlost();
if (figures.some((f, i) => f.view === views[i].view)) throw new Error("the lost views are still there");
click(parts[1].pick); told("in the parts once the views are gone", "2,2|2|");
""")
    done = subprocess.run(["node", tmp_path / "stage.js"], capture_output=True, text=True)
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
    listed = [set(re.findall(r"<li><b>(\d+)</b>", f)) for f in re.findall(r"<figure .*?</figure>", text, re.S)]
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
    assert f"<span>{int(minutes)} min</span><span>{grams} g</span><span>cost {total}</span>" in text and "a sheet" in text
    assert s.PRO not in text
    (tmp_path / "pkg/preflight.py").write_text("import sys\nprint(*sys.argv[1:])\n")
    done = subprocess.run(["sh", "-c", printed(text)], capture_output=True, text=True)
    assert done.stdout == "p.3mf --assembled plate.stl\n", done.stderr
    # an ASCII one goes in as a copy that is gone by now
    ascii_stl(tmp_path / "plate.stl", c.box(*c.PLATE))
    assert alone(script, "p.json", cwd=tmp_path).returncode == 0
    text = (tmp_path / "p-summary.html").read_text(encoding="utf-8")
    assert printed(text).endswith("preflight.py p.3mf") and text.count(s.NO_STL) == 2 and "plate.stl" not in text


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
