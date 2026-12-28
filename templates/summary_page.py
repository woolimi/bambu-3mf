"""One HTML page beside a project: what prints, on which plate, how each part is set and why, and what to look at.

    from summary_page import write_summary

    slices = build(project, studio, out)
    write_summary(out, project, slices, prices={"spool_price": 20})      # parts.3mf -> parts-summary.html

The page holds everything it shows and fetches nothing. Its numbers are those of the slices `build` returns, its
drawings the parts where the written project has them, seen from above. `prices` are the arguments of `bambu3mf.cost`;
without them the page has no cost. It ends with what a build does not check. Where `preflight.py` lies beside this
file, it tells how to run it on the project.
"""
from __future__ import annotations

import html
import json
import re
import shlex
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

import bambu3mf as b

# the check of what a build leaves out, when it lies beside this file
PREFLIGHT = "preflight.py"
PRO = "Bambu Studio 3MF Pro: Make It and Check It Will Fit"
UNCHECKED = ("Whether the parts fit together", "Thin walls, small gaps and small text",
             "Pieces that may snap between layers", "Other ways to lay each part")
# what each edition does: the feature, and whether the free one has it (Pro has them all)
FEATURES = (("Bambu Studio project from STL files", True), ("Settings chosen from what each part does", True),
            ("Print time, filament weight and cost", True),
            ("Warnings of parts that may lift, warp or fall over", True),
            ("Support of each part: weight and the faces it touches", True), ("Review of an existing 3MF", True),
            ("Summary page", True), ("Check that the parts fit together", False),
            ("Check of thin walls, small gaps and small text", False),
            ("Check for pieces that may snap between layers", False), ("Other ways to lay each part, compared", False),
            ("Report with a 3D view", False))
BRIMS = {"no_brim": "None", "auto_brim": "Automatic", "brim_ears": "Ears", "outer_only": "Outer",
         "inner_only": "Inner", "outer_and_inner": "Outer and inner"}
