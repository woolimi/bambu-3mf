"""One HTML page beside a project: what prints, on which plate, how each part is set and why, and what to look at.

    from summary_page import write_summary

    slices = build(project, studio, out)
    write_summary(out, project, slices, prices={"spool_price": 20})      # parts.3mf -> parts-summary.html

The page holds everything it shows and fetches nothing. Its numbers are those of the slices `build` returns, its
drawings the parts where the written project has them: from above, and in a 3D view to turn, whose meshes are made
lighter to keep the page small. `prices` are the arguments of `bambu3mf.cost`; without them the page has no cost. It ends with what a build does not check. Where `preflight.py` lies beside this
file, it tells how to run it on the project.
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
UNCHECKED = ("Whether the parts fit together", "Thin walls, small gaps and small text",
             "Pieces that may snap between layers", "Other ways to lay each part")
# what each edition does: the feature, and whether the free one has it (Pro has them all)
FEATURES = (("Bambu Studio project from STL files", True), ("Settings chosen from what each part does", True),
            ("Print time, filament weight and cost", True),
            ("Warnings of parts that may lift, warp or fall over", True),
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
:root { --paper:#f4fbf7; --surface:#fff; --quiet:#e9f8f0; --ink:#0f2019; --soft:#4b6157; --line:#cfe5da; --accent:#0d7a52; color-scheme:light; }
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
.name { display:flex; align-items:center; gap:16px; } .name p { margin-top:2px; }
.icon { flex:none; width:56px; height:56px; border-radius:22%; background:linear-gradient(#38c486,#10855a); print-color-adjust:exact; -webkit-print-color-adjust:exact; }
.totals { display:flex; flex-wrap:wrap; gap:20px 56px; margin:28px 0 0; }
.totals dt { color:var(--soft); font-size:14px; } .totals dd { margin:0; font-size:26px; line-height:1.3; font-weight:600; font-variant-numeric:tabular-nums; }
.totals small { display:block; font-weight:400; }
.plates { display:grid; grid-template-columns:repeat(auto-fill,minmax(min(100%,400px),1fr)); gap:40px 32px; }
figure { margin:0; } .view { position:relative; margin-bottom:14px; } .view svg { display:block; width:100%; height:auto; }
.plates.one figure { display:grid; grid-template-columns:minmax(0,580px) minmax(0,1fr); gap:0 40px; align-items:start; } .plates.one { display:block; }
.view canvas { position:absolute; inset:0; width:100%; height:100%; cursor:grab; touch-action:none; } .view canvas:active { cursor:grabbing; }
.view:not(.solid) canvas, .view.solid svg { visibility:hidden; } .view.ready svg { cursor:grab; }
.tip { position:absolute; left:0; top:0; max-width:70%; padding:4px 9px; border-radius:6px; background:var(--ink); color:#fff; font-size:14px; pointer-events:none; } .tip b { margin-right:7px; }
.ways { display:flex; align-items:center; flex-wrap:wrap; gap:6px 14px; margin-bottom:16px; } .ways[hidden], .tip[hidden] { display:none; }
.ways div { display:flex; border:1px solid var(--accent); border-radius:7px; overflow:hidden; }
.ways button { min-width:92px; min-height:34px; padding:0 14px; border:0; background:var(--surface); color:var(--accent); font:inherit; font-size:14px; font-weight:600; white-space:nowrap; cursor:pointer; }
.ways button[aria-pressed=true] { background:var(--accent); color:#fff; } .ways button:focus-visible { outline-offset:-4px; outline-color:currentColor; }
.bed { fill:var(--paper); stroke:#acdfc5; } .grid { stroke:#cdeedd; } .front { fill:var(--soft); }
.part { fill-rule:evenodd; stroke:var(--ink); stroke-linejoin:round; }
.no { fill:var(--ink); stroke:#fff; paint-order:stroke; stroke-linejoin:round; font-weight:650; text-anchor:middle; dominant-baseline:central; pointer-events:none; }
.numbers { margin:2px 0 10px; font-variant-numeric:tabular-nums; }
.on li { display:flex; gap:10px; margin:0 -8px; padding:2px 8px; border-radius:5px; font-size:14px; } .on b { min-width:1.4em; color:var(--accent); font-variant-numeric:tabular-nums; } .on .lit { background:#cdeedd; } .on .lit b { color:var(--ink); }
table { width:100%; border-collapse:collapse; font-size:15px; } th { text-align:left; font-weight:600; }
thead th { color:var(--soft); font-size:14px; padding:0 16px 8px 0; white-space:nowrap; }
tbody th, td { padding:14px 16px 14px 0; border-top:1px solid var(--line); vertical-align:top; } th:last-child, td:last-child { padding-right:0; }
.parts tbody th { width:36%; } .parts tbody th small { display:block; font-weight:400; } .parts .n { color:var(--accent); font-variant-numeric:tabular-nums; }
.swatch { display:inline-block; width:12px; height:12px; margin-right:7px; border:1px solid var(--soft); border-radius:3px; vertical-align:-1px; print-color-adjust:exact; -webkit-print-color-adjust:exact; }
.risks li { display:grid; grid-template-columns:22px 1fr; gap:12px; max-width:80ch; } .risks li + li { margin-top:14px; }
.risks svg { width:22px; height:22px; margin-top:1px; color:var(--accent); }
.support { margin-top:28px; max-width:80ch; } .support h3 { margin-bottom:6px; } .support li { border-top:1px solid var(--line); padding:10px 0; font-size:15px; }
summary { cursor:pointer; min-height:28px; } summary::marker { color:var(--accent); } details p { font-size:14px; color:var(--soft); padding-left:18px; }
:focus-visible { outline:2px solid var(--accent); outline-offset:3px; }
.unchecked { background:var(--quiet); color:var(--soft); font-size:15px; } .unchecked h2 { color:var(--ink); font-size:16px; margin-bottom:10px; }
.unchecked ul { padding-left:18px; list-style:disc; margin-bottom:12px; } .unchecked li::marker { color:var(--accent); } .unchecked details { margin-top:14px; } .unchecked table { max-width:640px; margin-top:8px; font-size:14px; }
.unchecked tbody th, .unchecked td { font-weight:400; padding-top:7px; padding-bottom:7px; border-color:#acdfc5; } .unchecked :is(td,thead th:not(:first-child)) { width:64px; }
code { display:block; margin-top:8px; padding:10px 12px; background:var(--surface); color:var(--ink); border:1px solid #acdfc5; border-radius:6px; font:14px/1.5 ui-monospace,"SF Mono",Menlo,Consolas,monospace; }
@media (max-width:760px) { header, section { padding:26px 20px; } h1 { font-size:26px; } .totals { gap:16px 36px; } .totals dd { font-size:22px; }
  .icon { width:48px; height:48px; } .plates.one figure { display:block; } .ways button { min-height:44px; }
  .parts thead { display:none; } .parts, .parts tbody { display:block; } .parts tr { display:block; border-top:1px solid var(--line); padding:14px 0; } .parts tbody th, .parts td { display:block; width:auto; border:0; padding:0; }
  .parts tbody th { margin-bottom:8px; } .parts td { display:grid; grid-template-columns:84px 1fr; font-size:15px; } .parts td::before { content:attr(data-label); color:var(--soft); } }
@media (pointer:coarse) { .view:not(.solid) + .ways small { visibility:hidden; } }
@media print { .ways, .tip, .view canvas { display:none; } .view.solid svg { visibility:visible; } figure { break-inside:avoid; } }
"""
# the skill's icon; its ground is the style's, and each face has the middle of its tints
ICON = ('<svg class="icon" viewBox="0 0 512 512" aria-hidden="true"><path fill="#e6f7ee" d="M116 301 256 373V419L116 347Z'
        'M116 233 256 305V351L116 279ZM116 165 256 237V283L116 211Z"/><path fill="#c4e9d6" d="M256 373 396 301V347L256 419Z'
        'M256 305 396 233V279L256 351ZM256 237 396 165V211L256 283Z"/><path fill="#f4fbf7" d="M256 93 396 165 256 237 116 165Z"/></svg>')
