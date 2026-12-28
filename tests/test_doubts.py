"""The quick look at a shape: each thing worth checking on a mesh that has it, and none on one that does not."""
import re

import numpy as np
import pytest

import bambu3mf as b
import check_printers as c
from test_agensi import ARM as DRAWN, prism

# its faces outward, as the studio turns them
ARM = DRAWN[:, ::-1]
FOOT = c.box((0, 0, 0), (40, 40, 5))


def rod(radius, low, high, x=20.0, y=20.0, n=48):
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    ring = np.stack([x + radius * np.cos(a), y + radius * np.sin(a)], 1)
    out = []
    for p, q in zip(ring, np.roll(ring, -1, 0)):
        out += [((*p, low), (*q, low), (*q, high)), ((*p, low), (*q, high), (*p, high)),
                ((x, y, high), (*p, high), (*q, high)), ((x, y, low), (*q, low), (*p, low))]
    return np.array(out, float)


def look(*bodies, nozzle=0.4, held=0.0):
    return {d.kind: d for d in b.doubted([np.concatenate(bodies)], nozzle, held)}


def rib(wide):
    return c.box((10, 10, 5), (30, 10 + wide, 15))


def test_a_thin_wall_is_seen_and_one_of_two_lines_is_not():
    seen = look(FOOT, rib(0.6))
    assert set(seen) == {"thin"} and "about 0.6 mm" in seen["thin"].text and "under 0.8 mm" in seen["thin"].text
    x, y, z = seen["thin"].at
    assert 10 < x < 30 and y == pytest.approx(10.3, abs=0.01) and 5 < z < 15 and f"near z {z:.0f} mm" in seen["thin"].text
    # just under two lines, not told as two
    assert "about 0.76 mm" in look(FOOT, rib(0.76))["thin"].text
    assert not look(FOOT, rib(0.8)) and set(look(FOOT, rib(0.8), nozzle=0.6)) == {"thin"}


def test_a_wall_is_seen_at_an_angle_and_the_point_of_a_wedge_is_not():
    turn = np.radians(33)
    tris = np.concatenate([FOOT, rib(0.5)]) @ np.array([(np.cos(turn), np.sin(turn), 0), (-np.sin(turn), np.cos(turn), 0), (0, 0, 1)])
    assert "about 0.5 mm" in look(tris)["thin"].text
    # a ridge along the top of a roof
    ends = [np.array([(0, 0, 0), (20, 0, 0), (10, 0, 10)], float) + [0, y, 0] for y in (0, 40)]
    (p, q, r), (s, t, u) = ends
    roof = np.array([(p, q, r), (s, u, t), (p, s, t), (p, t, q), (q, t, u), (q, u, r), (r, u, s), (r, s, p)])
    assert not look(roof)


def cone_ring(outer, low, high, tall, n=24):
    """A disc with a hole through it that is `low` wide at the bottom and `high` at the top, turned in `n` steps."""
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    rings = [np.stack([r * np.cos(a), r * np.sin(a), np.full(n, z)], 1) for r, z in ((outer, 0), (outer, tall), (high, tall), (low, 0))]
    out = []
    for p, q in zip(rings, rings[1:] + rings[:1]):
        for k in range(n):
            j = (k + 1) % n
            out += [(p[k], p[j], q[j]), (p[k], q[j], q[k])]
    return np.array(out)


def wedge(degrees, land, tall=4.0):
    """A block with one side cut back by a chamfer of so many degrees from upright, to a `land` left at the top."""
    back = tall * np.tan(np.radians(degrees))
    return prism([(0, 0), (land + back, 0), (land, tall), (0, tall)], [(0, 1, 2), (0, 2, 3)], 30)[:, ::-1]


def plate(chamfer):
    """A plate 40 wide and 6 thick with a chamfer all round its top."""
    low, mid, high = ([(m, m, z), (40 - m, m, z), (40 - m, 40 - m, z), (m, 40 - m, z)] for m, z in ((0, 0), (0, 6 - chamfer), (chamfer, 6)))
    out = [(low[0], low[2], low[1]), (low[0], low[3], low[2]), (high[0], high[1], high[2]), (high[0], high[2], high[3])]
    for p, q in ((low, mid), (mid, high)):
        for k in range(4):
            j = (k + 1) % 4
            out += [(p[k], p[j], q[j]), (p[k], q[j], q[k])]
    return np.array(out, float)


def test_the_edge_a_chamfer_or_a_countersink_runs_out_to_is_not_thin():
    assert not look(plate(2)) and not look(cone_ring(20, 2, 6, 4))
    # running out at the side of the part, each drawn a little steeper than its slope by how it is cut
    for high in (9.7, 9.9):
        assert "thin" not in look(cone_ring(10, high - 4, high, 4))
    for degrees in (30, 41, 44, 45, 60):
        assert "thin" not in look(wedge(degrees, 0.2)), degrees


