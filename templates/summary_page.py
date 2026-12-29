# Required Notice: Copyright (c) 2026 Woolim Park
# PolyForm Noncommercial License 1.0.0: https://polyformproject.org/licenses/noncommercial/1.0.0
"""One HTML page beside a project: what prints, on which plate, how each part is set and why, and what to look at.

    from summary_page import write_summary

    slices = build(project, studio, out)
    write_summary(out, project, slices, prices={"spool_price": 20})      # parts.3mf -> parts-summary.html

The page holds everything it shows and fetches nothing. Its numbers are those of the slices `build` returns, its
drawings the parts where the written project has them: from above, and in a 3D view to turn, whose meshes are made
lighter to keep the page small. `prices` are the arguments of `bambu3mf.cost`; without them the page has no cost.
On a wide screen the warnings and what a quick look finds worth checking stand beside the plates, and stay in view when
they fit the window; on a narrow one and in print they come first. The parts' settings and what a build does not check
follow the plates. The page names the skill that runs the other checks, or, where `preflight.py` lies beside this file,
tells how to run it on the project.
"""
from __future__ import annotations

import base64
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
# what to tell the agent to have them checked
ASK = 'Check this project with the Agensi skill "Bambu Studio 3MF Pro".'
UNCHECKED = ("Fit", "Thin walls, gaps and text", "Weak across the layers", "Other ways to lay each part")
#: what the check does about a thing worth checking, told without the check beside this file and with it: about a thin
#: place, a narrow gap or a narrow section; many faces turned down; support that stands on the part
SHAPES = ("Pro compares walls, gaps and necks like this with the slice, and marks those that print wrong or may break.",
          "Run the check below to compare this with the slice.")
SIDES = ("Pro slices the part on other sides and compares support, weight and time.", "Run the check below to compare other sides.")
STANDS = ("Pro checks whether support ends up in a face that must fit another part.",
          "Run the check below to see whether this face must fit another part.")
#: what to add to the command where the project has no STL files to name
NO_STL = "Add --assembled and the parts' binary STL files in their assembled places, each with its folder."
# what each edition does: the feature, and whether the free one has it (Pro has them all)
FEATURES = (("Bambu Studio project from STL files", True), ("Settings chosen from what each part does", True),
            ("Print time, filament weight and cost", True),
            ("Warnings of parts that may lift, warp or fall over", True),
            ("Quick look for places worth checking", True),
            ("Support of each part: weight and the faces it touches", True), ("Review of an existing 3MF", True),
            ("Summary page with a 3D view of each plate", True), ("Check that the parts fit together", False),
            ("Check of thin walls, small gaps and small text", False),
            ("Check for pieces that may snap between layers", False), ("Other ways to lay each part, compared", False),
            ("Findings marked in a 3D view", False))
BRIMS = {"no_brim": "None", "auto_brim": "Automatic", "brim_ears": "Ears", "outer_only": "Outer",
         "inner_only": "Inner", "outer_and_inner": "Outer and inner"}