# support off over more than this of faces turned down, cm2, is a warning, as in a review
OPEN_FACES = 1.0
STYLE = """
:root { --paper:#faf9f7; --surface:#fff; --quiet:#efeeeb; --ink:#23252e; --soft:#5a5e6b; --line:#dedcd8; --warn:#b3261e; color-scheme:light; }
* { box-sizing:border-box; }
body { margin:0; background:var(--surface); color:var(--ink); font:16px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif; overflow-wrap:anywhere; }
header, section { padding:36px max(24px,calc(50vw - 540px)); }
header { background:var(--paper); border-bottom:1px solid var(--line); }
section + section { border-top:1px solid var(--line); }
h1 { margin:0; font-size:32px; line-height:1.2; font-weight:650; letter-spacing:-.01em; text-wrap:balance; }
h2 { margin:0 0 20px; font-size:20px; line-height:1.3; font-weight:650; }
h3 { margin:0; font-size:16px; font-weight:650; }
p { margin:0; } ul { margin:0; padding:0; list-style:none; }
.soft, small { color:var(--soft); } small { font-size:14px; }
.totals { display:flex; flex-wrap:wrap; gap:20px 56px; margin:28px 0 0; }
.totals dt { color:var(--soft); font-size:14px; } .totals dd { margin:0; font-size:26px; line-height:1.3; font-weight:600; font-variant-numeric:tabular-nums; }
.totals small { display:block; font-weight:400; }
.plates { display:grid; grid-template-columns:repeat(auto-fill,minmax(min(100%,300px),1fr)); gap:36px 32px; }
figure { margin:0; } figure svg { display:block; width:100%; height:auto; margin-bottom:14px; }
.plates.one figure { display:grid; grid-template-columns:minmax(0,420px) minmax(0,1fr); gap:0 40px; align-items:start; } .plates.one { display:block; } .plates.one svg { margin:0; }
.bed { fill:var(--paper); stroke:#b9b6b0; } .grid { stroke:#e6e4e0; } .front { fill:var(--soft); }
.part { fill-rule:evenodd; stroke:var(--ink); stroke-linejoin:round; }
.no { fill:var(--ink); stroke:#fff; paint-order:stroke; stroke-linejoin:round; font-weight:650; text-anchor:middle; dominant-baseline:central; pointer-events:none; }
.numbers { margin:2px 0 10px; font-variant-numeric:tabular-nums; }
.on li { display:flex; gap:10px; font-size:14px; } .on b { min-width:1.4em; font-variant-numeric:tabular-nums; }
table { width:100%; border-collapse:collapse; font-size:15px; } th { text-align:left; font-weight:600; }
thead th { color:var(--soft); font-size:14px; padding:0 16px 8px 0; white-space:nowrap; }
tbody th, td { padding:14px 16px 14px 0; border-top:1px solid var(--line); vertical-align:top; } th:last-child, td:last-child { padding-right:0; }
.parts tbody th { width:36%; } .parts tbody th small { display:block; font-weight:400; } .parts .n { color:var(--soft); font-variant-numeric:tabular-nums; }
.swatch { display:inline-block; width:12px; height:12px; margin-right:7px; border:1px solid #85837d; border-radius:3px; vertical-align:-1px; }
.risks li { display:grid; grid-template-columns:22px 1fr; gap:12px; max-width:80ch; } .risks li + li { margin-top:14px; }
.risks svg { width:22px; height:22px; margin-top:1px; color:var(--warn); }
.support { margin-top:28px; max-width:80ch; } .support h3 { margin-bottom:6px; } .support li { border-top:1px solid var(--line); padding:10px 0; font-size:15px; }
summary { cursor:pointer; min-height:28px; } details p { font-size:14px; color:var(--soft); padding-left:18px; }
:focus-visible { outline:2px solid var(--ink); outline-offset:3px; }
.unchecked { background:var(--quiet); color:var(--soft); font-size:15px; } .unchecked h2 { font-size:16px; margin-bottom:10px; }
.unchecked ul { padding-left:18px; list-style:disc; margin-bottom:12px; } .unchecked details { margin-top:14px; } .unchecked table { max-width:640px; margin-top:8px; font-size:14px; }
.unchecked tbody th, .unchecked td { font-weight:400; padding-top:7px; padding-bottom:7px; border-color:#d6d4cf; } .unchecked :is(td,thead th:not(:first-child)) { width:64px; }
code { display:block; margin-top:8px; padding:10px 12px; background:var(--surface); color:var(--ink); border:1px solid var(--line); border-radius:6px; font:14px/1.5 ui-monospace,"SF Mono",Menlo,Consolas,monospace; }
@media (max-width:760px) { header, section { padding:26px 20px; } h1 { font-size:26px; } .totals { gap:16px 36px; } .totals dd { font-size:22px; }
  .plates.one figure { display:block; } .plates.one svg { margin-bottom:14px; }
  .parts thead { display:none; } .parts, .parts tbody { display:block; } .parts tr { display:block; border-top:1px solid var(--line); padding:14px 0; } .parts tbody th, .parts td { display:block; width:auto; border:0; padding:0; }
  .parts tbody th { margin-bottom:8px; } .parts td { display:grid; grid-template-columns:84px 1fr; font-size:15px; } .parts td::before { content:attr(data-label); color:var(--soft); } }
"""
WARNING = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
           'stroke-linejoin="round" role="img" aria-label="Warning"><path d="M12 3 1.8 21h20.4L12 3Z"/>'
           '<path d="M12 10v5M12 17.8v.2"/></svg>')


@dataclass
class Row:
    """A part of the page's list: every copy of it that is set alike."""
    part: b.Part
    number: int
    count: int = 0
    #: grams of support of the object of each copy, and whether that object has other parts too
    support: list[float] = field(default_factory=list)
    shared: bool = False


def alike(part: b.Part) -> tuple:
    return (part.label, part.stl, part.filament, part.down, part.role, tuple(sorted(part.params.items())))


def simplified(loop: np.ndarray, off: float) -> np.ndarray:
    """A loop's points without those less than `off` from the line between their neighbours that stay."""
    far = int(np.hypot(*(loop - loop[0]).T).argmax())
    closed = np.concatenate([loop, loop[:1]])
    keep, todo = {0, far}, [(0, far), (far, len(loop))]
    while todo:
        i, j = todo.pop()
        if j - i < 2:
            continue
        way = closed[j] - closed[i]
        rest = closed[i + 1:j] - closed[i]
        away = np.abs(way[0] * rest[:, 1] - way[1] * rest[:, 0]) / max(float(np.hypot(*way)), 1e-9)
        k = i + 1 + int(away.argmax())
        if away.max() > off:
            keep.add(k)
            todo += [(i, k), (k, j)]
    return loop[sorted(keep)]