def test_a_thin_wall_with_draft_or_leaning_is_seen():
    def wall(low, high, off=0.0, tall=10.0):
        """`low` wide at its foot and `high` at its top, which stands `off` to the side."""
        side = [(0, 0), (low, 0), ((low + high) / 2 + off, tall), ((low - high) / 2 + off, tall)]
        return prism(side, [(0, 1, 2), (0, 2, 3)], 20)[:, ::-1] + [10, 10, 5]
    # 5 degrees on each side, and on one
    both, one = (2 * np.tan(np.radians(5)) * 10 / k for k in (1, 2))
    assert "thin" in look(FOOT, wall(0.4 + both, 0.4)) and "thin" in look(FOOT, wall(0.4 + one, 0.4, -one / 2))
    assert "about 0.6 mm" in look(FOOT, wall(0.6, 0.6))["thin"].text
    # both faces lean the same way
    assert "about 0.6 mm" in look(FOOT, wall(0.6, 0.6, off=7))["thin"].text


def test_a_narrow_gap_is_seen_and_a_line_wide_one_is_not():
    def slot(wide):
        return look(FOOT, c.box((10, 10, 5), (30, 15, 15)), c.box((10, 15 + wide, 5), (30, 20 + wide, 15)))
    assert set(slot(0.2)) == {"gap"} and "about 0.2 mm" in slot(0.2)["gap"].text
    assert "about 0.37 mm" in slot(0.37)["gap"].text and not slot(0.4)


def test_a_gap_with_draft_is_seen_and_the_bottom_of_a_groove_is_not():
    def groove(degrees, tall=4.0):
        """Two blocks 0.1 mm apart at the bottom, each side leaning away by so many degrees."""
        off = tall * np.tan(np.radians(degrees))
        left = prism([(0, 0), (20, 0), (20 - off, tall), (0, tall)], [(0, 1, 2), (0, 2, 3)], 20)[:, ::-1]
        right = prism([(20.1, 0), (40, 0), (40, tall), (20.1 + off, tall)], [(0, 1, 2), (0, 2, 3)], 20)[:, ::-1]
        return look(left, right)
    assert "gap" in groove(0) and "gap" in groove(2) and "gap" in groove(5)
    assert "gap" not in groove(15) and "gap" not in groove(40)


def test_how_long_a_thin_place_is_does_not_hang_on_how_finely_it_is_cut():
    def seen(length, pieces):
        x = np.linspace(0, length, pieces + 1)
        low, high = (np.stack([x, np.full(len(x), y)], 1) for y in (0.0, 0.6))
        start = np.concatenate([low[:-1], high[1:], [(length, 0)], [(0, 0.6)]])
        end = np.concatenate([low[1:], high[:-1], [(length, 0.6)], [(0, 0)]])
        # its ends lean, and count for nothing
        return bool(b.narrow(start, end, np.r_[np.zeros(2 * pieces), 1, 1], 0.8, 0.4))
    assert [seen(0.5, 1), seen(0.5, 50), seen(2.0, 1), seen(2.0, 50)] == [False, False, True, True]


def test_bodies_that_overlap_or_fill_each_other_are_neither_thin_nor_apart():
    assert not look(c.box((0, 0, 0), (40, 40, 10)), c.box((10, 10, 0), (39.5, 30, 10)))
    # a stripe of another colour in a slot of its own
    held = [np.concatenate([c.box((0, 0, 0), (20, 20, 5)), c.box((20.3, 0, 0), (40, 20, 5))]), c.box((20, 0, 0), (20.3, 20, 5))]
    assert b.doubted(held[:1], 0.4) and not b.doubted(held, 0.4)


def test_a_neck_is_seen_under_a_head_and_at_the_foot_of_a_long_pin():
    head = look(FOOT, rod(3, 5, 30), c.box((5, 5, 30), (35, 35, 60)))["neck"]
    assert head.at[2] < 8 and head.across == pytest.approx(3 * 2 ** 0.5, abs=0.1)
    assert re.search(r"0\.28 cm² at z \d mm with 5\d mm standing above it", head.text)
    assert set(look(FOOT, rod(1.5, 5, 35))) == {"neck"}
    # a short stub, a post of one width, and a thick stem
    assert not look(FOOT, rod(3, 5, 15)) and not look(c.box((0, 0, 0), (12, 12, 120)))
    assert "neck" not in look(FOOT, rod(8, 5, 30), c.box((0, 0, 30), (40, 40, 60)))