# support off over more than this of faces turned down, cm2, is a warning, as in a review
OPEN_FACES = 1.0
# triangles of the 3D views: what the page holds for a plate and for all of them, and what a plate draws with its copies
PLATE_FACES, PAGE_FACES, DRAWN_FACES = 20_000, 60_000, 120_000
STYLE = """
:root { --paper:#f4fbf7; --surface:#fff; --ink:#0f2019; --soft:#4b6157; --line:#cfe5da; --accent:#0d7a52; --warn:#b3261e; --doubt:#966000; --edge:max(24px,calc(50vw - 840px)); color-scheme:light; }
* { box-sizing:border-box; }
body { margin:0; background:var(--surface); color:var(--ink); font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif; overflow-wrap:anywhere; }
h1 { margin:0; font-size:24px; line-height:1.25; font-weight:650; letter-spacing:-.01em; text-wrap:balance; }
h2 { margin:0 0 14px; font-size:18px; line-height:1.3; font-weight:650; }
h3 { margin:0; font-size:16px; line-height:1.35; font-weight:650; }
p, dl, dd { margin:0; } ul { margin:0; padding:0; list-style:none; } a { color:inherit; }
.soft, small { color:var(--soft); } small { font-size:13px; }
.bad { color:var(--warn); } .maybe { color:var(--doubt); } .good { color:var(--accent); }
.dot { display:inline-block; width:8px; height:8px; margin-left:6px; border-radius:50%; background:var(--doubt); vertical-align:1px; }
.pro { display:inline-block; padding:1px 6px; border-radius:8px; background:var(--ink); color:#fff; font-size:10px; line-height:14px; font-weight:700; letter-spacing:.06em; vertical-align:1px; }
.swatch { display:inline-block; flex:none; width:12px; height:12px; margin-right:6px; border:1px solid var(--soft); border-radius:3px; vertical-align:-1px; } .swatch, .bar, .icon, .dot, .pro, .panel > header { print-color-adjust:exact; -webkit-print-color-adjust:exact; }
:focus-visible { outline:2px solid var(--accent); outline-offset:3px; }
/* the head, the figures, and where time and filament go */
header { padding:20px var(--edge); background:var(--paper); border-bottom:1px solid var(--line); }
.name { display:flex; align-items:center; gap:14px; } .icon { flex:none; width:46px; height:46px; border-radius:22%; background:linear-gradient(#38c486,#10855a); }
.glance { padding:0 var(--edge); border-bottom:1px solid var(--line); }
.totals { display:grid; grid-template-columns:1.45fr 1.15fr repeat(6,1fr); border-bottom:1px solid var(--line); }
.totals > div { padding:18px 20px 16px; border-left:1px solid var(--line); } .totals > div:first-child { padding-left:0; border-left:0; }
.totals dt { color:var(--soft); font-size:13px; } .totals dd { font-size:32px; line-height:1.25; font-weight:600; letter-spacing:-.02em; font-variant-numeric:tabular-nums; }
.totals .pro { margin-left:6px; } .totals small { display:block; font-size:12px; line-height:1.4; font-weight:400; letter-spacing:0; } .totals a { display:block; text-decoration:none; } .totals a:hover { text-decoration:underline; text-decoration-thickness:2px; text-underline-offset:5px; }
.shares { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:20px 32px; padding:18px 0 20px; } .shares h2 { margin-bottom:8px; font-size:13px; font-weight:400; color:var(--soft); }
.bar { display:flex; gap:2px; height:24px; border-radius:5px; overflow:hidden; } .bar > * { flex-basis:0; min-width:3px; } .bar a:hover { filter:brightness(1.12); }
.bar span { border:1px solid var(--soft); } .bar span:first-child { border-radius:5px 0 0 5px; } .bar span:last-child { border-radius:0 5px 5px 0; } .bar span:only-child { border-radius:5px; }
.s0 { background:#0d7a52; } .s1 { background:#7cc3a5; } .s2 { background:#3f9d79; } .s3 { background:#b3dfcb; } a .swatch { border-color:transparent; }
.keys { display:flex; flex-wrap:wrap; gap:2px 12px; margin-top:8px; font-size:13px; } .keys :is(a,div) { display:flex; align-items:center; min-height:26px; text-decoration:none; } .keys b { margin-left:8px; font-weight:600; font-variant-numeric:tabular-nums; } .keys a:hover span { text-decoration:underline; }
/* the plates */
section { padding:28px 0; } main { padding:0 var(--edge); } .board { min-width:0; } .board section { border-top:1px solid var(--line); container-type:inline-size; } #parts, #unchecked { scroll-margin-top:0; }
.plates { display:grid; grid-template-columns:repeat(auto-fill,minmax(min(100%,300px),1fr)); gap:36px 24px; }
figure { margin:0; min-width:0; container-type:inline-size; scroll-margin-top:20px; } .view { position:relative; } .view svg { display:block; width:100%; height:auto; }
figcaption { display:grid; grid-template-columns:minmax(0,1fr) auto auto; gap:8px 12px; align-items:center; min-height:30px; margin-bottom:10px; }
.numbers { display:flex; gap:10px; font-size:13px; white-space:nowrap; text-align:right; font-variant-numeric:tabular-nums; }
.ways { display:flex; border:1px solid var(--accent); border-radius:7px; overflow:hidden; } .ways[hidden], .tip[hidden] { display:none; }
.ways button { min-height:28px; padding:0 9px; border:0; background:var(--surface); color:var(--accent); font:inherit; font-size:13px; font-weight:600; white-space:nowrap; cursor:pointer; }
.ways button[aria-pressed=true] { background:var(--accent); color:#fff; } .ways button:focus-visible { outline-offset:-4px; outline-color:currentColor; }
@container (max-width:424px) { figcaption { grid-template-columns:minmax(0,1fr) auto; } .ways { grid-column:1 / -1; justify-self:start; } }
.plates.one { display:block; } .plates.one figure { display:grid; grid-template-columns:minmax(0,1.9fr) minmax(0,1fr); gap:0 28px; align-items:start; } .one figcaption { grid-column:1 / -1; }
.view canvas { position:absolute; inset:0; width:100%; height:100%; cursor:grab; touch-action:none; } .view canvas:active { cursor:grabbing; }
.view:not(.solid) canvas, .view.solid svg { visibility:hidden; } .view.ready svg { cursor:grab; }
.hint { position:absolute; left:2px; bottom:2px; z-index:1; padding:1px 6px; border-radius:4px; background:var(--surface); font-size:12px; pointer-events:none; } .view:not(.solid) .hint { display:none; }
.tip { position:absolute; left:0; top:0; z-index:2; max-width:70%; padding:4px 9px; border-radius:6px; background:var(--ink); color:#fff; font-size:14px; pointer-events:none; } .tip b { margin-right:7px; }
.bed { fill:var(--paper); stroke:#acdfc5; } .grid { stroke:#cdeedd; } .front { fill:var(--soft); }
.part { fill-rule:evenodd; stroke:var(--ink); stroke-linejoin:round; } .part.lit { stroke:var(--accent); stroke-width:2.6; paint-order:stroke; }
.no { fill:var(--ink); stroke:#fff; paint-order:stroke; stroke-linejoin:round; font-weight:650; text-anchor:middle; dominant-baseline:central; pointer-events:none; }
.on { display:flex; flex-wrap:wrap; gap:2px 4px; margin:8px -8px 0; } .one .on { display:block; margin-top:0; }
.on li { display:flex; gap:7px; padding:2px 8px; border-radius:5px; font-size:14px; } .on b { color:var(--accent); font-variant-numeric:tabular-nums; } .lit { background:#cdeedd; } .lit :is(b,.n) { color:var(--ink); }
.pick { display:block; width:100%; min-height:24px; padding:0; border:0; background:none; color:inherit; font:inherit; text-align:left; cursor:pointer; } .on .pick { display:flex; gap:7px; align-items:center; }
.live :is(.on li,.parts tbody,.doubts li,.part) { cursor:pointer; } :is(li,tbody):has(.pick[aria-pressed=true]) { outline:1px solid var(--accent); outline-offset:-1px; }
/* what to act on, and the parts */
aside section + section { border-top:1px solid var(--line); }
.short li:nth-child(n+6) { display:none; } .more { min-height:32px; margin-top:8px; padding:0; border:0; background:none; color:var(--accent); font:inherit; font-size:14px; font-weight:600; text-decoration:underline; text-underline-offset:3px; cursor:pointer; }
.risks li { display:grid; grid-template-columns:20px minmax(0,1fr); gap:0 10px; max-width:80ch; } .risks li + li { margin-top:12px; padding-top:12px; border-top:1px solid var(--line); }
.risks svg { width:20px; height:20px; margin-top:1px; color:var(--warn); } .risks :is(h3,p) { grid-column:2; } .risks h3 { grid-row:1; font-size:15px; line-height:1.5; }
.risks .cause::first-letter { text-transform:uppercase; } .risks .with { color:var(--soft); font-size:13px; } .risks .fix { margin-top:4px; font-size:14px; } .fix b { margin-right:4px; font-weight:650; }
.support { margin-top:16px; padding-top:10px; max-width:80ch; border-top:1px solid var(--line); } .support li { padding:6px 0 6px 18px; font-size:14px; } .support li p { color:var(--soft); font-size:13px; }
summary { cursor:pointer; min-height:28px; } summary::marker { color:var(--accent); }
table { width:100%; border-collapse:collapse; font-size:13px; overflow-wrap:break-word; } tbody th { overflow-wrap:anywhere; } th { text-align:left; font-weight:600; }
thead th { padding:0 8px 6px 0; color:var(--soft); font-size:12px; font-weight:400; white-space:nowrap; } th:last-child, td:last-child { padding-right:0; }
.parts tbody { border-top:1px solid var(--line); } .parts tr > * { padding-right:8px; } .parts tbody :is(th,td) { padding-top:8px; padding-bottom:0; padding-left:0; vertical-align:top; } .parts td { color:var(--soft); font-variant-numeric:tabular-nums; } .parts td:nth-child(3) { color:var(--ink); white-space:nowrap; }
/* the reason in a column of its own, or on a second line where that leaves it no room */
.parts :is(th,td).why { display:none; } @container (min-width:870px) { .parts :is(th,td).why { display:table-cell; } .parts tr.why { display:none; } .parts tbody tr:first-child > * { padding-bottom:8px; } .parts td.why { width:28%; } }
.parts td small { color:inherit; font-size:12px; font-weight:400; } .parts .pick { min-height:0; } .parts .own { color:var(--ink); font-weight:650; } .parts tr.why td { padding-top:0; padding-bottom:9px; font-size:13px; line-height:1.4; } .parts .n { margin-right:3px; color:var(--accent); font-variant-numeric:tabular-nums; } .parts .lit .n { color:var(--ink); }
.parts :is(thead,tbody) tr > :first-child { padding-left:8px; } .parts :is(th:last-child,td:last-child) { padding-right:8px; } .parts { width:calc(100% + 16px); margin:0 -8px; }
.key { margin:-8px 0 12px; } .key b { color:var(--ink); font-weight:650; }
code span { white-space:nowrap; } .doubts li.lit { border-radius:6px; background:#cdeedd; box-shadow:0 0 0 6px #cdeedd; } .doubts svg { color:var(--doubt); } .doubts .pick { font:inherit; } .look { margin-bottom:12px; color:var(--soft); font-size:13px; }
/* what was not checked, set off, and what does */
.panel { border:1px solid var(--ink); border-radius:10px; overflow:hidden; background:var(--paper); }
.panel > header { display:flex; align-items:center; gap:12px; padding:14px 16px; background:var(--ink); color:#fff; border:0; } .panel header h2 { margin:0; font-size:17px; text-wrap:balance; } .panel header svg { flex:none; width:44px; height:44px; }
.panel > div { padding:14px 16px 16px; } .panel .lead { margin-bottom:10px; } .panel .skill { margin-bottom:10px; font-size:16px; text-wrap:balance; } .panel .what { display:inline-block; min-height:24px; margin-top:10px; color:var(--accent); font-size:14px; font-weight:600; text-underline-offset:3px; }
.checks { display:grid; gap:0 28px; margin-bottom:20px; } .checks li { padding:12px 0; border-top:1px solid var(--line); } .checks h3 { font-size:15px; } .checks p, .adds { color:var(--soft); font-size:13px; }
@container (min-width:480px) { .checks { grid-template-columns:repeat(2,minmax(0,1fr)); } } @container (min-width:840px) { .checks { grid-template-columns:repeat(4,minmax(0,1fr)); } }
.pro-pair { display:grid; gap:24px 40px; align-items:start; } @container (min-width:760px) { .pro-pair { grid-template-columns:minmax(0,720px) minmax(260px,340px); } }
.pro-pair .skill { font-size:20px; line-height:1.25; text-wrap:balance; } .adds { margin:4px 0 14px; } .run { max-width:720px; }
.ask { display:flex; flex-wrap:wrap; align-items:stretch; gap:8px; } .ask code { flex:1 1 230px; margin:0; user-select:all; } .ask code.cut { overflow:hidden; white-space:nowrap; text-overflow:ellipsis; -webkit-user-select:none; user-select:none; } .ask .path { display:inline-block; max-width:100%; white-space:normal; }
.copy { flex:none; min-width:84px; min-height:44px; padding:0 16px; border:0; border-radius:6px; background:var(--accent); color:#fff; font:600 14px/1 inherit; font-family:inherit; cursor:pointer; } .copy:hover { background:#0a6342; }
.versus :is(tbody th,td) { padding:5px 8px 5px 0; border-top:1px solid var(--line); font-weight:400; } .versus :is(td,thead th:not(:first-child)) { width:52px; padding-right:0; text-align:center; } .versus td svg { width:16px; height:16px; vertical-align:-3px; color:var(--accent); } .versus td .none { color:var(--soft); }
code { display:block; margin-top:8px; padding:10px 12px; background:var(--surface); color:var(--ink); border:1px solid #acdfc5; border-radius:6px; font:13px/1.5 ui-monospace,"SF Mono",Menlo,Consolas,monospace; }
@media (max-width:1359px) { .totals { grid-template-columns:repeat(4,1fr); } .totals > div:nth-child(4n+1) { padding-left:0; border-left:0; } .totals > div:nth-child(n+5) { border-top:1px solid var(--line); } }
/* on a phone a part is a few lines: its name, its settings one after another, and the reason */
@media (max-width:760px) { :root { --edge:20px; } section { padding:24px 0; } .shares { grid-template-columns:minmax(0,1fr); }
  .totals { grid-template-columns:repeat(2,1fr); } .totals > div { padding:12px 16px; } .totals > div:nth-child(n) { padding-left:16px; border-left:1px solid var(--line); } .totals > div:nth-child(odd) { padding-left:0; border-left:0; } .totals > div:nth-child(n+3) { border-top:1px solid var(--line); } .totals dd { font-size:26px; }
  .plates.one figure { display:block; } .one .on { margin-top:8px; } .ways button, .pick, .parts .pick { min-height:44px; } .ways button { padding:0 16px; } .keys :is(a,div) { min-height:32px; }
  .parts thead { display:none; } .parts, .parts tbody { display:block; } .parts tbody { padding:10px 8px; } .parts tr { display:flex; flex-wrap:wrap; gap:0 14px; }
  .parts tbody tr:nth-child(n) > :nth-child(n) { padding:0; } .parts :is(tbody th,tr.why td) { flex:0 0 100%; } .parts td[data-label]::before { content:attr(data-label) " "; color:var(--soft); font-weight:400; } .parts td:nth-child(3)::before { content:none; } }
/* what to act on stands beside the rest, a line in the middle of the gap between, and stays where the window holds it all */
@media screen and (min-width:1100px) { :root { --gap:clamp(20px,1.9vw,28px); } main { display:grid; grid-template-columns:minmax(0,1fr) clamp(400px,33.4vw,520px); }
  .board { grid-area:1 / 1; padding:0 var(--gap) 48px 0; border-right:1px solid var(--line); } .board section:first-child { padding-top:24px; border-top:0; }
  aside { grid-area:1 / 2; align-self:start; padding:12px 0 8px var(--gap); } aside.stays { position:sticky; top:0; } aside section { padding:12px 0; } aside h2 { margin-bottom:8px; } aside #warnings h2, aside #doubts h2 { font-size:17px; }
  aside .risks { font-size:14px; line-height:1.4; } aside .risks h3 { font-size:14px; line-height:1.45; } aside .risks li + li { margin-top:8px; padding-top:8px; } aside .risks .fix { margin-top:2px; } aside :is(.look,.risks .with) { font-size:12.5px; } aside .look { margin-bottom:8px; }
  aside .support { margin-top:8px; padding-top:6px; font-size:14px; } aside summary { min-height:24px; } aside .panel > header { padding:9px 14px; } aside .panel header svg { width:38px; height:38px; } aside .panel header h2 { font-size:16px; } aside .panel > div { padding:10px 14px 10px; } aside .panel .skill { margin-bottom:8px; font-size:15px; } aside .panel code { padding:7px 10px; font-size:12.5px; } aside .panel .what { margin-top:6px; } }
@media (prefers-reduced-motion:no-preference) { html { scroll-behavior:smooth; } }
@media (pointer:coarse) { .keys :is(a,div) { min-height:32px; } }
@media print { .short li { display:grid !important; } .copy, .more, .ways, .tip, .hint, .view canvas { display:none !important; } .view.solid svg { visibility:visible; } figure, .parts tbody, .risks li, .checks li { break-inside:avoid; } .support::details-content { content-visibility:visible; } }
"""
# the skill's icon; its ground is the style's, and each face has the middle of its tints
ICON = ('<svg class="icon" viewBox="0 0 512 512" aria-hidden="true"><path fill="#e6f7ee" d="M116 301 256 373V419L116 347Z'
        'M116 233 256 305V351L116 279ZM116 165 256 237V283L116 211Z"/><path fill="#c4e9d6" d="M256 373 396 301V347L256 419Z'
        'M256 305 396 233V279L256 351ZM256 237 396 165V211L256 283Z"/><path fill="#f4fbf7" d="M256 93 396 165 256 237 116 165Z"/></svg>')