WAYS = ('<div class="ways" hidden><div role="group" aria-label="View"><button type="button" aria-pressed="true">From above</button>'
        '<button type="button" aria-pressed="false">3D</button></div><small>Drag to turn, scroll or pinch to zoom</small></div>')
# the 3D views: one WebGL picture, drawn for the plate in use and copied to its canvas
VIEW = """
(() => {
const D = JSON.parse(document.getElementById("solids").textContent), [W, H] = D.bed;
const canvas = document.createElement("canvas"), gl = canvas.getContext("webgl2", { antialias: true });
if (!gl) return;
const program = gl.createProgram();
for (const [kind, text] of [[gl.VERTEX_SHADER, `in vec3 a; uniform vec3 size, at, T, X, Y, Z; uniform vec4 S; out vec3 w;
  void main() { w = a * size + at; vec3 q = w - T; gl_Position = vec4(dot(X, q) * S.x, dot(Y, q) * S.y, -dot(Z, q) * S.z - S.w, 1.); }`],
  [gl.FRAGMENT_SHADER, `in vec3 w; uniform vec3 X, Y, Z, c; uniform float lit; out vec4 o;
  void main() { vec3 n = normalize(cross(dFdx(w), dFdy(w)));
    float l = .54 + .28 * max(n.z, 0.) + .28 * max(dot(n, normalize(Z + .5 * Y - .9 * X)), 0.);
    o = vec4(lit > 0. ? min(c * l + .04, 1.) : c, 1.); }`]]) {
  const shader = gl.createShader(kind);
  gl.shaderSource(shader, "#version 300 es\\nprecision highp float;\\n" + text); gl.compileShader(shader); gl.attachShader(program, shader);
}
gl.bindAttribLocation(program, 0, "a"); gl.linkProgram(program);
if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return;
gl.useProgram(program); gl.enable(gl.DEPTH_TEST);
const U = Object.fromEntries(["size", "at", "T", "X", "Y", "Z", "S", "c", "lit"].map(k => [k, gl.getUniformLocation(program, k)]));
const numbers = text => new Uint16Array(Uint8Array.from(atob(text.replace(/-/g, "+").replace(/_/g, "/")), c => c.charCodeAt(0)).buffer);
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], along = (p, v, k) => p.map((x, i) => x + v[i] * k);
const mix = (a, b, k) => a.map((x, i) => x + (b[i] - x) * k);
const INK = [.06, .125, .1], GREEN = [.05, .48, .32], PAPER = [.957, .984, .969], GRID = [.76, .89, .82];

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
const [bed, grid] = held(new Float32Array(lines), new Uint16Array([0, 1, 2, 0, 2, 3]), new Uint16Array(pairs));
const shape = s => { if (!s.faces) { const v = numbers(s.v), t = numbers(s.t); [s.faces, s.edges] = held(v, t, creases(v, t, s.size)); } return s; };
const put = (kind, [array, count], size, at, c, lit) => {
  gl.uniform3fv(U.size, size); gl.uniform3fv(U.at, at); gl.uniform3fv(U.c, c); gl.uniform1f(U.lit, lit);
  gl.bindVertexArray(array); gl.drawElements(kind, count, gl.UNSIGNED_SHORT, 0);
};
const still = matchMedia("(prefers-reduced-motion: reduce)");
const target = gl.createFramebuffer(), colours = gl.createRenderbuffer(), depths = gl.createRenderbuffer(), views = [];
let sized = "";

document.querySelectorAll(".view").forEach((view, index) => {
  const face = view.appendChild(document.createElement("canvas")), pen = face.getContext("2d");
  /* a colour by name or in short goes through the canvas, which tells it as #rrggbb */
  const mixed = c => { pen.fillStyle = c.length === 9 && c[0] === "#" ? c.slice(0, 7) : c; return [1, 3, 5].map(i => parseInt(pen.fillStyle.slice(i, i + 2), 16) / 255); };
  const solids = D.plates[index].map(([s, x, y, z, number, colour]) => ({ s, at: [x, y, z], number, colour: mixed(colour) }));
  const top = Math.max(...solids.map(o => o.at[2] + D.shapes[o.s].size[2])), middle = [W / 2, H / 2, top / 2];
  const tip = view.appendChild(document.createElement("div")), ways = view.nextElementSibling, [above, solid] = ways.querySelectorAll("button");
  const rows = view.closest("figure").querySelectorAll(".on li");
  tip.className = "tip"; tip.hidden = true;
  face.tabIndex = 0; face.setAttribute("role", "img");
  face.setAttribute("aria-label", view.querySelector("svg").getAttribute("aria-label").replace("from above", "in 3D. Arrow keys turn it, plus and minus zoom."));
  let yaw = 0, pitch = Math.PI / 2, zoom = 1, at = middle, lit = null, wait = 0, flight = 0, hover = 0;

  function frame() {
    const [s, c, u, v] = [Math.sin(yaw), Math.cos(yaw), Math.sin(pitch), Math.cos(pitch)];
    const X = [c, s, 0], Y = [-u * s, u * c, v], Z = [v * s, -v * c, u], half = [W / 2, H / 2, top / 2].map(Math.abs);
    const reach = way => dot(way.map(Math.abs), half), w = face.clientWidth, h = face.clientHeight;
    return { X, Y, Z, w, h, scale: zoom * .47 * Math.min(w / reach(X), h / (reach(Y) + W / 25)) };
  }
  function paint(ids) {
    const { X, Y, Z, w, h, scale } = frame();
    gl.viewport(0, 0, canvas.width, canvas.height); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    for (const [k, v] of Object.entries({ T: at, X, Y, Z })) gl.uniform3fv(U[k], v);
    const S = [2 * scale / w, 2 * scale / h, .4 / Math.hypot(W, H, top)];
    gl.uniform4f(U.S, ...S, 0); put(gl.TRIANGLES, bed, [1, 1, 1], [0, 0, -.1], ids ? [0, 0, 0] : PAPER, 0);
    solids.forEach((o, i) => { const s = shape(D.shapes[o.s]);
      put(gl.TRIANGLES, s.faces, s.size, o.at, ids ? [(i + 1 & 255) / 255, (i + 1 >> 8) / 255, 0] : i === lit ? mix(o.colour, [.22, .77, .53], .45) : o.colour, ids ? 0 : 1); });
    if (ids) return;
    gl.uniform4f(U.S, ...S, 1e-4); put(gl.LINES, grid, [1, 1, 1], [0, 0, 0], GRID, 0);
    solids.forEach((o, i) => { const s = D.shapes[o.s], dark = dot(o.colour, [.3, .59, .11]) < .3;
      put(gl.LINES, s.edges, s.size, o.at, i === lit ? GREEN : mix(o.colour, dark ? [1, 1, 1] : INK, dark ? .4 : .62), 0); });
  }
  function size() {
    const r = Math.min(devicePixelRatio || 1, 2), w = Math.max(1, Math.round(face.clientWidth * r)), h = Math.max(1, Math.round(face.clientHeight * r));
    for (const c of [canvas, face]) if (c.width !== w || c.height !== h) { c.width = w; c.height = h; }
    return r;
  }
  function draw() {
    if (!wait) wait = requestAnimationFrame(() => {
      wait = 0; if (!view.classList.contains("solid")) return;
      const r = size(), { X, Y, w, h, scale } = frame(), front = along([W / 2, -W / 14, 0], at, -1);
      paint(false); pen.clearRect(0, 0, face.width, face.height); pen.drawImage(canvas, 0, 0);
      pen.setTransform(r, 0, 0, r, 0, 0); pen.font = "13px system-ui,sans-serif"; pen.textAlign = "center"; pen.textBaseline = "middle"; pen.fillStyle = "#4b6157";
      pen.fillText("Front", w / 2 + dot(X, front) * scale, h / 2 - dot(Y, front) * scale); pen.setTransform(1, 0, 0, 1, 0, 0);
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
    const row = i === null ? null : [...rows].find(r => +r.firstChild.textContent === solids[i].number);
    rows.forEach(r => r.classList.toggle("lit", r === row)); tip.hidden = !row;
    if (row) { tip.innerHTML = row.innerHTML;
      tip.style.transform = `translate(${Math.max(0, Math.min(x + 12, face.clientWidth - tip.offsetWidth))}px,${Math.max(0, y - tip.offsetHeight - 10)}px)`; }
  }
  /* closer to what lies under a point of the picture, and back out to the whole bed */
  function nearer(k, x, y) {
    const { X, Y, Z, w, h, scale } = frame(), next = Math.max(1, Math.min(30, zoom * k)), by = 1 / scale - zoom / next / scale;
    if (next > zoom) at = level(along(along(at, X, (x - w / 2) * by), Y, (h / 2 - y) * by), Z);
    else if (zoom > 1) at = mix(middle, at, (next - 1) / (zoom - 1));
    zoom = next; point(null); draw();
  }
  /* the point turned about: at half the height of the parts, over the bed */
  function level(p, Z) {
    const q = Z[2] > .2 ? along(p, Z, (middle[2] - p[2]) / Z[2]) : p;
    return [Math.max(0, Math.min(W, q[0])), Math.max(0, Math.min(H, q[1])), Math.max(0, Math.min(top, q[2]))];
  }
  function turn(dx, dy) { cancelAnimationFrame(flight); yaw -= dx * .008; pitch = Math.max(.06, Math.min(Math.PI / 2, pitch + dy * .008)); point(null); draw(); }
  function show(on) {
    view.classList.toggle("solid", on); above.setAttribute("aria-pressed", !on); solid.setAttribute("aria-pressed", on);
    cancelAnimationFrame(flight); point(null); if (on) draw(); else { yaw = 0; pitch = Math.PI / 2; zoom = 1; at = middle; }
  }
  function lean() {
    const from = [yaw, pitch], start = performance.now(), last = still.matches ? 0 : 450;
    const step = now => { const k = last ? Math.max(0, Math.min(1, (now - start) / last)) : 1;
      [yaw, pitch] = mix(from, [-.6, .65], k * k * (3 - 2 * k)); draw(); if (k < 1) flight = requestAnimationFrame(step); };
    step(start);
  }
  above.onclick = () => show(false);
  solid.onclick = () => { if (!view.classList.contains("solid")) { show(true); lean(); } face.focus({ preventScroll: true }); };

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
    if (!view.classList.contains("solid")) { show(true); face.focus({ preventScroll: true }); }
    if (down.size === 1) turn(dx, dy);
    else {
      const other = [...down].find(([id]) => id !== e.pointerId)[1], far = p => Math.hypot(p[0] - other[0], p[1] - other[1]);
      nearer(far(now) / Math.max(far(old), 1), (now[0] + other[0]) / 2, (now[1] + other[1]) / 2);
      const { X, Y, Z, scale } = frame(); if (zoom > 1) at = level(along(along(at, X, -dx / 2 / scale), Y, dy / 2 / scale), Z);
    }
    down.set(e.pointerId, now);
  });
  const up = e => { if (!down.delete(e.pointerId) || moved || e.type !== "pointerup" || !view.classList.contains("solid")) return; const p = where(e); point(under(...p), ...p); };
  face.addEventListener("pointerup", up); face.addEventListener("pointercancel", up);
  view.addEventListener("pointerleave", e => { cancelAnimationFrame(hover); if (e.pointerType === "mouse" && !down.size) point(null); });
  face.addEventListener("wheel", e => { if (document.activeElement !== face) return; e.preventDefault(); nearer(Math.exp(-e.deltaY * (e.deltaMode ? .05 : .0015)), ...where(e)); }, { passive: false });
  face.addEventListener("keydown", e => {
    const way = { ArrowLeft: [-12, 0], ArrowRight: [12, 0], ArrowUp: [0, -12], ArrowDown: [0, 12] }[e.key], k = { "+": 1.25, "=": 1.25, "-": .8 }[e.key];
    if (e.ctrlKey || e.metaKey || !way && !k) return;
    e.preventDefault(); if (way) turn(...way); else nearer(k, face.clientWidth / 2, face.clientHeight / 2);
  });
  new ResizeObserver(draw).observe(face);
  view.classList.add("ready"); ways.hidden = false; views.push({ view, ways, show });
});
canvas.addEventListener("webglcontextlost", () => views.forEach(({ view, ways, show }) => { show(false); view.replaceWith(view.querySelector("svg")); ways.hidden = true; }));
})();
"""
WARNING = ('<svg viewBox="0 0 24 24" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" role="img" '
           'aria-label="Warning"><path fill="currentColor" stroke="currentColor" d="M12 3 1.8 21h20.4L12 3Z"/>'
           '<path stroke="#fff" d="M12 10v5M12 17.8v.2"/></svg>')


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