def test_much_support_is_seen_only_where_another_side_has_less():
    assert f"{b.overhang([ARM]):.1f} cm² of faces turned down" in look(ARM, held=0.3)["side"].text
    assert "side" not in look(ARM) and "side" not in look(FOOT, held=0.3)
    # a ball has as much on every side
    a, w = np.linspace(0, np.pi, 25), np.linspace(0, 2 * np.pi, 25)
    at = 20 * np.array([[(np.sin(u) * np.cos(v), np.sin(u) * np.sin(v), np.cos(u)) for v in w] for u in a])
    p, q, r, s = at[:-1, :-1], at[1:, :-1], at[1:, 1:], at[:-1, 1:]
    ball = np.concatenate([np.stack([p, q, r], 2).reshape(-1, 3, 3), np.stack([p, r, s], 2).reshape(-1, 3, 3)])
    assert "side" not in look(ball, held=0.5)


def test_support_on_a_part_is_told_where_it_stands():
    """In the project, from a touch told in the coordinates of the part as it was drawn."""
    turn, first = b.rot_to(np.array([0.0, 1, 0]), b.DOWN), np.array([1.0, 2, 3])
    part = b.Solid("arm", 1, ARM + [100, 50, 0], np.array([100.0, 50, 0]), np.eye(3), np.zeros(3), "arm.stl")
    spot = np.array([5.0, 6, 7])
    drawn = tuple((spot + first) @ turn)
    doubt = b.stood_on(b.Touch("arm", 1.5, (0, 0, 1), drawn, drawn), [part], {"arm.stl": (first, turn)})
    assert doubt.at == pytest.approx(spot - ARM.min((0, 1)), abs=0.01) and doubt.kind == "support" and "1.5 cm²" in doubt.text


def test_support_is_told_of_the_part_it_stands_on_where_two_go_by_one_name():
    parts = [b.Solid("arm", 1, ARM + [x, 0, 0], np.array([x, 0.0, 0]), np.eye(3), np.zeros(3), "") for x in (0, 200)]
    [touch] = b.faces(parts[1], np.array([(210 + k / 2, 5.5, 7.0) for k in range(60)]), np.array([(0.0, 0, 1)] * 60), None, 1)
    doubt = b.stood_on(touch, parts, {})
    assert touch.lo[0] < 20 and doubt.part == 1 and doubt.at[0] > 200


def test_parts_of_one_name_tell_their_own_and_copies_theirs_once():
    def made(*doubts):
        return b.Made("arm", {}, {}, 0.0, 0.0, [], [], [], list(doubts))
    thin, other = b.Doubt("thin", "0.6 mm wide"), b.Doubt("thin", "0.3 mm wide")
    parts = [made(thin), made(other), made(thin)]
    assert b.doubt_lines(parts) == ["2 x arm: 0.6 mm wide", "arm: 0.3 mm wide"]
    # the area support covers is the slice's, and not quite the same on each copy
    parts = [made(b.Doubt("support", f"support stands on the part, {area} cm² near z 5 mm")) for area in (1.5, 1.6)]
    parts.append(made(b.Doubt("support", "support stands on the part, 1.5 cm² near z 9 mm")))
    assert [n for *_, n in b.worth_checking(parts)] == [2, 1]
    # on the page a row's copies together, and each row its own
    assert [n for *_, n in b.worth_checking(parts, lambda m, doubt: 1)] == [3]
    rows = {id(m): n for n, m in enumerate(parts)}
    assert [n for *_, n in b.worth_checking(parts, lambda m, doubt: rows[id(m)])] == [1, 1, 1]


def test_a_doubt_is_worded_as_one_and_told_once_for_copies(capsys, tmp_path, studio):
    b.write_tris(np.concatenate([FOOT, rib(0.6), rod(1.5, 5, 45, 20, 30)]), tmp_path / "fin.stl")
    b.write_tris(ARM, tmp_path / "arm.stl")
    project = b.Project([b.Plate("1", [b.Part(tmp_path / "fin.stl")] * 2 + [b.Part(tmp_path / "arm.stl", params={"enable_support": "1"})])],
                        [b.Filament("Bambu PLA Basic")])
    out = tmp_path / "p.3mf"
    slices = b.build(project, studio, out)
    b.report(out, project, slices)
    lines = re.findall(r"^  \? (.*)$", capsys.readouterr().out, re.M)
    told = b.worth_checking(slices[0].parts)
    assert [(made.name, doubt.kind, n) for made, doubt, n in told] == [("fin", "thin", 2), ("fin", "neck", 2), ("arm", "side", 1)]
    assert lines == [f"{'2 x ' if n > 1 else ''}{made.name}: {doubt.text}" for made, doubt, n in told] + \
        [b.QUICK]
    for _, doubt, _ in told:
        assert re.search(r"\bmay\b", doubt.text) and not re.search(r"\b(will|fails?|too|must|error|wrong|broken)\b", doubt.text)