WAYS = ('<div class="ways" role="group" aria-label="View" hidden><button type="button" aria-pressed="true">From above</button>'
        '<button type="button" aria-pressed="false">3D</button></div>')
HINT = '<small class="hint">Drag to turn, scroll or pinch to zoom</small>'
# the 3D views: one WebGL picture, drawn for the plate in use and copied to its canvas
VIEW = """
(() => {
/* a part chosen in a list or a picture is marked in all of them; `over` is the one under the mouse in a 3D view */
const rows = [...document.querySelectorAll(".on li, .parts tbody"), ...document.querySelectorAll(".doubts li")], aside = document.querySelector("aside"), pictures = [];
const numberOf = row => +row.querySelector("b, .n").textContent, still = matchMedia("(prefers-reduced-motion: reduce)"), wide = matchMedia("(min-width: 1100px)");
let chosen = null, over = null;
for (const row of rows) {
  const button = document.createElement("button"), place = row.querySelector("th, h3") || row;
  button.type = "button"; button.className = "pick"; button.setAttribute("aria-pressed", false);
  button.append(...place.childNodes); place.prepend(button);
}
function mark() {
  for (const row of rows) { const n = numberOf(row); row.classList.toggle("lit", n === chosen || n === over); row.querySelector(".pick").setAttribute("aria-pressed", n === chosen); }
  document.querySelectorAll("[data-n]").forEach(part => part.classList.toggle("lit", +part.dataset.n === chosen));
}
function choose(n, from) {
  chosen = n === chosen ? null : n; pictures.forEach(picture => picture(from)); mark();
  /* on a wide page a part chosen in a list brings its plate into view; one chosen in a plate leaves the page where it is */
  if (chosen === null || !wide.matches || from.closest("figure")) return;
  const behavior = still.matches ? "auto" : "smooth", there = rows.filter(row => numberOf(row) === n);
  const figures = there.map(row => row.closest("figure")).filter(Boolean);
  const seen = figures.some(f => { const box = f.querySelector(".view").getBoundingClientRect(); return Math.min(box.bottom, innerHeight) - Math.max(box.top, 0) > box.height / 2; });
  if (!seen) figures[0].scrollIntoView({ block: "start", behavior });
}
document.addEventListener("click", e => {
  const row = e.target.closest(".on li, .parts tbody, .doubts li");
  if (row) { if (e.target.closest(".pick") || getSelection().isCollapsed) choose(numberOf(row), row); return; }
  /* a picture's clicks may go to its canvas, and so does a drag that ends elsewhere */
  const part = document.elementFromPoint(e.clientX, e.clientY)?.closest("[data-n]");
  if (part && e.target.closest(".view")?.contains(part)) choose(+part.dataset.n, part);
});
document.body.classList.add("live");
document.querySelectorAll(".copy").forEach(button => {
  button.hidden = false;
  button.addEventListener("click", async () => {
    /* a button beside a line cut short has the whole of it, which stands in the last section */
    const whole = button.dataset.copy, label = whole ? "Copy command" : "Copy"; let done = true;
    const text = whole ? document.querySelector("#unchecked code") : button.parentNode.querySelector("code");
    try { await navigator.clipboard.writeText(whole || text.textContent); }
    catch { /* not allowed here: the text is left selected, to copy by hand */
      getSelection().selectAllChildren(text); try { done = document.execCommand("copy"); } catch { done = false; } }
    button.textContent = done ? "Copied" : "Selected"; setTimeout(() => { button.textContent = label; }, 2000);
  });
});
/* the sidebar stays in view while the window holds all of it, and goes with the page when not. One that grew too tall under
   the reader's hand keeps its place in the window: the page goes to it */
function fit(grown) {
  const top = aside.getBoundingClientRect().top;
  aside.classList.toggle("stays", aside.offsetHeight <= innerHeight);
  const by = aside.getBoundingClientRect().top - top;
  if (grown && by < 0) scrollBy({ top: by, behavior: "instant" });
}
aside.querySelectorAll(".risks").forEach(list => {
  const many = list.children.length, more = document.createElement("button");
  if (many <= 5) return;
  const tell = () => { const short = list.classList.contains("short"); more.textContent = short ? `Show all ${many}` : "Show the first 5"; more.setAttribute("aria-expanded", !short); };
  more.type = "button"; more.className = "more"; list.classList.add("short"); list.after(more); tell();
  more.addEventListener("click", () => { list.classList.toggle("short"); tell(); fit(true); });
});
aside.addEventListener("toggle", () => fit(true), true); addEventListener("resize", () => fit(false)); fit(false);

const D = JSON.parse(document.getElementById("solids").textContent), [W, H] = D.bed;
const canvas = document.createElement("canvas"), gl = canvas.getContext("webgl2", { antialias: true, stencil: true });
if (!gl) return;
const program = gl.createProgram();
for (const [kind, text] of [[gl.VERTEX_SHADER, `in vec3 a; uniform vec3 size, at, T, X, Y, Z; uniform vec4 S; uniform vec2 off; uniform float flat_; out vec3 w;
  void main() { w = a * size + at; if (flat_ > 0.) w = vec3(w.xy + w.z * vec2(.3, .16), 0.); vec3 q = w - T; gl_Position = vec4(dot(X, q) * S.x, dot(Y, q) * S.y, -dot(Z, q) * S.z - S.w, 1.) + vec4(off, 0., 0.); }`],
  [gl.FRAGMENT_SHADER, `in vec3 w; uniform vec3 X, Y, Z, c; uniform float lit, flat_; out vec4 o;
  void main() { if (flat_ > 0. && (w.x < 0. || w.y < 0. || w.x > ${W.toFixed(2)} || w.y > ${H.toFixed(2)})) discard; vec3 n = normalize(cross(dFdx(w), dFdy(w)));
    float l = .54 + .28 * max(n.z, 0.) + .28 * max(dot(n, normalize(Z + .5 * Y - .9 * X)), 0.);
    o = vec4(lit > 0. ? min(c * l + .04, 1.) : c, 1.); }`]]) {
  const shader = gl.createShader(kind);
  gl.shaderSource(shader, "#version 300 es\\nprecision highp float;\\n" + text); gl.compileShader(shader); gl.attachShader(program, shader);
}
gl.bindAttribLocation(program, 0, "a"); gl.linkProgram(program);
if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return;
gl.useProgram(program); gl.enable(gl.DEPTH_TEST);
const U = Object.fromEntries(["size", "at", "T", "X", "Y", "Z", "S", "c", "lit", "off", "flat_"].map(k => [k, gl.getUniformLocation(program, k)]));
const numbers = text => new Uint16Array(Uint8Array.from(atob(text.replace(/-/g, "+").replace(/_/g, "/")), c => c.charCodeAt(0)).buffer);
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], along = (p, v, k) => p.map((x, i) => x + v[i] * k);
const mix = (a, b, k) => a.map((x, i) => x + (b[i] - x) * k);
const INK = [.06, .125, .1], GREEN = [.05, .48, .32], BED = [.88, .935, .905], SHADE = [.76, .835, .795], GRID = [.76, .87, .81], DOUBT = "#c47a00", WHITE = [1, 1, 1];

/* the edges where two faces meet at more than 30 degrees, and the open ones */
function creases(v, t, size) {
  const seen = new Map(), out = [];
  for (let f = 0; f < t.length; f += 3) {
    const [p, q, r] = [0, 1, 2].map(k => [0, 1, 2].map(i => v[3 * t[f + k] + i] / 65535 * size[i]));
    const a = along(q, p, -1), b = along(r, p, -1), n = [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
    const long = Math.hypot(...n) || 1;
    for (let k = 0; k < 3; k++) {
      const i = t[f + k], j = t[f + (k + 1) % 3], key = Math.min(i, j) * 65536 + Math.max(i, j), other = seen.get(key), own = n.map(x => x / long);
      if (!other) seen.set(key, own); else { seen.delete(key); if (dot(other, own) < .866) out.push(i, j); }
    }
  }
  for (const key of seen.keys()) out.push(Math.floor(key / 65536), key % 65536);
  return new Uint16Array(out);
}
function held(points, ...lists) {
  const buffer = gl.createBuffer(), float = points instanceof Float32Array;
  gl.bindVertexArray(null); gl.bindBuffer(gl.ARRAY_BUFFER, buffer); gl.bufferData(gl.ARRAY_BUFFER, points, gl.STATIC_DRAW);
  return lists.map(list => {
    const array = gl.createVertexArray();
    gl.bindVertexArray(array); gl.bindBuffer(gl.ARRAY_BUFFER, buffer); gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 3, float ? gl.FLOAT : gl.UNSIGNED_SHORT, !float, 0, 0);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, list, gl.STATIC_DRAW);
    return [array, list.length];
  });
}
const lines = [0, 0, 0, W, 0, 0, W, H, 0, 0, H, 0];
for (let x = 50; x < W; x += 50) lines.push(x, 0, 0, x, H, 0);
for (let y = 50; y < H; y += 50) lines.push(0, y, 0, W, y, 0);
const pairs = [0, 1, 1, 2, 2, 3, 3, 0]; for (let i = 4; i < lines.length / 3; i++) pairs.push(i);
const [grid] = held(new Float32Array(lines), new Uint16Array(pairs));
const [bed] = held(new Float32Array([0, 0, 0, 1, 0, 0, 1, 1, 0, 0, 1, 0, 0, 0, 1, 1, 0, 1, 1, 1, 1, 0, 1, 1]),
  new Uint16Array([4, 5, 6, 4, 6, 7, 0, 1, 5, 0, 5, 4, 1, 2, 6, 1, 6, 5, 2, 3, 7, 2, 7, 6, 3, 0, 4, 3, 4, 7]));
const shape = s => { if (!s.faces) { const v = numbers(s.v), t = numbers(s.t); [s.faces, s.edges] = held(v, t, creases(v, t, s.size)); } return s; };
const put = (kind, [array, count], size, at, c, lit) => {
  gl.uniform3fv(U.size, size); gl.uniform3fv(U.at, at); gl.uniform3fv(U.c, c); gl.uniform1f(U.lit, lit);
  gl.bindVertexArray(array); gl.drawElements(kind, count, gl.UNSIGNED_SHORT, 0);
};
const target = gl.createFramebuffer(), colours = gl.createRenderbuffer(), depths = gl.createRenderbuffer(), views = [];
let sized = "";

document.querySelectorAll(".view").forEach((view, index) => {
  const face = view.appendChild(document.createElement("canvas")), pen = face.getContext("2d");
  /* a colour by name or in short goes through the canvas, which tells it as #rrggbb */
  const mixed = c => { pen.fillStyle = c.length === 9 && c[0] === "#" ? c.slice(0, 7) : c; return [1, 3, 5].map(i => parseInt(pen.fillStyle.slice(i, i + 2), 16) / 255); };
  const solids = D.plates[index].map(([s, x, y, z, number, colour]) => ({ s, at: [x, y, z], number, colour: mixed(colour) }));
  const top = Math.max(...solids.map(o => o.at[2] + D.shapes[o.s].size[2])), middle = [W / 2, H / 2, top / 2];
  const tip = view.appendChild(document.createElement("div")), ways = view.closest("figure").querySelector(".ways"), [above, solid] = ways.querySelectorAll("button");
  const list = [...view.closest("figure").querySelectorAll(".on li")];
  tip.className = "tip"; tip.hidden = true;
  face.tabIndex = 0; face.setAttribute("role", "img");
  face.setAttribute("aria-label", view.querySelector("svg").getAttribute("aria-label").replace("from above", "in 3D. Arrow keys turn it, plus and minus zoom."));
  let yaw = 0, pitch = Math.PI / 2, zoom = 1, at = middle, lit = null, wait = 0, flight = 0, way = null, hover = 0;

  function frame(yaw_ = yaw, pitch_ = pitch, zoom_ = zoom) {
    const [s, c, u, v] = [Math.sin(yaw_), Math.cos(yaw_), Math.sin(pitch_), Math.cos(pitch_)];
    const X = [c, s, 0], Y = [-u * s, u * c, v], Z = [v * s, -v * c, u], half = [W / 2, H / 2, top / 2].map(Math.abs);
    const reach = way => dot(way.map(Math.abs), half), w = face.clientWidth, h = face.clientHeight;
    return { X, Y, Z, w, h, scale: zoom_ * .47 * Math.min(w / reach(X), h / (reach(Y) + W / 25)) };
  }
  /* the zoom and the middle that fill the picture with the parts, turned so */
  function close(yaw_, pitch_) {
    const { X, Y, Z, w, h, scale } = frame(yaw_, pitch_, 1), corners = [];
    for (const o of solids) for (let k = 0; k < 8; k++) corners.push(along(o.at.map((x, i) => x + (k >> i & 1) * D.shapes[o.s].size[i]), middle, -1));
    const [x, y] = [X, Y].map(v => { const all = corners.map(c => dot(v, c)); return [Math.min(...all), Math.max(...all)]; });
    const fill = Math.min(w / (x[1] - x[0]), h / (y[1] - y[0])) * .8 / scale;
    return [Math.max(1, Math.min(6, fill)), level(along(along(middle, X, (x[0] + x[1]) / 2), Y, (y[0] + y[1]) / 2), Z)];
  }
  function paint(ids) {
    const { X, Y, Z, w, h, scale } = frame();
    gl.viewport(0, 0, canvas.width, canvas.height); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT | gl.STENCIL_BUFFER_BIT);
    for (const [k, v] of Object.entries({ T: at, X, Y, Z })) gl.uniform3fv(U[k], v);
    const S = [2 * scale / w, 2 * scale / h, .4 / Math.hypot(W, H, top)];
    gl.uniform4f(U.S, ...S, 0); put(gl.TRIANGLES, bed, [W, H, 4], [0, 0, -4.05], ids ? [0, 0, 0] : BED, ids ? 0 : 1);
    solids.forEach((o, i) => { const s = shape(D.shapes[o.s]);
      put(gl.TRIANGLES, s.faces, s.size, o.at, ids ? [(i + 1 & 255) / 255, (i + 1 >> 8) / 255, 0] : o.colour, ids ? 0 : 1); });
    if (ids) return;
    /* the shadow on the bed */
    gl.uniform1f(U.flat_, 1); solids.forEach(o => put(gl.TRIANGLES, D.shapes[o.s].faces, D.shapes[o.s].size, o.at, SHADE, 0)); gl.uniform1f(U.flat_, 0);
    gl.uniform4f(U.S, ...S, 1e-4); put(gl.LINES, grid, [1, 1, 1], [0, 0, 0], GRID, 0);
    solids.forEach((o, i) => { const s = D.shapes[o.s], dark = dot(o.colour, [.3, .59, .11]) < .3;
      put(gl.LINES, s.edges, s.size, o.at, mix(o.colour, dark ? [1, 1, 1] : INK, dark ? .4 : .62), 0); });
    /* a line round what is marked, over all that stands before it: green, and white next to the part */
    const marked = solids.filter((o, i) => i === lit || o.number === chosen);
    if (!marked.length) return;
    const each = c => marked.forEach(o => put(gl.TRIANGLES, D.shapes[o.s].faces, D.shapes[o.s].size, o.at, c, 0));
    gl.disable(gl.DEPTH_TEST); gl.enable(gl.STENCIL_TEST); gl.stencilOp(gl.KEEP, gl.KEEP, gl.REPLACE);
    gl.stencilFunc(gl.ALWAYS, 1, 1); gl.colorMask(false, false, false, false); each(INK); gl.colorMask(true, true, true, true);
    gl.stencilFunc(gl.NOTEQUAL, 1, 1); gl.stencilOp(gl.KEEP, gl.KEEP, gl.KEEP);
    for (const [wide, c] of [[4, GREEN], [1.5, WHITE]]) for (let k = 0; k < 12; k++) {
      gl.uniform2f(U.off, 2 * wide * Math.cos(k * Math.PI / 6) / w, 2 * wide * Math.sin(k * Math.PI / 6) / h); each(c);
    }
    gl.uniform2f(U.off, 0, 0); gl.disable(gl.STENCIL_TEST); gl.enable(gl.DEPTH_TEST);
  }
  function size() {
    const r = Math.min(devicePixelRatio || 1, 2), w = Math.max(1, Math.round(face.clientWidth * r)), h = Math.max(1, Math.round(face.clientHeight * r));
    for (const c of [canvas, face]) if (c.width !== w || c.height !== h) { c.width = w; c.height = h; if (c === face) draw(); }
    return r;
  }
  function draw() {
    if (!wait) wait = requestAnimationFrame(() => {
      wait = 0; if (!view.classList.contains("solid")) return;
      const r = size(), { X, Y, w, h, scale } = frame(), front = along([W / 2, -W / 14, 0], at, -1);
      paint(false); pen.clearRect(0, 0, face.width, face.height); pen.drawImage(canvas, 0, 0);
      pen.setTransform(r, 0, 0, r, 0, 0); pen.font = "13px system-ui,sans-serif"; pen.textAlign = "center"; pen.textBaseline = "middle"; pen.fillStyle = "#4b6157";
      const x = w / 2 + dot(X, front) * scale, y = h / 2 - dot(Y, front) * scale;
      if (x > 18 && x < w - 18 && y > 8 && y < h - 8) pen.fillText("Front", x, y);
      /* what is worth checking and where: a ring round a spot, a band round a section */
      for (const [n, mx, my, mz, across] of D.marks[index]) {
        const flat = across > 0, wide = flat ? across + 2 : 11 / scale; pen.beginPath();
        for (let k = 0; k < 48; k++) {
          const a = k * Math.PI / 24, u = wide * Math.cos(a), v = wide * Math.sin(a), q = along([mx, my, mz], at, -1), p = flat ? [q[0] + u, q[1] + v, q[2]] : along(along(q, X, u), Y, v);
          pen.lineTo(w / 2 + dot(X, p) * scale, h / 2 - dot(Y, p) * scale);
        }
        pen.closePath(); for (const [line, c] of [[n === chosen ? 7 : 5, "#fff"], [n === chosen ? 4 : 2.5, DOUBT]]) { pen.lineWidth = line; pen.strokeStyle = c; pen.stroke(); }
      }
      pen.setTransform(1, 0, 0, 1, 0, 0);
    });
  }
  function under(x, y) {
    const r = size();
    gl.bindFramebuffer(gl.FRAMEBUFFER, target);
    if (sized !== (sized = canvas.width + " " + canvas.height)) for (const [buffer, format, place] of [[colours, gl.RGBA8, gl.COLOR_ATTACHMENT0], [depths, gl.DEPTH_COMPONENT24, gl.DEPTH_ATTACHMENT]]) {
      gl.bindRenderbuffer(gl.RENDERBUFFER, buffer); gl.renderbufferStorage(gl.RENDERBUFFER, format, canvas.width, canvas.height);
      gl.framebufferRenderbuffer(gl.FRAMEBUFFER, place, gl.RENDERBUFFER, buffer);
    }
    const got = new Uint8Array(4); paint(true);
    gl.readPixels(Math.floor(x * r), canvas.height - 1 - Math.floor(y * r), 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, got);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    const i = got[0] + 256 * got[1] - 1; return i < 0 ? null : i;
  }
  function point(i, x, y) {
    if (i !== lit) { lit = i; draw(); }
    const n = i === null ? null : solids[i].number; if (n !== over) { over = n; mark(); }
    tip.hidden = n === null;
    if (n !== null) { tip.innerHTML = list.find(row => numberOf(row) === n).firstChild.innerHTML;
      tip.style.transform = `translate(${Math.max(0, Math.min(x + 12, face.clientWidth - tip.offsetWidth))}px,${Math.max(0, y - tip.offsetHeight - 10)}px)`; }
  }
  /* closer to what lies under a point of the picture, and back out to the whole bed */
  function nearer(k, x, y) {
    const { X, Y, Z, w, h, scale } = frame(), next = Math.max(1, Math.min(30, zoom * k)), by = 1 / scale - zoom / next / scale;
    if (next > zoom) at = level(along(along(at, X, (x - w / 2) * by), Y, (h / 2 - y) * by), Z);
    else if (zoom > 1) at = mix(middle, at, (next - 1) / (zoom - 1));
    cancelAnimationFrame(flight); zoom = next; point(null); draw();
  }
  /* the point turned about: at half the height of the parts, over the bed */
  function level(p, Z) {
    const q = Z[2] > .2 ? along(p, Z, (middle[2] - p[2]) / Z[2]) : p;
    return [Math.max(0, Math.min(W, q[0])), Math.max(0, Math.min(H, q[1])), Math.max(0, Math.min(top, q[2]))];
  }
  function turn(dx, dy) { way = null; yaw -= dx * .008; pitch = Math.max(.06, Math.min(Math.PI / 2, pitch + dy * .008)); point(null); draw(); }
  function show(on) {
    view.classList.toggle("solid", on); above.setAttribute("aria-pressed", !on); solid.setAttribute("aria-pressed", on);
    cancelAnimationFrame(flight); point(null); if (on) draw(); else { yaw = 0; pitch = Math.PI / 2; zoom = 1; at = middle; }
  }
  /* closer to the parts, and to an angle from the side unless a drag gives its own */
  function lean(to) {
    const from = [yaw, pitch], start = performance.now(), last = still.matches ? 0 : 450; way = to;
    const step = now => { const k = last ? Math.max(0, Math.min(1, (now - start) / last)) : 1, part = k * k * (3 - 2 * k), [near, there] = close(...(way || [yaw, pitch]));
      if (way) [yaw, pitch] = mix(from, way, part);
      zoom = 1 + (near - 1) * part; at = mix(middle, there, part); draw(); if (k < 1) flight = requestAnimationFrame(step); };
    step(start);
  }
  above.onclick = () => show(false);
  solid.onclick = () => { if (!view.classList.contains("solid")) { show(true); lean([-.6, .65]); } face.focus({ preventScroll: true }); };

  const down = new Map(); let moved = 0;
  const where = e => { const box = face.getBoundingClientRect(); return [e.clientX - box.left, e.clientY - box.top]; };
  view.addEventListener("pointerdown", e => {
    if (e.button || !view.classList.contains("solid") && e.pointerType !== "mouse") return;
    e.preventDefault(); if (!down.size) moved = 0; down.set(e.pointerId, where(e)); face.setPointerCapture(e.pointerId); face.focus({ preventScroll: true });
  });
  view.addEventListener("pointermove", e => {
    /* a button let go where the page was not told */
    if (e.pointerType === "mouse" && !e.buttons) down.delete(e.pointerId);
    const now = where(e), old = down.get(e.pointerId);
    cancelAnimationFrame(hover);
    if (!old) { if (view.classList.contains("solid") && e.pointerType === "mouse") hover = requestAnimationFrame(() => point(under(...now), ...now)); return; }
    const dx = now[0] - old[0], dy = now[1] - old[1];
    if (down.size === 1 && moved + Math.hypot(dx, dy) < 5) return;
    moved += Math.hypot(dx, dy);
    if (!view.classList.contains("solid")) { show(true); lean(null); face.focus({ preventScroll: true }); }
    if (down.size === 1) turn(dx, dy);
    else {
      const other = [...down].find(([id]) => id !== e.pointerId)[1], far = p => Math.hypot(p[0] - other[0], p[1] - other[1]);
      nearer(far(now) / Math.max(far(old), 1), (now[0] + other[0]) / 2, (now[1] + other[1]) / 2);
      const { X, Y, Z, scale } = frame(); if (zoom > 1) at = level(along(along(at, X, -dx / 2 / scale), Y, dy / 2 / scale), Z);
    }
    down.set(e.pointerId, now);
  });
  const up = e => { if (!down.delete(e.pointerId) || moved || e.type !== "pointerup" || !view.classList.contains("solid")) return; const p = where(e), i = under(...p); point(i, ...p);
    if (i !== null || chosen !== null) choose(i === null ? null : solids[i].number, face);
    /* a finger leaves nothing under it */
    if (chosen === null && e.pointerType !== "mouse") point(null); };
  face.addEventListener("pointerup", up); face.addEventListener("pointercancel", up);
  view.addEventListener("pointerleave", e => { cancelAnimationFrame(hover); if (e.pointerType === "mouse" && !down.size) point(null); });
  face.addEventListener("wheel", e => { if (document.activeElement !== face) return; e.preventDefault(); nearer(Math.exp(-e.deltaY * (e.deltaMode ? .05 : .0015)), ...where(e)); }, { passive: false });
  face.addEventListener("keydown", e => {
    const way = { ArrowLeft: [-12, 0], ArrowRight: [12, 0], ArrowUp: [0, -12], ArrowDown: [0, 12] }[e.key], k = { "+": 1.25, "=": 1.25, "-": .8 }[e.key];
    if (e.ctrlKey || e.metaKey || !way && !k) return;
    e.preventDefault(); if (way) turn(...way); else nearer(k, face.clientWidth / 2, face.clientHeight / 2);
  });
  new ResizeObserver(draw).observe(face);
  view.classList.add("ready"); ways.hidden = false; views.push({ view, ways, show }); pictures.push(from => { if (from !== face) point(null);
    /* what is worth checking is marked in 3D */
    if (chosen !== null && from.closest(".doubts") && !view.classList.contains("solid") && solids.some(o => o.number === chosen)) { show(true); lean([-.6, .65]); }
    draw(); });
});
canvas.addEventListener("webglcontextlost", () => views.forEach(({ view, ways, show }) => { show(false); ways.hidden = true;
  const plain = document.createElement("div"); plain.className = "view"; plain.append(view.querySelector("svg")); view.replaceWith(plain); }));
})();
"""
WARNING = ('<svg viewBox="0 0 24 24" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" role="img" '
           'aria-label="Warning"><path fill="currentColor" stroke="currentColor" d="M12 3 1.8 21h20.4L12 3Z"/>'
           '<path stroke="#fff" d="M12 10v5M12 17.8v.2"/></svg>')