def footprint(tris: np.ndarray) -> tuple[list[np.ndarray], np.ndarray]:
    """A mesh seen from above: the loops round what it covers, to about half a millimetre, and a point well inside."""
    lo, hi = tris.min((0, 1))[:2], tris.max((0, 1))[:2]
    shape = np.ceil((hi - lo) / b.CELL).astype(int) + 1
    cells = np.unique(b.rastered(tris, lo, shape)[0])
    # with an empty cell all round
    mask = np.zeros(shape + 2, bool)
    mask[cells // shape[1] + 1, cells % shape[1] + 1] = True
    edges = []
    # each side of a covered cell without a covered one beyond it, the covered cell on its left
    for (di, dj), start, end in (((0, -1), (0, 0), (1, 0)), ((1, 0), (1, 0), (1, 1)), ((0, 1), (1, 1), (0, 1)),
                                 ((-1, 0), (0, 1), (0, 0))):
        at = np.argwhere(mask & ~np.roll(mask, (-di, -dj), (0, 1)))
        edges += zip(map(tuple, (at + start).tolist()), map(tuple, (at + end).tolist()))
    # through the middles of the sides, which takes the steps out of a slope
    loops = [lo + (simplified((loop + np.roll(loop, -1, 0)) / 2, 0.3) - 1) * b.CELL for loop in b.chained(edges)]
    loops = [loop for loop in loops if len(loop) > 2]
    if not loops:      # thinner than a cell
        return [np.array([lo, (hi[0], lo[1]), hi, (lo[0], hi[1])])], (lo + hi) / 2
    # the cells farthest from the edge, and of them the one nearest the middle
    inner = mask
    while inner.any():
        mask = inner
        inner = mask & np.logical_and.reduce([np.roll(mask, way, axis) for axis in (0, 1) for way in (-1, 1)])
    deep = np.argwhere(mask)
    middle = deep[np.hypot(*(deep - cells_middle(cells, shape)).T).argmin()]
    return loops, lo + (middle - 0.5) * b.CELL


def cells_middle(cells: np.ndarray, shape: np.ndarray) -> np.ndarray:
    return np.array([(cells // shape[1]).mean(), (cells % shape[1]).mean()]) + 1


def duration(minutes: float) -> str:
    whole = round(minutes)
    return f"{whole // 60} h {whole % 60:02d} min" if whole >= 60 else f"{whole} min"


def drawing(name: str, solids: list[tuple[b.Solid, int]], colours: list[str], area: np.ndarray) -> str:
    """A plate from above with its front at the bottom, as SVG in millimetres: `solids` with their numbers, `area` the
    corners of what the printer prints on."""
    corner, size = area.min(0), np.ptp(area, axis=0)
    width, depth = (float(v) for v in size)
    text = max(width, depth) / 25
    line = max(width, depth) / 500
    out = [f'<svg viewBox="{-line:g} {-line:g} {width + 2 * line:g} {depth + 1.6 * text:g}" role="img" '
           f'aria-label="Plate {html.escape(name)} from above">',
           f'<rect class="bed" width="{width:g}" height="{depth:g}" rx="{text / 2:g}" stroke-width="{line:g}"/>']
    ticks = [f"M{x} 0V{depth:g}" for x in range(50, int(np.ceil(width)), 50)] + \
            [f"M0 {depth - y:g}H{width:g}" for y in range(50, int(np.ceil(depth)), 50)]
    out.append(f'<path class="grid" d="{"".join(ticks)}" stroke-width="{line:g}"/>')
    numbers = []
    # what stands higher lies over the rest
    for solid, number in sorted(solids, key=lambda s: float(s[0].tris[:, :, 2].max())):
        loops, inside = footprint(solid.tris)
        d = "".join("M" + "L".join(f"{x - corner[0]:.1f} {depth - (y - corner[1]):.1f}" for x, y in loop) + "Z"
                    for loop in loops)
        colour = colours[solid.filament - 1]
        out.append(f'<path class="part" d="{d}" fill="{html.escape(colour)}" stroke-width="{line * 1.5:g}">'
                   f"<title>{html.escape(solid.name)}</title></path>")
        numbers.append(f'<text class="no" x="{inside[0] - corner[0]:.1f}" y="{depth - (inside[1] - corner[1]):.1f}" '
                       f'font-size="{text:g}" stroke-width="{text / 4:g}">{number}</text>')
    out += numbers
    out.append(f'<text class="front" x="{width / 2:g}" y="{depth + text * 1.2:g}" font-size="{text * 0.9:g}" '
               'text-anchor="middle">Front</text></svg>')
    return "".join(out)


def placed(out: Path) -> tuple[dict, list[list[tuple[dict[str, str], list[b.Solid]]]]]:
    """A written project's settings, and each plate's objects with their own settings, moved onto the plate's own bed:
    the studio sets the plates side by side, a fifth of a bed apart."""
    with zipfile.ZipFile(out) as z:
        cfg = json.loads(z.read("Metadata/project_settings.config"))
        there = b.solids(z)
        ms = z.read("Metadata/model_settings.config").decode()
    area = bed_area(cfg)
    stride = 1.2 * np.ptp(area, axis=0)
    plates = []
    for body in re.findall(r"<plate>(.*?)</plate>", ms, re.S):
        objects = []
        for _, own, solids in b.standing(body, there):
            points = np.concatenate([s.tris for s in solids]).reshape(-1, 3)[:, :2]
            away = np.floor(((points.min(0) + points.max(0)) / 2 - area.min(0)) / stride) * stride
            for s in solids:
                s.tris = s.tris - [*away, 0.0]
            objects.append((own, solids))
        plates.append(objects)
    return cfg, plates


def bed_area(cfg: dict) -> np.ndarray:
    return np.array([[float(v) for v in corner.split("x")] for corner in cfg["printable_area"]])


def supported(row: Row, on: bool, kind: str) -> str:
    if not on:
        return "Off"
    if not any(row.support):
        return "On, none needed"
    grams = f"{sum(row.support) / len(row.support):.1f} g"
    return (f"{'Tree' if kind.startswith('tree') else 'Normal'}, {grams}{' each' if row.count > 1 else ''}"
            f"{' for the whole object' if row.shared else ''}")


def part_row(row: Row, cfg: dict) -> str:
    """A part's line in the list, its settings as it prints: its own over the project's."""
    def setting(key: str) -> str:
        value = row.part.params.get(key, cfg.get(key, ""))
        return str(value[0] if isinstance(value, list) and value else value)

    brim = BRIMS.get(setting("brim_type"), setting("brim_type"))
    if setting("brim_type") in ("outer_only", "inner_only", "outer_and_inner"):
        brim += f", {float(setting('brim_width') or 0):g} mm"
    n = row.part.filament - 1
    cells = {"Material": f'<i class="swatch" style="background:{html.escape(cfg["filament_colour"][n])}"></i>'
                         + html.escape(cfg["filament_settings_id"][n].split(" @")[0]),
             "Walls": html.escape(setting("wall_loops")),
             "Infill": html.escape(f"{setting('sparse_infill_density')} {setting('sparse_infill_pattern')}"),
             "Support": supported(row, setting("enable_support") == "1", setting("support_type")),
             "Brim": html.escape(brim)}
    copies = f" × {row.count}" if row.count > 1 else ""
    return (f'<tr><th scope="row"><span class="n">{row.number}</span> {html.escape(row.part.label)}{copies}'
            f"<small>{html.escape(row.part.role) or 'No reason noted'}</small></th>"
            + "".join(f'<td data-label="{k}"><span>{v}</span></td>' for k, v in cells.items()) + "</tr>")


def compared() -> str:
    """The free edition beside Pro, as a table."""
    rows = "".join(f'<tr><th scope="row">{name}</th><td>{"Yes" if free else "No"}</td><td>Yes</td></tr>'
                   for name, free in FEATURES)
    return ('<table><thead><tr><th scope="col">Feature</th><th scope="col">Free</th><th scope="col">Pro</th></tr></thead>'
            f"<tbody>{rows}</tbody></table>")


def unchecked(out: Path) -> str:
    """What a build does not check, and what does."""
    left = "<ul>" + "".join(f"<li>{what}</li>" for what in UNCHECKED) + "</ul>"
    if Path(__file__).resolve().with_name(PREFLIGHT).is_file():
        return (f'<section class="unchecked"><h2>Not checked yet</h2>{left}<p>Check them on this project with {PREFLIGHT}, '
                "giving the STL files of the parts in their assembled places. Write each file with its folder:</p>"
                f"<code>python3 {PREFLIGHT} {html.escape(shlex.quote(out.name))} --assembled part.stl other_part.stl</code></section>")
    return (f'<section class="unchecked"><h2>Not checked here</h2>{left}<p>These are checked by the Agensi skill '
            f"“{PRO}”.</p><details><summary>Free and Pro compared</summary>{compared()}</details></section>")


def summary_html(out: Path, project: b.Project, plates: list[b.Sliced], prices: dict | None = None) -> str:
    """The page of the project written to `out`, from its slices."""
    cfg, there = placed(out)
    costs = b.cost((project, plates), **prices) if prices else []
    rows: dict[tuple, Row] = {}
    figures, risks, support = [], [], []
    for i, (plate, objects) in enumerate(zip(plates, there)):
        where = f"Plate {plate.plate}: " if len(plates) > 1 else ""
        solids, on = [], Counter()
        found, held = [], []
        for made, (own, parts) in zip(plate.parts, objects):
            for solid in parts:
                # the studio keeps the name of the file it was sent
                part = project.plates[i].parts[int(re.search(r"_(\d+)\.stl$", solid.source).group(1)) - 1]
                row = rows.setdefault(alike(part), Row(part, len(rows) + 1))
                row.count += 1
                row.support.append(sum(made.support.values()))
                row.shared = row.shared or len(parts) > 1
                solids.append((solid, row.number))
                on[row.number, part.label] += 1
            found += made.risks
            open_faces = b.overhang([s.tris for s in parts])
            if str(own.get("enable_support", cfg.get("enable_support"))) == "0" and open_faces > OPEN_FACES:
                found.append(f"{made.name}: support off over {open_faces:.1f} cm² of faces turned down: look at them "
                             "in the preview, or set enable_support 1")
            held.append("\n".join(b.support_lines(made)))
        risks += [where + line for line in b.counted(found)]
        support += [where + text for text in b.counted(filter(None, held))]
        numbers = [duration(plate.minutes), f"{plate.grams:.1f} g"] + ([f"cost {costs[i].total:.2f}"] if costs else [])
        figures.append(f"<figure>{drawing(plate.plate, solids, cfg['filament_colour'], bed_area(cfg))}<figcaption>"
                       f'<h3>Plate {html.escape(plate.plate)}</h3><p class="numbers">{" · ".join(numbers)}</p><ul class="on">'
                       + "".join(f"<li><b>{n}</b>{html.escape(name)}{f' × {c}' if c > 1 else ''}</li>"
                                 for (n, name), c in sorted(on.items())) + "</ul></figcaption></figure>")
    cost = "<dd>-<small>No prices given</small></dd>"
    if costs:
        left = sorted({m for c in costs for m in c.unpriced})
        note = f"Without {', '.join(left)}: no price given" if left else "In the currency of the prices given"
        cost = f"<dd>{sum(c.total for c in costs):.2f}<small>{html.escape(note)}</small></dd>"
    listed = "".join(f"<li>{WARNING}<p>{html.escape(line)}</p></li>" for line in risks)
    warnings = f'<ul class="risks">{listed}</ul>' if listed else \
        "<p>None found: no part likely to lift off the bed or fall over, and no large overhang with support off.</p>"
    if support:
        told = []
        for text in support:
            head, *lines = text.split("\n")
            told.append(f"<li><details><summary>{html.escape(head)}</summary>"
                        + "".join(f"<p>{html.escape(line.strip())}</p>" for line in lines) + "</details></li>" if lines
                        else f"<li>{html.escape(head)}</li>")
        warnings += f'<div class="support"><h3>Support</h3><ul>{"".join(told)}</ul></div>'
    name = html.escape(out.stem)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{name}: print summary</title>
<style>{STYLE}</style>
</head>
<body>
<header><h1>{name}</h1>
<p class="soft">{html.escape(cfg["printer_settings_id"])} · {html.escape(cfg["print_settings_id"].split(" @")[0])} · {html.escape(project.bed_type)}</p>
<dl class="totals"><div><dt>Print time</dt><dd>{duration(sum(p.minutes for p in plates))}</dd></div>
<div><dt>Filament</dt><dd>{sum(p.grams for p in plates):.1f} g</dd></div>
<div><dt>Cost</dt>{cost}</div></dl></header>
<main>
<section><h2>Plates</h2><div class="plates{' one' if len(plates) == 1 else ''}">{"".join(figures)}</div></section>
<section><h2>Parts</h2><table class="parts"><thead><tr><th scope="col">Part</th><th scope="col">Material</th><th scope="col">Walls</th>
<th scope="col">Infill</th><th scope="col">Support</th><th scope="col">Brim</th></tr></thead>
<tbody>{"".join(part_row(row, cfg) for row in rows.values())}</tbody></table></section>
<section><h2>Warnings</h2>{warnings}</section>
{unchecked(out)}
</main>
</body>
</html>
"""


def write_summary(out: Path, project: b.Project, plates: list[b.Sliced], prices: dict | None = None) -> Path:
    """The page of the project written to `out`, beside it as <name>-summary.html, over one of that name."""
    page = out.with_name(f"{out.stem}-summary.html")
    page.write_text(summary_html(out, project, plates, prices), encoding="utf-8")
    return page