def views(plates: list[list[tuple[b.Solid, int]]], colours: list[str], area: np.ndarray) -> str:
    """The 3D views' data as JSON: the bed, the shapes, and for each plate its solids by shape, place, number and colour."""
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
    data = {"bed": [float(v) for v in np.ptp(area, axis=0)], "shapes": held, "plates": there}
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
    figures, risks, support, shown = [], [], [], []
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
        shown.append(solids)
        figures.append(f'<figure><div><div class="view">{drawing(plate.plate, solids, cfg["filament_colour"], bed_area(cfg))}'
                       f"</div>{WAYS}</div><figcaption>"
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
<header><div class="name">{ICON}<div><h1>{name}</h1>
<p class="soft">{html.escape(cfg["printer_settings_id"])} · {html.escape(cfg["print_settings_id"].split(" @")[0])} · {html.escape(project.bed_type)}</p></div></div>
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
<script type="application/json" id="solids">{views(shown, cfg["filament_colour"], bed_area(cfg))}</script>
<script>{VIEW}</script>
</body>
</html>
"""


def write_summary(out: Path, project: b.Project, plates: list[b.Sliced], prices: dict | None = None) -> Path:
    """The page of the project written to `out`, beside it as <name>-summary.html, over one of that name."""
    page = out.with_name(f"{out.stem}-summary.html")
    page.write_text(summary_html(out, project, plates, prices), encoding="utf-8")
    return page