DOUBT = ('<svg viewBox="0 0 24 24" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" role="img" '
         'aria-label="Worth checking"><circle cx="12" cy="12" r="11" fill="currentColor"/>'
         '<path fill="none" stroke="#fff" d="M8.8 9.2a3.2 3.2 0 1 1 4.6 2.9c-1 .5-1.4 1.1-1.4 2.1M12 17.6v.1"/></svg>')
DOT = '<i class="dot" role="img" aria-label="Worth checking" title="Worth checking"></i>'
PILL = '<span class="pro">PRO</span>'
# the skill's icon with the word on it
PRO_ICON = ('<svg viewBox="0 0 512 512" aria-hidden="true"><rect width="512" height="512" rx="112" fill="#1fa06d"/>'
            + ICON.split(">", 1)[1].removesuffix("</svg>") +
            '<rect x="196" y="352" width="300" height="136" rx="68" fill="#0f2019" stroke="#fff" stroke-width="14"/>'
            '<text x="346" y="454" text-anchor="middle" font-family="system-ui,sans-serif" font-size="96" font-weight="800" '
            'letter-spacing="6" fill="#fff">PRO</text></svg>')
COPY = '<button type="button" class="copy" aria-live="polite" hidden>Copy</button>'
HAS = '<svg viewBox="0 0 16 16" role="img" aria-label="Yes"><path fill="none" stroke="currentColor" stroke-width="2.2" d="m3 8.5 3.4 3.4L13 4.6"/></svg>'


@dataclass
class Row:
    """A part of the page's list: every copy of it that is set alike."""
    part: b.Part
    number: int
    count: int = 0
    #: grams of support of the object of each copy, and whether that object has other parts too
    support: list[float] = field(default_factory=list)
    shared: bool = False
    #: the plates it is on
    plates: list[str] = field(default_factory=list)
    doubtful: bool = False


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
        out.append(f'<path class="part" d="{d}" fill="{html.escape(colour)}" stroke-width="{line * 1.5:g}" data-n="{number}">'
                   f"<title>{html.escape(solid.name)}</title></path>")
        numbers.append(f'<text class="no" x="{inside[0] - corner[0]:.1f}" y="{depth - (inside[1] - corner[1]):.1f}" '
                       f'font-size="{text:g}" stroke-width="{text / 4:g}">{number}</text>')
    out += numbers
    out.append(f'<text class="front" x="{width / 2:g}" y="{depth + text * 1.2:g}" font-size="{text * 0.9:g}" '
               'text-anchor="middle">Front</text></svg>')
    return "".join(out)


def turned_over(points: np.ndarray, faces: np.ndarray, a: np.ndarray, onto: np.ndarray) -> np.ndarray:
    """Whether a face round corner `a[i]` turns over, or by more than about 75 degrees, when that moves to `onto[i]`."""
    corner = np.argsort(faces.ravel(), kind="stable")
    start = np.searchsorted(faces.ravel()[corner], np.arange(len(points) + 1))
    many = start[a + 1] - start[a]
    move = np.repeat(np.arange(len(a)), many)
    face, k = np.divmod(corner[np.arange(len(move)) - np.repeat(np.cumsum(many) - many, many) + start[a][move]], 3)
    u, v = faces[face, (k + 1) % 3], faces[face, (k + 2) % 3]
    # the faces of the edge itself go
    stay = (u != onto[move]) & (v != onto[move])
    move, u, v = move[stay], points[u[stay]], points[v[stay]]
    was = np.cross(u - points[a][move], v - points[a][move])
    then = np.cross(u - points[onto][move], v - points[onto][move])
    size = np.linalg.norm(was, axis=1)
    bad = ((was * then).sum(1) <= 0.25 * size * np.linalg.norm(then, axis=1)) & (size > 0)
    return np.bincount(move[bad], minlength=len(a)) > 0


def lighter(points: np.ndarray, faces: np.ndarray, most: int) -> np.ndarray:
    """A mesh's faces drawn together to `most` or fewer, their corners a choice of the ones there were. Corner after
    corner moves onto a neighbour, those first that change the surface least (Garland and Heckbert's quadric error),
    many at a time where they share no face. The outermost corners stay, and with them the bounds."""
    count = len(points)
    i, j = np.triu_indices(4)
    corners = points[faces]
    normals = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    areas = np.linalg.norm(normals, axis=1)
    planes = normals / np.maximum(areas, 1e-12)[:, None]
    planes = np.column_stack([planes, -(planes * corners[:, 0]).sum(1)])
    each = planes[:, i] * planes[:, j] * areas[:, None]
    error = np.column_stack([np.bincount(faces.ravel(), np.repeat(e, 3), count) for e in each.T])
    at = np.column_stack([points, np.ones(count)])
    terms = at[:, i] * at[:, j] * np.where(i == j, 1, 2)
    outermost = np.concatenate([points.argmin(0), points.argmax(0)])
    rng = np.random.default_rng(0)
    # the cheapest third of the edges, then all, and last those too that turn a face over
    for share, turning in ((3, False), (1, False), (1, True)):
        while len(faces) > most:
            edges = np.unique(faces[:, [0, 1, 2, 1, 2, 0]].astype(np.int64).ravel() * count
                              + faces[:, [1, 2, 0, 0, 1, 2]].ravel())
            a, onto = edges // count, edges % count
            free = ~np.isin(a, outermost)
            a, onto = a[free], onto[free]
            # a little for the length, so that flat faces draw together in short steps, and a little chance against ties
            price = ((error[a] + error[onto]) * terms[onto]).sum(1).clip(0) + 1e-5 * ((points[a] - points[onto]) ** 2).sum(1)
            price *= rng.uniform(1, 1.3, len(price))
            order = np.argsort(price)[:len(price) // share + 1]
            a, onto = a[order], onto[order]
            if not turning:
                good = ~turned_over(points, faces, a, onto)
                a, onto = a[good], onto[good]
            # each corner's cheapest way, and the corners whose way is cheaper than those of all corners round them
            own, first = np.unique(a, return_index=True)
            rank = np.full(count, len(order))
            rank[own] = first
            ranks = rank[faces]
            behind = np.bincount(faces.ravel(), (ranks > ranks.min(1)[:, None]).ravel(), count) > 0
            first = np.sort(first[~behind[own]])[:(len(faces) - most + 1) // 2]
            if not len(first):
                break
            a, onto = a[first], onto[first]
            for k in range(error.shape[1]):
                error[:, k] += np.bincount(onto, error[a, k], count)
            to = np.arange(count)
            to[a] = onto
            faces = to[faces]
            faces = faces[(faces != np.roll(faces, 1, 1)).all(1)]
            # two faces back to back are nothing any more
            key = np.sort(faces, 1) @ np.array([count ** 2, count, 1], dtype=np.int64)
            _, back, times = np.unique(key, return_inverse=True, return_counts=True)
            faces = faces[times[back] == 1]
    return faces


@dataclass
class Shape:
    """A mesh of the 3D views, held once for all its copies: its corners in 16 bits, from its least corner on."""
    tris: np.ndarray
    size: np.ndarray
    points: np.ndarray
    faces: np.ndarray


def shaped(tris: np.ndarray) -> Shape:
    """A mesh from its least corner on, with the corners joined that are one."""
    size = np.ptp(tris, axis=(0, 1))
    steps = np.rint(tris.reshape(-1, 3) / np.maximum(size, 1e-9) * 65535).astype(np.int64)
    keys, faces = np.unique(steps @ np.array([1 << 32, 1 << 16, 1]), return_inverse=True)
    faces = faces.reshape(-1, 3)
    return Shape(tris, size, np.column_stack([keys >> 32, keys >> 16 & 65535, keys & 65535]),
                 faces[(faces != np.roll(faces, 1, 1)).all(1)])


def allowed(counts: list[int], plates: list[Counter]) -> list[int]:
    """The faces each shape may have, from those it has and the copies of it on each plate: those with few keep them, the
    others share alike what is left of what a plate, its drawing and the page may hold."""
    everywhere = Counter(dict.fromkeys(range(len(counts)), 1))
    limits = [(everywhere, PAGE_FACES)] + [limit for on in plates for limit in
                                           ((Counter(dict.fromkeys(on, 1)), PLATE_FACES), (on, DRAWN_FACES))]
    most = list(counts)
    for on, limit in limits:
        low, high = 0, max(counts, default=0)
        while low < high:
            level = (low + high + 1) // 2
            low, high = (level, high) if sum(n * min(counts[s], level) for s, n in on.items()) <= limit else (low, level - 1)
        for s in on:
            most[s] = min(most[s], low)
    return most


def packed(numbers: np.ndarray) -> str:
    """Whole numbers in 16 bits as base64, of the letters that go into an address: `/` would look like one."""
    return base64.urlsafe_b64encode(numbers.astype("<u2").tobytes()).decode()


def views(plates: list[list[tuple[b.Solid, int]]], colours: list[str], area: np.ndarray,
          marks: list[list[list[float]]] | None = None) -> str:
    """The 3D views' data as JSON: the bed, the shapes, and for each plate its solids by shape, place, number and colour,
    and its `marks`: the number of a part, a place on it on the bed, and half the width of the section there or 0."""
    shapes: list[Shape] = []
    there, uses = [], []
    for solids in plates:
        on = []
        for solid, number in solids:
            least = solid.tris.min((0, 1))
            tris = solid.tris - least
            known = (i for i, s in enumerate(shapes) if s.tris.shape == tris.shape and np.allclose(s.tris, tris, 0, 0.01))
            i = next(known, len(shapes))
            if i == len(shapes):
                shapes.append(shaped(tris))
            on.append([i, *(round(float(v), 2) for v in least - [*area.min(0), 0.0]), number, colours[solid.filament - 1]])
        there.append(on)
        uses.append(Counter(row[0] for row in on))
    held = []
    for shape, most in zip(shapes, allowed([len(s.faces) for s in shapes], uses)):
        faces = lighter(shape.points / 65535 * shape.size, shape.faces, most)
        used, faces = np.unique(faces, return_inverse=True)
        held.append({"size": [round(float(v), 3) for v in shape.size], "v": packed(shape.points[used]), "t": packed(faces)})
    data = {"bed": [float(v) for v in np.ptp(area, axis=0)], "shapes": held, "plates": there,
            "marks": marks or [[] for _ in plates]}
    # a name of the project cannot end the script
    return json.dumps(data, separators=(",", ":")).replace("<", "\\u003c")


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
    grams = f"{sum(row.support) / len(row.support):.1f}\u00a0g"
    return (f"{'Tree' if kind.startswith('tree') else 'Normal'} <small>{grams}{' each' if row.count > 1 else ''}"
            f"{' for the whole object' if row.shared else ''}</small>")


def part_row(row: Row, cfg: dict) -> str:
    """A part's lines in the list: its settings as it prints, those marked that differ from the project's, and the reason."""
    def of(value) -> str:
        return str(value[0] if isinstance(value, list) and value else value)

    def setting(key: str) -> str:
        return of(row.part.params.get(key, cfg.get(key, "")))

    brim = html.escape(BRIMS.get(setting("brim_type"), setting("brim_type")))
    if setting("brim_type") in ("outer_only", "inner_only", "outer_and_inner"):
        brim += f" <small>{float(setting('brim_width') or 0):g}\u00a0mm</small>"
    n = row.part.filament - 1
    material = cfg["filament_settings_id"][n].split(" @")[0]
    cells = {"Plate": (html.escape(", ".join(dict.fromkeys(row.plates))), ()),
             "Material": (f'<i class="swatch" style="background:{html.escape(cfg["filament_colour"][n])}"></i>'
                          + html.escape(material), ()),
             "Walls": (html.escape(setting("wall_loops")), ("wall_loops",)),
             "Infill": (html.escape(f"{setting('sparse_infill_density')} {setting('sparse_infill_pattern')}"),
                        ("sparse_infill_density", "sparse_infill_pattern")),
             "Support": (supported(row, setting("enable_support") == "1", setting("support_type")),
                         ("enable_support", "support_type")),
             "Brim": (brim, ("brim_type", "brim_width"))}
    copies = f" ×\u00a0{row.count}" if row.count > 1 else ""
    told = "".join(f'<td data-label="{k}"{own}><span>{v}</span></td>' for k, (v, keys) in cells.items()
                   for own in [' class="own"' if any(setting(key) != of(cfg.get(key, "")) for key in keys) else ""])
    # a long name parts at its underscores
    label = html.escape(row.part.label).replace("_", "_<wbr>")
    reason = html.escape(row.part.role) or "No reason noted"
    return (f'<tbody><tr><th scope="row"><span class="n">{row.number}</span> {label}{copies}{DOT if row.doubtful else ""}</th>{told}'
            f'<td class="why">{reason}</td></tr><tr class="why"><td colspan="8">{reason}</td></tr></tbody>')


def warning(where: str, name: str, text: str, times: int) -> str:
    """A warning as an item: whose it is, what may happen, the numbers, and what to change. One that does not come apart
    so is told whole."""
    title = f"{where}{f'{times} x ' if times > 1 else ''}{name}"
    apart = re.fullmatch(r"(.+?)(?:\. (?=(?:Set|Lay|Glue|Keep) )|: (?=look at ))(.+)", text)
    cause, change = apart.groups() if apart else (text, "")
    numbers, cause = cause.rpartition(": ")[::2] if apart else ("", cause)
    return (f'<li>{WARNING}<h3>{html.escape(title)}</h3><p class="cause">{html.escape(cause)}</p>'
            + (f'<p class="with">{html.escape(numbers)}</p>' if numbers else "")
            + (f'<p class="fix"><b>Change:</b> {html.escape(change[0].lower() + change[1:])}</p>' if change else "") + "</li>")


def shares(plates: list[b.Sliced], cfg: dict) -> str:
    """Where the time and the filament go: a bar of each, its segments as wide as what they stand for."""
    # shares of a hundred: a bar whose segments grow by less than 1 in all is not filled
    whole = sum(plate.minutes for plate in plates) or 1
    times, keys = [], []
    for i, plate in enumerate(plates):
        shade, to, name = f"s{i % 4}", f"#plate-{i + 1}", html.escape(f"Plate {plate.plate}")
        times.append(f'<a class="{shade}" href="{to}" style="flex-grow:{100 * plate.minutes / whole:.3f}" tabindex="-1" '
                     f'title="{name}: {duration(plate.minutes)}"></a>')
        keys.append(f'<li><a href="{to}"><i class="swatch {shade}"></i><span>{name}</span><b>{duration(plate.minutes)}</b></a></li>')
    used: Counter = Counter()
    for plate in plates:
        used.update(plate.weights)
    grams, names = [], []
    for n, weight in sorted(used.items()):
        colour, name = html.escape(cfg["filament_colour"][n - 1]), html.escape(cfg["filament_settings_id"][n - 1].split(" @")[0])
        grams.append(f'<span style="flex-grow:{100 * weight / (sum(used.values()) or 1):.3f};background:{colour}" title="{name}: {weight:.1f} g"></span>')
        names.append(f'<li><div><i class="swatch" style="background:{colour}"></i><span>{name}</span><b>{weight:.1f} g</b></div></li>')
    return (f'<div class="shares"><div><h2>Time by plate</h2><div class="bar time" aria-hidden="true">{"".join(times)}</div>'
            f'<ul class="keys">{"".join(keys)}</ul></div><div><h2>Filament by material</h2>'
            f'<div class="bar grams" aria-hidden="true">{"".join(grams)}</div><ul class="keys">{"".join(names)}</ul></div></div>')


def doubt_item(where: str, name: str, number: int, doubt: b.Doubt, times: int, checker: bool) -> str:
    """Something worth checking as an item: whose it is, what was seen, and what the check does about it."""
    title = f"{html.escape(where)}<span class=\"n\" hidden>{number}</span>{f'{times} x ' if times > 1 else ''}{html.escape(name)}"
    looks = {"support": STANDS, "side": SIDES}.get(doubt.kind, SHAPES)[checker]
    return (f'<li>{DOUBT}<h3>{title}</h3><p class="cause">{html.escape(doubt.text[0].upper() + doubt.text[1:])}</p>'
            f'<p class="with">{looks}</p></li>')


def compared() -> str:
    """The free edition beside Pro, as a table."""
    rows = "".join(f'<tr><th scope="row">{name}</th><td>{HAS if free else none}</td><td>{HAS}</td></tr>'
                   for none in ['<span class="none">No</span>'] for name, free in FEATURES)
    return ('<table class="versus"><thead><tr><th scope="col">Feature</th><th scope="col">Free</th><th scope="col">Pro</th></tr></thead>'
            f"<tbody>{rows}</tbody></table>")


def has_check() -> bool:
    return Path(__file__).resolve().with_name(PREFLIGHT).is_file()


def many(n: int, what: str) -> str:
    return f"{n} {what}{'' if n == 1 else 's'}"


def typed(path: Path, folder: Path | None = None) -> str:
    """A path as a shell takes it: from `folder` where it lies in it, and with ~ for the home folder."""
    path, home = path.resolve(), Path.home().resolve()
    if folder and path.is_relative_to(folder):
        near = path.relative_to(folder).as_posix()
        return shlex.quote(f"./{near}" if near.startswith("-") else near)      # or it is read as an option
    if path.is_relative_to(home):
        return f"~/{shlex.quote(path.relative_to(home).as_posix())}"
    return shlex.quote(path.as_posix())


def lasting(project: b.Project, work: Path | None) -> list[Path]:
    """The STL files of the project's parts, each once; none if one is not there or lies in `work`, which goes away."""
    stls = list(dict.fromkeys(part.stl.resolve() for plate in project.plates for part in plate.parts))
    kept = all(stl.is_file() and not (work and stl.is_relative_to(work.resolve())) for stl in stls)
    return stls if kept else []


def asked(out: Path, stls: list[Path], short: bool = False) -> str:
    """What has the checks run, to copy: the command where the check is there, or the line for an agent. A `short` command
    shows on one line and without its STL files; its button copies all of it."""
    if not has_check():
        return f'<div class="ask"><code>{html.escape(ASK, quote=False)}</code>{COPY}</div>'
    folder = out.resolve().parent
    words = [typed(path, folder) for path in (Path(__file__).resolve().with_name(PREFLIGHT), out, *stls)]
    line = html.escape(f"cd {typed(folder)} && python3 {' '.join(words[:2])}")
    if short:
        whole = line + (html.escape(f" --assembled {' '.join(words[2:])}") if stls else "")
        button = COPY.replace(" hidden>Copy<", f' data-copy="{whole}" hidden>Copy command<')
        line = f'<code class="cut">{line}</code>{button}'
    else:
        paths = "".join(f' <span class="path">{html.escape(word)}</span>' for word in words[2:])
        line = f"<code>{line}{f' <span>--assembled</span>{paths}' if stls else ''}</code>{COPY}"
    return f'<div class="ask">{line}</div>' + ("" if stls else f'<p class="adds">{NO_STL}</p>')


def card(out: Path, stls: list[Path], doubts: int) -> str:
    """The checks not run, in short, for beside the plates."""
    left = f"{len(UNCHECKED)} checks not run"
    lead = f"{many(doubts, 'place')} worth checking on this project, {left}" if doubts else f"{left} on this project"
    if has_check():
        head, name, link = "<h2>Next: run the check</h2>", f'<p class="lead"><b>{lead}</b></p>', "What it checks"
    else:
        head, name, link = f"{PRO_ICON}<h2>{lead}</h2>", f'<h3 class="skill">{PRO}</h3>', "What Pro checks"
    return (f'<section id="next"><div class="panel"><header>{head}</header><div>{name}{asked(out, stls, short=True)}'
            f'<a class="what" href="#unchecked">{link}</a></div></div></section>')


def unchecked(out: Path, stls: list[Path], parts: int, different: int, plates: int, nozzle: str) -> str:
    """What a build does not check, told of this project, and what does."""
    told = (f"{many(parts, 'part')} on {many(plates, 'plate')}, " +
            ("none checked against its neighbours" if parts > 1 else "not checked against what it goes with") +
            "; the check needs the parts' STL files in their assembled places",
            f"Not measured against the {html.escape(nozzle)} mm nozzle", "Not measured on the slice",
            f"{many(different, 'different part')}, no other side compared on the slice")
    rows = '<ul class="checks">' + "".join(f"<li><h3>{name}</h3><p>{line}</p></li>" for name, line in zip(UNCHECKED, told)) + "</ul>"
    if has_check():
        return (f'<section id="unchecked"><h2>Next: run the check</h2>{rows}<div class="run">'
                + ('<p class="adds">Where the STL files below do not lie in their assembled places, give files that do:</p>'
                   if stls else "") + f"{asked(out, stls)}</div></section>")
    return (f'<section id="unchecked"><h2>Not checked on this project</h2>{rows}<div class="pro-pair">{compared()}<div>'
            f'<h3 class="skill">{PRO}</h3><p class="adds">Everything this skill does, plus these checks and a report that marks '
            f"each finding in 3D. To run it, give your agent this line:</p>{asked(out, stls)}</div></div></section>")


def summary_html(out: Path, project: b.Project, plates: list[b.Sliced], prices: dict | None = None,
                 work: Path | None = None) -> str:
    """The page of the project written to `out`, from its slices. STL files in `work`, a folder that goes away, are not
    named in it."""
    stls = lasting(project, work)
    cfg, there = placed(out)
    costs = b.cost((project, plates), **prices) if prices else []
    rows: dict[tuple, Row] = {}
    figures, risks, support, shown, held_grams = [], [], [], [], 0.0
    checker, doubts, marks = has_check(), [], []
    for i, (plate, objects) in enumerate(zip(plates, there)):
        where = f"Plate {plate.plate}: " if len(plates) > 1 else ""
        solids, on = [], Counter()
        found, held, numbers_of, spots = [], [], {}, []
        for made, (own, parts) in zip(plate.parts, objects):
            for solid in parts:
                # the studio keeps the name of the file it was sent
                part = project.plates[i].parts[int(re.search(r"_(\d+)\.stl$", solid.source).group(1)) - 1]
                row = rows.setdefault(alike(part), Row(part, len(rows) + 1))
                row.count += 1
                row.plates.append(plate.plate)
                row.support.append(sum(made.support.values()))
                row.shared = row.shared or len(parts) > 1
                solids.append((solid, row.number))
                on[row.number, part.label] += 1
                numbers_of.setdefault(id(made), []).append(row)
            least = np.concatenate([s.tris for s in parts]).min((0, 1)) - [*bed_area(cfg).min(0), 0.0]
            for doubt in made.doubts:
                row = numbers_of[id(made)][doubt.part]
                row.doubtful = True
                if doubt.at:
                    spots.append([row.number, *(round(float(v), 2) for v in least + doubt.at), doubt.across])
            found += [(made.name, risk.removeprefix(f"{made.name}: ")) for risk in made.risks]
            held_grams += sum(made.support.values())
            open_faces = b.overhang([s.tris for s in parts])
            if str(own.get("enable_support", cfg.get("enable_support"))) == "0" and open_faces > OPEN_FACES:
                found.append((made.name, f"support off over {open_faces:.1f} cm² of faces turned down: look at them "
                                         "in the preview, or set enable_support 1"))
            held.append("\n".join(b.support_lines(made)))
        risks += [warning(where, *of, times) for of, times in Counter(found).items()]
        support += [where + text for text in b.counted(filter(None, held))]
        doubts += [doubt_item(where, made.name, numbers_of[id(made)][doubt.part].number, doubt, times, checker)
                   # copies are of the same parts: one that also stands in an object of several has another shape there
                   for made, doubt, times in b.worth_checking(
                       plate.parts, lambda made, doubt: (doubt.part, *(row.number for row in numbers_of[id(made)])))]
        marks.append(spots)
        doubtful = {row.number for made in plate.parts for doubt in made.doubts for row in [numbers_of[id(made)][doubt.part]]}
        numbers = [duration(plate.minutes), f"{plate.grams:.1f} g"] + ([f"cost {costs[i].total:.2f}"] if costs else [])
        shown.append(solids)
        figures.append(f'<figure id="plate-{i + 1}"><figcaption><h3>Plate {html.escape(plate.plate)}</h3><p class="numbers">'
                       + "".join(f"<span>{number}</span>" for number in numbers) + f"</p>{WAYS}</figcaption>"
                       f'<div class="view">{drawing(plate.plate, solids, cfg["filament_colour"], bed_area(cfg))}{HINT}</div><ul class="on">'
                       + "".join(f"<li><b>{n}</b>{html.escape(name)}{f' × {c}' if c > 1 else ''}{DOT if n in doubtful else ''}</li>"
                                 for (n, name), c in sorted(on.items())) + "</ul></figure>")
    cost = "<dd>-<small>No prices given</small></dd>"
    if costs:
        left = sorted({m for c in costs for m in c.unpriced})
        note = f"Without {', '.join(left)}: no price given" if left else "At the prices given"
        cost = f"<dd>{sum(c.total for c in costs):.2f}<small>{html.escape(note)}</small></dd>"
    warnings = f'<ul class="risks">{"".join(risks)}</ul>' if risks else \
        ("<p>None found. Only lifting off the bed, falling over and overhang with support off were looked at: see "
         f'<a href="#unchecked">{"To check" if checker else "Not checked"}</a>.</p>')
    if support:
        told = []
        for text in support:
            head, *lines = html.escape(text).split("\n")
            told.append(f"<li>{head}{''.join(f'<p>{line.strip()}</p>' for line in lines)}</li>")
        warnings += (f'<details class="support"><summary>Support, {held_grams:.1f} g in all</summary><ul>{"".join(told)}</ul></details>')
    on_part = (" Where support stands on a part is read from the slice; whether that matters there is not checked."
               if any(doubt.kind == "support" for plate in plates for made in plate.parts for doubt in made.doubts) else "")
    seen = ('<p class="look">A quick look at the shapes, not measured against the slice. Each may print well.'
            f'{on_part}</p><ul class="risks doubts">{"".join(doubts)}</ul>') if doubts else \
        "<p>Nothing seen in a quick look at the shapes and at where support stands. That is no check of them.</p>"
    label, pill, checks = "To check" if checker else "Not checked", "" if checker else PILL, len(UNCHECKED)
    pieces = sum(row.count for row in rows.values())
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
<header><div class="name">{ICON}<div><h1>{name}</h1>
<p class="soft">{html.escape(cfg["printer_settings_id"])} · {html.escape(cfg["print_settings_id"].split(" @")[0])} · {html.escape(project.bed_type)}</p></div></div>
</header>
<div class="glance"><dl class="totals"><div><dt>Print time</dt><dd>{duration(sum(p.minutes for p in plates))}</dd></div>
<div><dt>Filament</dt><dd>{sum(p.grams for p in plates):.1f} g</dd></div>
<div><dt>Cost</dt>{cost}</div>
<div><dt>Plates</dt><dd>{len(plates)}</dd></div>
<div><dt>Parts</dt><dd><a href="#parts">{pieces}</a>{f"<small>{len(rows)} different</small>" if len(rows) < pieces else ""}</dd></div>
<div><dt>Warnings</dt><dd><a class="{"bad" if risks else "good"}" href="#warnings">{len(risks)}</a></dd></div>
<div><dt>Worth checking</dt><dd><a class="{"maybe" if doubts else "good"}" href="#doubts">{len(doubts)}</a></dd></div>
<div><dt>{label}{pill}</dt><dd><a href="#unchecked">{checks}</a></dd></div></dl>
{shares(plates, cfg)}</div>
<main>
<aside aria-label="Warnings and what is worth checking">
<section id="warnings"><h2>Warnings</h2>{warnings}</section>
<section id="doubts"><h2>Worth checking</h2>{seen}</section>
{card(out, stls, len(doubts))}
</aside>
<div class="board">
<section><h2>Plates</h2><div class="plates{' one' if len(plates) == 1 else ''}">{"".join(figures)}</div></section>
<section id="parts"><h2>Parts</h2><p class="key"><small><b>Bold</b>: set for this part, other than the project's own setting</small></p><table class="parts"><thead><tr><th scope="col">Part</th><th scope="col">Plate</th><th scope="col">Material</th><th scope="col">Walls</th>
<th scope="col">Infill</th><th scope="col">Support</th><th scope="col">Brim</th><th scope="col" class="why">Reason</th></tr></thead>
{"".join(part_row(row, cfg) for row in rows.values())}</table></section>
{unchecked(out, stls, pieces, len(rows), len(plates), str(cfg["nozzle_diameter"][0]))}
</div>
</main>
<script type="application/json" id="solids">{views(shown, cfg["filament_colour"], bed_area(cfg), marks)}</script>
<script>{VIEW}</script>
</body>
</html>
"""


def write_summary(out: Path, project: b.Project, plates: list[b.Sliced], prices: dict | None = None,
                  work: Path | None = None) -> Path:
    """The page of the project written to `out`, beside it as <name>-summary.html, over one of that name."""
    page = out.with_name(f"{out.stem}-summary.html")
    page.write_text(summary_html(out, project, plates, prices, work), encoding="utf-8")
    return page
