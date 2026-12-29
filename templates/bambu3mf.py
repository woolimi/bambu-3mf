# Required Notice: Copyright (c) 2026 Woolim Park
# PolyForm Noncommercial License 1.0.0: https://polyformproject.org/licenses/noncommercial/1.0.0
"""Bambu Studio projects (.3mf) of parts made as STL, written by the studio's own command line.

A project is a printer, a system process with the keys this project changes, its filaments, and its plates of
parts, each part laid on its printing face. A printer and a material are enough to name: the process is the one
the printer's profile gives as its default, and a material ("Bambu PLA Basic") is the filament preset of that
name whose profile lists the printer as compatible. The command line is handed the system profiles with their `inherits`
and `include` chains folded in, so the project carries the printer's own values - start G-code, speeds and
accelerations, each filament's temperatures, bed heats and density - and slices as the GUI does. The GUI reads
the process as its system preset plus the keys listed as changed, so those keys are listed.

What comes out is checked before it is written: every mesh as it went in (the studio repairs what it thinks is
broken, and drops triangles of no area), every object's own settings at the object, every filament able to stick
to the plate, the plate one the printer takes. Then the project is sliced plate by plate, and a plate that cannot print stops the build.

    from bambu3mf import Filament, Part, Plate, Project, Studio, build

For many parts, `plan` makes the plates from the parts and how many of each are needed (`Item`), `fit_test` picks
the ones to print first, `stock` counts the spools to buy, and `verify` reads a written file back for its parts.

Each sliced plate lists its objects as they print (`Made`): the filament each takes, the support it needs and where
that stands and touches, what may lift off the bed or fall over, with what to change, and what a quick look at its shape
finds worth checking (`Doubt`), which is no finding. `cost` prices the plates
and the parts from the same slices.
"""
from __future__ import annotations

import io
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape, unescape

import numpy as np

# the keys an object (or a part of one) may set for itself; the rest are the plate's or the printer's
OBJECT_KEYS = frozenset("""
    adaptive_layer_height alternate_extra_wall apply_scarf_seam_on_circles bottom_color_penetration_layers
    bottom_shell_layers bottom_shell_thickness bottom_surface_density bottom_surface_pattern bridge_angle
    bridge_flow bridge_no_support bridge_speed brim_object_gap brim_type brim_width
    circle_compensation_manual_offset conformal_hub_radius conformal_infill conformal_link_flip_layers
    conformal_link_keep_layers conformal_pole conformal_ray_count conformal_stagger counterbore_hole_bridging
    detect_floating_vertical_shell detect_narrow_internal_solid_infill detect_overhang_wall detect_thin_wall
    elefant_foot_compensation embedding_wall_into_infill enable_circle_compensation enable_height_slowdown
    enable_overhang_speed enable_support enable_support_ironing enforce_support_layers
    ensure_vertical_shell_thickness fill_multiline filter_out_gap_fill flush_into_infill flush_into_objects
    flush_into_support fuzzy_skin fuzzy_skin_first_layer fuzzy_skin_mode fuzzy_skin_noise_type fuzzy_skin_octaves
    fuzzy_skin_persistence fuzzy_skin_point_distance fuzzy_skin_scale fuzzy_skin_thickness gap_infill_speed
    independent_support_layer_height infill_combination infill_direction infill_instead_top_bottom_surfaces
    infill_lock_depth infill_rotate_step infill_shift_step infill_wall_overlap initial_layer_flow_ratio
    inner_wall_line_width inner_wall_speed interface_shells interlocking_beam interlocking_beam_layer_count
    interlocking_beam_width interlocking_boundary_avoidance interlocking_depth interlocking_orientation
    internal_bridge_support_thickness internal_solid_infill_line_width internal_solid_infill_pattern
    internal_solid_infill_speed ironing_direction ironing_flow ironing_inset ironing_pattern ironing_spacing
    ironing_speed ironing_type layer_height line_width locked_skeleton_infill_pattern locked_skin_infill_pattern
    max_bridge_length min_bead_width min_feature_size minimum_sparse_infill_area
    mmu_segmented_region_interlocking_depth mmu_segmented_region_max_width modifier_ignore_infill
    monotonic_travel_into_wall only_one_wall_first_layer outer_wall_line_width outer_wall_speed overhang_1_4_speed
    overhang_2_4_speed overhang_3_4_speed overhang_4_4_speed overhang_totally_speed
    override_filament_scarf_seam_setting periodic_modifier periodic_modifier_apply_layers
    periodic_modifier_skip_layers precise_outer_wall precise_z_height print_flow_ratio raft_contact_distance
    raft_expansion raft_first_layer_density raft_first_layer_expansion raft_layers role_base_wipe_speed
    scarf_angle_threshold seam_gap seam_placement_away_from_overhangs seam_position seam_slope_conditional
    seam_slope_entire_loop seam_slope_gap seam_slope_inner_walls seam_slope_min_length seam_slope_start_height
    seam_slope_steps seam_slope_type skeleton_infill_density skeleton_infill_line_width skin_infill_density
    skin_infill_depth skin_infill_line_width slice_closing_radius slicing_mode slowdown_end_acc slowdown_end_height
    slowdown_end_speed slowdown_start_acc slowdown_start_height slowdown_start_speed small_perimeter_speed
    small_perimeter_threshold smooth_coefficient smooth_speed_discontinuity_area solid_infill_filament
    sparse_infill_anchor sparse_infill_anchor_max sparse_infill_density sparse_infill_filament
    sparse_infill_lattice_angle_1 sparse_infill_lattice_angle_2 sparse_infill_line_width sparse_infill_pattern
    sparse_infill_speed sub_top_surface_pattern support_angle support_base_pattern support_base_pattern_spacing
    support_bottom_interface_spacing support_bottom_z_distance support_critical_regions_only support_expansion
    support_filament support_interface_bottom_layers support_interface_filament support_interface_loop_pattern
    support_interface_not_for_body support_interface_pattern support_interface_spacing support_interface_speed
    support_interface_top_layers support_ironing_direction support_ironing_flow support_ironing_inset
    support_ironing_pattern support_ironing_spacing support_ironing_speed support_line_width
    support_object_first_layer_gap support_object_xy_distance support_on_build_plate_only
    support_remove_small_overhang support_speed support_style support_threshold_angle support_top_z_distance
    support_type symmetric_infill_y_axis thick_bridges top_area_threshold top_color_penetration_layers
    top_one_wall_type top_shell_layers top_shell_thickness top_solid_infill_flow_ratio top_surface_density
    top_surface_line_width top_surface_pattern top_surface_speed tree_support_branch_angle
    tree_support_branch_diameter tree_support_branch_diameter_angle tree_support_branch_distance
    tree_support_wall_count vertical_shell_speed wall_distribution_count wall_filament wall_generator wall_loops
    wall_sequence wall_transition_angle wall_transition_filter_deviation wall_transition_length wipe_speed
    xy_contour_compensation xy_hole_compensation
""".split())
# a plate type, and the filament key that holds the bed's heat on it (0: the filament does not stick there)
BED_HEAT = {"Textured PEI Plate": "textured_plate_temp", "High Temp Plate": "hot_plate_temp",
            "Engineering Plate": "eng_plate_temp", "Cool Plate": "cool_plate_temp",
            "Supertack Plate": "supertack_plate_temp"}
# an extruder by name, and the studio's number for it on a printer of two: the first reaches the bed's left edge,
# the second its right
NOZZLES = {"left": 1, "right": 2}
# the nozzle a project prints through: the command line gives every extruder this kind
NOZZLE_KIND = "Standard"
# what a profile names about itself, not a setting
PROFILE_META = ("name", "type", "from", "instantiation", "inherits", "include")
STL_RECORD = np.dtype([("normal", "<f4", 3), ("tri", "<f4", (3, 3)), ("attr", "<u2")])
DOWN = np.array([0.0, 0.0, -1.0])
# a part this many times taller than the side of a square as large as its first layer is slender
SLENDER = 2.9
# a section is worth checking under this area, cm2, that is this many times smaller than one above it with as many times
# its side standing on it, or than one below it with STEM times its side
NECK_CM2, NECK, STEM = 1.0, 3.0, 8.0
# two faces that close on each other by this many degrees or more make a wedge, not a thin wall or a narrow gap: a chamfer
# closes on the wall beside it by 30 or more, a wall drawn with draft by a few
WEDGE = 25.0
# faces turned down are many from this area, cm2, and this share of the surface, or this weight of support for the part's own
MUCH_CM2, MUCH_SHARE, MUCH_HELD = 1.0, 0.1, 0.2
# a first layer smaller than this, cm2, or than this share of the part's outline seen from above, holds too little
SMALL_CONTACT, SMALL_SHARE = 0.2, 0.02
# a brim this wide, mm, holds a slender part or a small first layer; one this wide, the corners of a long part
HOLDS, HOLDS_CORNERS = 5.0, 8.0
# the length of first layer, mm, from which a material's shrinking lifts the ends, by the start of its
# filament_type
SHRINKS = {"PC": 40.0, "PA": 100.0, "PPA": 100.0, "PET-": 100.0, "ABS": 100.0, "ASA": 100.0, "PETG": 200.0}
# a corner turns at least this much, degrees, within this length of outline, mm
CORNER, CORNER_WITHIN = 60.0, 2.0
# printers without walls or a lid that are not told by their profile's printer_structure ("i3")
OPEN_PRINTERS = {"Bambu Lab P1P"}
# the grid support is laid over the part's faces on, mm, and the reach within which touched spots are one face
CELL, REACH = 0.5, 2.5
# what holds a slender part to the bed
BRIM = {"brim_type": "outer_only", "brim_width": "6", "brim_object_gap": "0"}


@dataclass(frozen=True)
class Studio:
    #: the command line: BambuStudio.app/Contents/MacOS/BambuStudio, or the extracted AppImage's AppRun
    app: Path
    #: the profiles it ships: .../resources/profiles/BBL
    profiles: Path


@dataclass(frozen=True)
class Filament:
    #: a material ("Bambu PLA Basic"), or a system filament preset as the studio names it ("Bambu PLA Basic
    #: @BBL P2S")
    profile: str
    colour: str = "#FFFFFF"
    #: the nozzle this filament runs through. On a printer of two extruders (H2D, H2D Pro, X2D, H2C) "left" or
    #: "right"; on one that changes nozzles (H2C, H3C, P3C) also the studio's own number of the nozzle, from 0 -
    #: on the H2C 0 is the left one and 1 to 6 the right extruder's, on the H3C its Standard nozzles count
    #: alone. The number picks the extruder, and within one only says which filaments share a nozzle. Give every
    #: filament one, all in the same way, or none and let the studio share them out to purge least
    nozzle: str | int = ""


@dataclass
class Part:
    stl: Path
    #: its filament, counting from 1 in Project.filaments
    filament: int = 1
    #: the direction in the STL's frame that goes down onto the bed; None keeps it as drawn
    down: tuple[float, float, float] | None = None
    #: a turn about the bed's vertical after laying, degrees
    turn: float = 0.0
    #: this object's own settings over the project's process (OBJECT_KEYS only)
    params: dict[str, str] = field(default_factory=dict)
    #: parts sharing a number above 0 become one object of several parts, each in its own filament; the
    #: object is laid down as a whole, so the parts keep their places against each other
    together: int = 0
    #: where the middle of the part's footprint (or its object's) goes on its plate, mm; None leaves it to the
    #: studio's arranger
    at: tuple[float, float] | None = None
    #: the name the studio shows; the STL's stem by default
    name: str = ""
    #: what the part does - what it carries, how it is loaded, what mates with it, where it works - the reason
    #: for its material and settings; printed with the build's report
    role: str = ""

    @property
    def label(self) -> str:
        return self.name or self.stl.stem


@dataclass(frozen=True)
class Item:
    """A part and how many of it are needed, for `plan` to put on plates."""
    part: Part
    count: int = 1
    #: items of two groups never share a plate; the group stands in its plates' names
    group: str = ""


@dataclass
class Plate:
    name: str
    parts: list[Part]
    #: the prime tower's corner, mm, on a plate placed by hand (`at`) that holds two filaments or more; the
    #: arranger finds it a place otherwise
    tower: tuple[float, float] | None = None


@dataclass
class Project:
    plates: list[Plate]
    filaments: list[Filament]
    #: the keys this project changes on the system process
    process: dict[str, str] = field(default_factory=dict)
    #: a system process preset ("0.16mm High Quality @BBL P2S", or without its "@..."); the printer's default if empty
    base_process: str = ""
    #: a machine profile, named with its nozzle
    printer: str = "Bambu Lab P2S 0.4 nozzle"
    bed_type: str = "Textured PEI Plate"


@dataclass(frozen=True)
class Touch:
    """A stretch of a part's surface that support touches."""
    part: str
    cm2: float
    #: the way the surface faces, and the box round the stretch, mm, both in the part's own coordinates
    faces: tuple[float, float, float]
    lo: tuple[float, float, float]
    hi: tuple[float, float, float]
    #: which of the object's parts, where two go by one name
    index: int = 0


@dataclass(frozen=True)
class Doubt:
    """Something seen on an object that may matter in print: a quick look at its shape, or at where the slice
    has support standing on it, and no check of either."""
    #: "thin", "gap", "neck", "support" or "side"; an object has one of each at most
    kind: str
    text: str
    #: which of the object's parts
    part: int = 0
    #: where, mm from the object's least corner, and half the width of the section there; none for the whole object
    at: tuple[float, float, float] | None = None
    across: float = 0.0


@dataclass(frozen=True)
class Made:
    """One object of a sliced plate. Its parts' coordinates are those of the file each was imported from; `build`
    turns them back into the STL's as drawn."""
    name: str
    #: grams of each filament in it, by filament number, with its support and brim
    weights: dict[int, float]
    #: grams of each filament in its support alone
    support: dict[int, float]
    #: the time its moves take at their set speeds, for sharing out the plate's
    seconds: float
    #: the area its support covers on the bed, cm2
    on_bed: float
    #: the faces its support stands on, and those it holds up, the largest first
    on_part: list[Touch]
    under: list[Touch]
    #: what may lift off the bed or fall over, with what to change
    risks: list[str]
    #: what is worth checking, and was not
    doubts: list[Doubt] = field(default_factory=list)


@dataclass(frozen=True)
class Sliced:
    plate: str
    minutes: float
    grams: float
    #: metres of each filament the plate uses, by filament number
    metres: dict[int, float]
    #: the nozzle each filament runs through, by filament number, in the studio's numbers from 0
    nozzles: dict[int, int] = field(default_factory=dict)
    #: grams of each filament the plate uses, by filament number
    weights: dict[int, float] = field(default_factory=dict)
    #: its objects, in the plate's order
    parts: list[Made] = field(default_factory=list)


@dataclass(frozen=True)
class Cost:
    """What a plate or a part costs, in the currency of the prices given."""
    name: str
    material: float
    electricity: float
    machine: float
    failure: float
    margin: float
    #: the materials it uses that no price was given for
    unpriced: tuple[str, ...] = ()
    #: a plate's objects, which add up to the plate
    parts: list[Cost] = field(default_factory=list)

    @property
    def total(self) -> float:
        return self.material + self.electricity + self.machine + self.failure + self.margin


@dataclass(frozen=True)
class Stock:
    """What a build takes of one filament, in grams."""
    filament: Filament
    plates: int
    #: as sliced: parts, support and brim
    sliced: float
    #: with the purge that starts each plate
    used: float
    #: with the spare share
    buy: float
    spools: int


@lru_cache(maxsize=None)
def presets(studio: Studio, kind: str) -> dict[str, Path]:
    """Every profile of a kind (machine, process, filament) by name. A file's name can differ from its profile's
    ("PA/PET" is "PA PET" on disk), and some makers' filaments sit in folders of their own."""
    out = {}
    for path in sorted((studio.profiles / kind).rglob("*.json")):
        name = json.loads(path.read_text(encoding="utf-8")).get("name")
        if name:
            out[name] = path
    return out


def printers(studio: Studio) -> list[str]:
    """The machine profiles the studio ships, one a printer and nozzle size."""
    out = []
    for name, path in presets(studio, "machine").items():
        own = json.loads(path.read_text(encoding="utf-8"))
        if own.get("type") == "machine" and own.get("instantiation") == "true":
            out.append(name)
    return out


def fits(studio: Studio, kind: str, name: str, printer: str) -> bool:
    """Whether a process or filament preset can be picked in the studio and lists the printer as compatible."""
    profile = flattened(studio, kind, name)
    return profile.get("instantiation") == "true" and printer in (profile.get("compatible_printers") or [])


def preset(studio: Studio, kind: str, name: str, printer: str) -> str:
    """The process or filament preset for a printer: `name` itself when it is a preset's whole name, else the one
    called `name @...` that lists the printer as compatible. The part after the @ is no guide to the printer."""
    known = presets(studio, kind)
    if name in known and (" @" in name or fits(studio, kind, name, printer)):
        if not fits(studio, kind, name, printer):
            print(f"warning: {kind} preset {name!r} does not list {printer} as compatible", file=sys.stderr)
        return name
    if " @" in name:
        raise SystemExit(f"no {kind} profile {name!r} in {studio.profiles}")
    found = [n for n in known if n.split(" @")[0].lower() == name.lower() and fits(studio, kind, n, printer)]
    if len(found) == 1:
        return found[0]
    if found:
        raise SystemExit(f"{len(found)} {kind} presets called {name!r} fit {printer}, name one: {', '.join(found)}")
    others = sorted({n.split(" @")[0] for n in known if fits(studio, kind, n, printer)})
    raise SystemExit(f"no {kind} preset called {name!r} fits {printer}; it takes: {', '.join(others)}")


def machine_of(studio: Studio, printer: str) -> dict:
    """A printer's machine profile, flattened; a name the studio does not have stops with those it has."""
    known = printers(studio)
    if printer not in known:
        near = [n for n in known if printer.lower() in n.lower()]
        raise SystemExit(f"no printer {printer!r}; the studio has: {', '.join(near or known)}")
    return flattened(studio, "machine", printer)


def resolved(project: Project, studio: Studio) -> Project:
    """The project with its process and filaments named as the studio's own presets for its printer."""
    machine = machine_of(studio, project.printer)
    process = project.base_process or machine["default_print_profile"]
    return replace(project, base_process=preset(studio, "process", process, project.printer),
                   filaments=[replace(f, profile=preset(studio, "filament", f.profile, project.printer))
                              for f in project.filaments])


def refused_beds(studio: Studio, machine: dict) -> set[str]:
    """The plates a printer does not take, as `curr_bed_type` has them. Its model lists them under the GUI's
    names, where one entry can hold two ("Smooth PEI Plate / High Temp Plate")."""
    path = presets(studio, "machine").get(machine.get("printer_model", ""))
    listed = json.loads(path.read_text(encoding="utf-8")).get("not_support_bed_type", "") if path else ""
    return {name.strip() for entry in listed.split(";") for name in entry.split(" / ") if name.strip()}


def flattened(studio: Studio, kind: str, name: str) -> dict:
    """A system profile with its `inherits` chain and its `include` templates folded in, the base's keys first:
    the command line reads only the keys a file names and falls back to its own defaults for the rest."""
    path = presets(studio, kind).get(name)
    if path is None:
        raise SystemExit(f"no {kind} profile {name!r} in {studio.profiles}")
    own = json.loads(path.read_text(encoding="utf-8"))
    out = flattened(studio, kind, own["inherits"]) if own.get("inherits") else {}
    for template in own.get("include") or []:
        out.update({k: v for k, v in flattened(studio, kind, template).items() if k not in PROFILE_META})
    out.update(own)
    out.pop("inherits", None)
    out.pop("include", None)
    return out


def profiles(project: Project, studio: Studio) -> tuple[dict, dict, list[dict]]:
    """The printer's, the process's and each filament's profile, flattened."""
    return (flattened(studio, "machine", project.printer), flattened(studio, "process", project.base_process),
            [flattened(studio, "filament", f.profile) for f in project.filaments])


def read_tris(path: Path) -> np.ndarray:
    data = path.read_bytes()
    count = int(np.frombuffer(data, "<u4", 1, 80)[0]) if len(data) >= 84 else -1
    if len(data) != 84 + 50 * count:
        raise SystemExit(f"{path}: not a binary STL")
    return np.frombuffer(data, STL_RECORD, count, 84)["tri"].astype(np.float64)


def write_tris(tris: np.ndarray, path: Path) -> None:
    rec = np.zeros(len(tris), STL_RECORD)
    rec["tri"] = tris
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    rec["normal"] = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    path.write_bytes(b"bambu3mf".ljust(80, b" ") + np.uint32(len(tris)).tobytes() + rec.tobytes())


def rot_to(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """The rotation taking direction a onto direction b."""
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
    v, c = np.cross(a, b), float(a @ b)
    if np.linalg.norm(v) < 1e-12:
        if c > 0:
            return np.eye(3)
        axis = np.cross(a, [1.0, 0.0, 0.0])
        axis = axis if np.linalg.norm(axis) > 1e-6 else np.cross(a, [0.0, 1.0, 0.0])
        axis /= np.linalg.norm(axis)
        return 2.0 * np.outer(axis, axis) - np.eye(3)
    k = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + k + k @ k / (1.0 + c)


def turned(part: Part) -> np.ndarray:
    """The rotation that lays a part on its printing face and turns it about the vertical."""
    rot = np.eye(3) if part.down is None else rot_to(np.asarray(part.down, float), DOWN)
    t = np.radians(part.turn)
    return np.array([[np.cos(t), -np.sin(t), 0.0], [np.sin(t), np.cos(t), 0.0], [0.0, 0.0, 1.0]]) @ rot


def laid(part: Part) -> np.ndarray:
    """The part's triangles turned onto its printing face and about the vertical, with the triangles of no area
    dropped: two corners on one float32 point, which the studio drops on import."""
    tris = read_tris(part.stl) @ turned(part).T
    f = tris.astype(np.float32)
    flat = np.all(f[:, 0] == f[:, 1], 1) | np.all(f[:, 1] == f[:, 2], 1) | np.all(f[:, 0] == f[:, 2], 1)
    return tris[~flat]


def run(studio: Studio, args: list[str], cwd: Path) -> subprocess.CompletedProcess:
    if not studio.app.is_file():
        raise SystemExit(f"Bambu Studio not found at {studio.app}")
    # the AppImage runs with LC_ALL=C, which garbles paths that are not ASCII
    env = None if sys.platform == "darwin" else {**os.environ, "LC_ALL": "C.UTF-8"}
    return subprocess.run([str(studio.app), *args], cwd=cwd, capture_output=True, text=True, env=env)


def nozzle_kinds(machine: dict) -> list[list[str]]:
    """The kind of every nozzle each extruder holds, as the printer comes."""
    kinds = machine.get("default_nozzle_volume_type") or [NOZZLE_KIND]
    counts = [int(c) for c in machine.get("extruder_max_nozzle_count") or ["1"] * len(machine["nozzle_diameter"])]
    if len(counts) == 1 and len(kinds) == counts[0]:
        return [kinds]
    return [[(kinds + kinds[-1:] * i)[i]] * c for i, c in enumerate(counts)]


def numbered_nozzles(kinds: list[list[str]]) -> list[int]:
    """The extruder each nozzle is on, by the nozzle's number."""
    return [i for i, own in enumerate(kinds, start=1) for _ in range(own.count(NOZZLE_KIND))]


def check_printer(project: Project, machine: dict, filaments: list[dict], refused: set[str]) -> None:
    """What the printer cannot do and the command line takes without a word."""
    if project.bed_type not in BED_HEAT:
        raise SystemExit(f"bed_type {project.bed_type!r} is not one of {', '.join(BED_HEAT)}")
    if project.bed_type in refused:
        raise SystemExit(f"{project.printer} does not take the {project.bed_type}; "
                         f"it takes: {', '.join(b for b in BED_HEAT if b not in refused)}")
    kinds = nozzle_kinds(machine)
    drives = machine.get("extruder_type") or ["Direct Drive"] * len(kinds)
    for f, profile in zip(project.filaments, filaments):
        has = profile.get("filament_extruder_variant") or [f"{drives[0]} {NOZZLE_KIND}"]
        if not any(f"{d} {NOZZLE_KIND}" in has for d in drives):
            raise SystemExit(f"{f.profile} prints only through a {' or '.join(has)} nozzle; the studio's command line "
                             f"gives a project {NOZZLE_KIND} ones - choose the nozzle and slice it in the studio's window")
    chosen = [f.nozzle for f in project.filaments]
    if all(c == "" for c in chosen):
        return
    count = sum(k.count(NOZZLE_KIND) for k in kinds)
    ways = []
    if len(kinds) == 2:
        ways.append(" or ".join(f'"{k}"' for k in NOZZLES))
    if count > len(kinds):
        ways.append(f"a number from 0 to {count - 1}")
    if not ways:
        raise SystemExit(f"{project.printer} has one nozzle: leave a filament's `nozzle` out")
    numbers = [isinstance(c, int) for c in chosen]
    if all(numbers) and count > len(kinds) and all(0 <= c < count for c in chosen):
        return
    if not any(numbers) and len(kinds) == 2 and all(c in NOZZLES for c in chosen):
        return
    raise SystemExit(f"{project.printer}: give every filament a nozzle in one way, {'; or '.join(ways)}: {chosen}")


def check(project: Project) -> None:
    """What the studio would take without a word but not use."""
    n = len(project.filaments)
    for plate in project.plates:
        if not plate.parts:
            raise SystemExit(f"plate {plate.name!r} holds nothing")
        if len({p.at is None for p in plate.parts}) > 1:
            raise SystemExit(f"plate {plate.name!r}: place every part (`at`) or none")
        if plate.parts[0].at is not None and len({p.filament for p in plate.parts}) > 1 and plate.tower is None:
            raise SystemExit(f"plate {plate.name!r} is placed by hand and holds several filaments: "
                             "give it a `tower`, or the prime tower stands off the bed")
        groups: dict[int, list[Part]] = {}
        for p in plate.parts:
            if not 1 <= p.filament <= n:
                raise SystemExit(f"{p.stl.name}: filament {p.filament}, but the project has {n}")
            wrong = sorted(set(p.params) - OBJECT_KEYS)
            if wrong:
                raise SystemExit(f"{p.stl.name}: {', '.join(wrong)} cannot be set on an object - "
                                 "put it in the project's process, or make it a project of its own")
            if p.together:
                groups.setdefault(p.together, []).append(p)
        for k, members in groups.items():
            if any(m.params != members[0].params or m.at != members[0].at for m in members):
                raise SystemExit(f"plate {plate.name!r}, object {k}: its parts must share params and `at`")


def footed(plate: Plate) -> list[tuple[Part, np.ndarray, np.ndarray]]:
    """A plate's parts, laid, each with the point its object stands on: the middle of the object's footprint, at
    its floor."""
    parts = [(p, laid(p)) for p in plate.parts]
    lo: dict[int, np.ndarray] = {}
    hi: dict[int, np.ndarray] = {}
    for j, (p, tris) in enumerate(parts):
        key = p.together or -1 - j
        pts = tris.reshape(-1, 3)
        lo[key] = np.minimum(lo.get(key, np.inf), pts.min(0))
        hi[key] = np.maximum(hi.get(key, -np.inf), pts.max(0))
    keys = [p.together or -1 - j for j, p in enumerate(plate.parts)]
    return [(p, tris, np.array([*((lo[k] + hi[k]) / 2)[:2], lo[k][2]])) for (p, tris), k in zip(parts, keys)]


def stl_name(plate: int, part: int) -> str:
    """What the studio is told a part's file is called, by the plate's and the part's place from 0."""
    return f"p{plate + 1}_{part + 1}.stl"


def drawn(project: Project) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """How to turn a point of each file sent to the studio back into its STL as drawn: (point + move) @ turn."""
    return {stl_name(i, j): (foot, turned(p)) for i, plate in enumerate(project.plates)
            for j, (p, _, foot) in enumerate(footed(plate))}


def assemble(project: Project, work: Path) -> tuple[list[dict], dict[str, tuple[Part, int]]]:
    """The command line's assemble list, the laid STLs written beside it, and each file's part and triangle count."""
    plates, sent = [], {}
    for i, plate in enumerate(project.plates):
        objects = []
        # an object's footprint middle at its STL origin, its floor at zero: the studio puts the origin at `at`,
        # and slices an object where it sits, not set down
        for j, (p, tris, foot) in enumerate(footed(plate)):
            path = work / stl_name(i, j)
            write_tris(tris - foot, path)
            sent[path.name] = (p, len(tris))
            x, y = p.at if p.at is not None else (0.0, 0.0)
            objects.append({"path": str(path), "count": 1, "filaments": [p.filament],
                            "assemble_index": [p.together], "pos_x": [x], "pos_y": [y], "pos_z": [0.0],
                            "print_params": dict(p.params), "height_ranges": []})
        plates.append({"plate_name": plate.name, "need_arrange": plate.parts[0].at is None,
                       "plate_params": {}, "objects": objects})
    return plates, sent


def with_parts(ms: str, sent: dict[str, tuple[Part, int]]) -> str:
    """model_settings with every mesh checked to be as it went in, each object and part named, and each object's
    own settings at the object (a part of an assembled object carries them only on itself)."""
    left = dict(sent)
    wrong = []

    def one_object(m: re.Match) -> str:
        head, body = m.group(1), m.group(2)
        parts = []

        def one_part(pm: re.Match) -> str:
            text = pm.group(0)
            src = re.search(r'<metadata key="source_file" value="([^"]+)"/>', text)
            name = src.group(1) if src else "?"
            if name not in left:
                wrong.append(f"{name}: not one of the parts sent")
                return text
            part, want = left.pop(name)
            parts.append(part)
            stat = re.search(r'<mesh_stat face_count="(\d+)" edges_fixed="(\d+)" degenerate_facets="(\d+)" '
                             r'facets_removed="(\d+)" facets_reversed="(\d+)" backwards_edges="(\d+)"/>', text)
            faces, *fixes = map(int, stat.groups()) if stat else (-1, 0)
            if faces != want or any(fixes):
                wrong.append(f"{part.stl.name}: {want} triangles in, {faces} out, repairs {fixes}")
            label = escape(part.label, {'"': "&quot;"})
            return re.sub(r'(<metadata key="name" value=")[^"]*', lambda n: n.group(1) + label, text, count=1)

        body = re.sub(r'<part id="\d+" subtype="normal_part"[^>]*>.*?</part>', one_part, body, flags=re.S)
        if not parts:
            return m.group(0)
        first = parts[0]
        label = escape(first.label, {'"': "&quot;"})
        head = re.sub(r'(<metadata key="name" value=")[^"]*', lambda n: n.group(1) + label, head, count=1)
        own = dict(re.findall(r'^\s*<metadata key="(\w+)" value="([^"]*)"/>', body.split("<part", 1)[0], re.M))
        missing = {k: v for k, v in first.params.items() if own.get(k) != str(v)}
        if missing:
            body = "".join(f'\n    <metadata key="{k}" value="{escape(str(v))}"/>' for k, v in missing.items()) + body
        return head + body

    ms = re.sub(r'(<object id="\d+">\s*<metadata key="name" value="[^"]*"/>)(.*?)(?=</object>)', one_object, ms,
                flags=re.S)
    if wrong or left:
        raise SystemExit("the studio changed the parts:\n  " + "\n  ".join(
            wrong + [f"{p.stl.name}: not in the project" for p, _ in left.values()]))
    return ms


def with_settings(cfg: dict, project: Project, kinds: list[list[str]]) -> dict:
    """project_settings as the GUI reads it: the system process and the keys this project changes, the plate,
    and the filaments' colours and purge tables sized to the filaments."""
    n = len(project.filaments)
    unknown = sorted(set(project.process) - set(cfg))
    if unknown:
        raise SystemExit(f"not process settings: {', '.join(unknown)}")
    for k, v in project.process.items():
        cfg[k] = [str(v)] * len(cfg[k]) if isinstance(cfg[k], list) else str(v)
    cfg["print_settings_id"] = project.base_process
    cfg["inherits_group"] = [project.base_process] + [""] * n + [project.printer]
    cfg["different_settings_to_system"] = [";".join(sorted(project.process))] + [""] * n + [""]
    cfg["curr_bed_type"] = project.bed_type
    heat = cfg[BED_HEAT[project.bed_type]]
    for f, h in zip(project.filaments, heat):
        if float(h) <= 0:
            raise SystemExit(f"{f.profile} does not stick to the {project.bed_type} (its profile heats it to 0)")
    plates = len(project.plates)
    for k in ("wipe_tower_x", "wipe_tower_y"):
        cfg[k] = (cfg[k] + cfg[k][-1:] * plates)[:plates]
    for i, plate in enumerate(project.plates):
        if plate.tower is not None:
            cfg["wipe_tower_x"][i], cfg["wipe_tower_y"][i] = (f"{v:g}" for v in plate.tower)
    cfg["filament_colour"] = [f.colour for f in project.filaments]
    # the command line leaves the purge tables at the printer's four slots: one row and column a filament, and
    # on a printer of two nozzles a table a nozzle, or the slicer reads past the end of it
    nozzles = len(cfg["nozzle_diameter"])
    cfg["flush_volumes_matrix"] = ["0" if i == j else cfg["flush_volumes_matrix"][1]
                                   for _ in range(nozzles) for i in range(n) for j in range(n)]
    cfg["flush_multiplier"] = (cfg.get("flush_multiplier") or ["1"])[:1] * nozzles
    cfg["flush_volumes_vector"] = cfg["flush_volumes_vector"][:2 * n]
    # how many nozzles of which kind each extruder holds: the GUI has it from the printer, the command line
    # leaves it empty, and a printer of two nozzles then finds none to slice with
    if not any(cfg.get("extruder_nozzle_stats") or []):
        cfg["extruder_nozzle_stats"] = ["|".join(f"{kind}#{own.count(kind)}" for kind in dict.fromkeys(own))
                                        for own in kinds]
    chosen = [f.nozzle for f in project.filaments]
    if any(c != "" for c in chosen):
        on = numbered_nozzles(kinds)
        numbered = isinstance(chosen[0], int)
        extruder = [on[c] if numbered else NOZZLES[c] for c in chosen]
        cfg["filament_map_mode"] = "Nozzle Manual" if numbered else "Manual"
        cfg["filament_map"] = [str(e) for e in extruder]
        cfg["filament_nozzle_map"] = [str(c if numbered else on.index(e)) for c, e in zip(chosen, extruder)]
        # the nozzle kind, by its number: 0 is NOZZLE_KIND
        cfg["filament_volume_map"] = ["0"] * n
    else:
        for k in ("filament_map", "filament_nozzle_map", "filament_volume_map"):
            cfg[k] = (cfg.get(k) or ["1"])[:1] * n
    return cfg


def with_plates(ms: str, cfg: dict) -> str:
    """model_settings with each plate's filament map following the project's: a plate's own map, when it has
    one, stands over the project's."""
    mode = cfg.get("filament_map_mode")
    if mode not in ("Manual", "Nozzle Manual"):
        return ms
    rows = (f'\n    <metadata key="filament_map_mode" value="{mode}"/>'
            f'\n    <metadata key="filament_maps" value="{" ".join(cfg["filament_map"])}"/>'
            f'\n    <metadata key="filament_volume_maps" value="{" ".join(cfg["filament_volume_map"])}"/>')

    def one(m: re.Match) -> str:
        body = re.sub(r'\n\s*<metadata key="(filament_map_mode|filament_maps|filament_volume_maps)" value="[^"]*"/>', "",
                      m.group(2))
        return m.group(1) + rows + body
    return re.sub(r'(<plate>\s*<metadata key="plater_id" value="\d+"/>)(.*?)(?=</plate>)', one, ms, flags=re.S)


def export(project: Project, studio: Studio, out: Path) -> int:
    """The project written to `out` by the studio's command line and checked. Returns the plate count."""
    check(project)
    project = resolved(project, studio)
    machine, process, filament_profiles = profiles(project, studio)
    check_printer(project, machine, filament_profiles, refused_beds(studio, machine))
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        plates, sent = assemble(project, work)
        (work / "assemble.json").write_text(json.dumps({"plates": plates}))
        (work / "machine.json").write_text(json.dumps(machine))
        (work / "process.json").write_text(json.dumps(process))
        filaments = []
        for i, f in enumerate(filament_profiles, start=1):
            (work / f"filament{i}.json").write_text(json.dumps(f))
            filaments.append(str(work / f"filament{i}.json"))
        raw = work / "raw.3mf"
        done = run(studio, ["--load-settings", f"{work / 'machine.json'};{work / 'process.json'}",
                            "--load-filaments", ";".join(filaments),
                            "--load-assemble-list", str(work / "assemble.json"),
                            "--allow-multicolor-oneplate", "--allow-rotations",
                            "--export-3mf", raw.name, "--outputdir", str(work)], work)
        if done.returncode != 0 or not raw.is_file():
            if full := re.search(r"arrange failed: ap\.name p(\d+)_", done.stdout + done.stderr):
                raise SystemExit(f"plate {project.plates[int(full.group(1)) - 1].name!r} does not hold its parts: "
                                 "move some to another plate, or give plan() a lower `fill`")
            raise SystemExit(f"Bambu Studio export failed ({done.returncode}):\n"
                             f"{done.stdout[-3000:]}\n{done.stderr[-2000:]}")
        # read it all before writing: the studio can still be touching the file it just wrote
        with zipfile.ZipFile(raw) as zin:
            entries = [(item, zin.read(item.filename)) for item in zin.infolist()]
    files = {item.filename: data for item, data in entries}
    ms = with_parts(files["Metadata/model_settings.config"].decode(), sent)
    cfg = with_settings(json.loads(files["Metadata/project_settings.config"]), project, nozzle_kinds(machine))
    if cfg.get("filament_settings_id") != [f.profile for f in project.filaments]:
        raise SystemExit(f"the studio loaded {cfg.get('filament_settings_id')}, "
                         f"not {[f.profile for f in project.filaments]}")
    ms = with_plates(ms, cfg)
    files["Metadata/model_settings.config"] = ms.encode()
    files["Metadata/project_settings.config"] = json.dumps(cfg, indent=4).encode()
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zout:
        for item, _ in entries:
            zout.writestr(item, files[item.filename])
    return ms.count("<plate>")


def filament_nozzles(plate: str) -> dict[int, int]:
    """The nozzle each filament runs through on a plate of slice_info, by filament number."""
    return {int(i): int(n) for i, n in re.findall(r'<filament id="(\d+)"[^>]*\bgroup_id="(\d+)', plate)}


def misplaced(plate: str, machine: dict, filaments: list[dict]) -> list[str]:
    """The filaments of a sliced plate on an extruder not made for them: one the printer's profile rules out (the
    H2C's left one for TPU), or one whose drive the filament's profile has no values for (the X2D's right one is a
    Bowden). The command line slices past both, also where it shares the nozzles out itself."""
    drives = machine.get("extruder_type") or []
    barred = [entry.split(",") for entry in machine.get("unprintable_filament_types") or []]
    extruder = {int(n): int(e) for n, e in re.findall(r'<nozzle id="(\d+)" extruder_id="(\d+)"', plate)}
    nozzles = filament_nozzles(plate)
    out = []
    for i, kind in re.findall(r'<filament id="(\d+)"[^>]*\btype="([^"]*)"', plate):
        e = extruder.get(nozzles.get(int(i), -1), 0)
        if 0 < e <= len(barred) and kind in barred[e - 1]:
            side = next((name for name, number in NOZZLES.items() if number == e), str(e))
            out.append(f"filament {i} ({kind}) is on the {side} extruder, which its profile does not print {kind} on")
        has = filaments[int(i) - 1].get("filament_extruder_variant") if int(i) <= len(filaments) else None
        if 0 < e <= len(drives) and has and not any(v.startswith(f"{drives[e - 1]} ") for v in has):
            out.append(f"filament {i} ({kind}) is on the {drives[e - 1]} extruder, for which its preset has no values")
    return out


def metadata(text: str) -> dict[str, str]:
    """The key and value pairs of a stretch of model_settings or slice_info."""
    return {k: unescape(v, {"&quot;": '"'}) for k, v in re.findall(r'<metadata key="(\w+)" value="([^"]*)"/>', text)}


@dataclass
class Solid:
    """A part of an object where it stands in the project, its triangles in the project's millimetres."""
    name: str
    filament: int
    tris: np.ndarray
    #: from the project's millimetres back to the file it was imported from: (point - move) @ turn + offset
    move: np.ndarray
    turn: np.ndarray
    offset: np.ndarray
    source: str


def solids(z: zipfile.ZipFile) -> dict[tuple[str, int], tuple[dict[str, str], list[Solid]]]:
    """Every object of a project where it stands, by its id and which copy it is: its own settings, and the parts of
    it that print (modifiers and negative parts are not)."""
    model = ET.fromstring(z.read("3D/3dmodel.model"))
    core, prod = "{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}", \
        "{http://schemas.microsoft.com/3dmanufacturing/production/2015/06}"

    def matrix(text: str | None) -> tuple[np.ndarray, np.ndarray]:
        """A 3MF transform: p' = p @ M + t, the matrix stored row by row."""
        a = [float(v) for v in (text or "1 0 0 0 1 0 0 0 1 0 0 0").split()]
        return np.array(a[:9]).reshape(3, 3), np.array(a[9:])

    settings, parts = {}, {}
    for number, body in re.findall(r'<object id="(\d+)">(.*?)</object>',
                                   z.read("Metadata/model_settings.config").decode(), re.S):
        settings[number] = metadata(body.split("<part", 1)[0])
        for part, kind, rest in re.findall(r'<part id="(\d+)" subtype="(\w+)"[^>]*>(.*?)</part>', body, re.S):
            parts[number, part] = kind, metadata(rest)
    files: dict[str, ET.Element] = {"3D/3dmodel.model": model}
    meshes: dict[tuple[str, str], tuple[np.ndarray, np.ndarray]] = {}

    def mesh(path: str, number: str) -> tuple[np.ndarray, np.ndarray]:
        """The points, and the three of each triangle."""
        if (path, number) not in meshes:
            root = files.get(path)
            if root is None:
                root = files[path] = ET.fromstring(z.read(path))
            found = next((o.find(f"{core}mesh") for o in root.iter(f"{core}object") if o.get("id") == number), None)
            if found is None:
                return np.empty((0, 3)), np.empty((0, 3), int)
            v = np.array([[float(e.get(k)) for k in "xyz"] for e in found.find(f"{core}vertices")])
            t = np.array([[int(e.get(k)) for k in ("v1", "v2", "v3")] for e in found.find(f"{core}triangles")], int)
            meshes[path, number] = v, t
        return meshes[path, number]

    components = {o.get("id"): o.findall(f"{core}components/{core}component") for o in model.iter(f"{core}object")}
    out: dict[tuple[str, int], tuple[dict[str, str], list[Solid]]] = {}
    copies: Counter = Counter()
    for item in model.iter(f"{core}item"):
        number = item.get("objectid")
        own = settings.get(number, {}) | ({"printable": "0"} if item.get("printable") == "0" else {})
        turn, move = matrix(item.get("transform"))
        there = []
        # an object can hold its mesh itself
        for c in components.get(number) or [ET.Element("component", objectid=number)]:
            kind, meta = parts.get((number, c.get("objectid")), ("normal_part", {}))
            points, corners = mesh((c.get(f"{prod}path") or "3D/3dmodel.model").lstrip("/"), c.get("objectid"))
            if kind != "normal_part" or not len(corners):
                continue
            inner, shift = matrix(c.get("transform"))
            whole, at = inner @ turn, shift @ turn + move
            if np.linalg.det(whole) < 0:      # mirrored: the corners go round the other way
                corners = corners[:, ::-1]
            # the points move, not the triangles: a point two of them share must stay one, to the last bit, for `outline`
            there.append(Solid(meta.get("name") or own.get("name", "?"),
                               int(meta.get("extruder") or 0) or int(own.get("extruder") or 0) or 1,
                               (points @ whole + at)[corners], at, np.linalg.inv(whole), np.array([float(meta.get(f"source_offset_{k}") or 0) for k in "xyz"]),
                               meta.get("source_file", "")))
        out[number, copies[number]] = own, there
        copies[number] += 1
    return out


@dataclass
class Trace:
    """What the G-code lays down for one object: millimetres of filament by filament number, in all and in support,
    the seconds its moves take, the boxes round its walls, round its walls' lowest layer and round its brim, and its
    support's lines."""
    fed: Counter = field(default_factory=Counter)
    support: Counter = field(default_factory=Counter)
    seconds: float = 0.0
    walls: list[float] = field(default_factory=lambda: [math.inf, math.inf, -math.inf, -math.inf])
    foot: list[float] = field(default_factory=lambda: [math.inf, math.inf, -math.inf, -math.inf])
    brim: list[float] = field(default_factory=lambda: [math.inf, math.inf, -math.inf, -math.inf])
    #: the height of the nozzle on the walls' lowest layer, and the support's thickest layer
    low: float = math.inf
    thick: float = 0.0
    #: x, y from, x, y to, and the height of the nozzle
    lines: list[tuple[float, float, float, float, float]] = field(default_factory=list)


def traced(gcode: Iterable[str]) -> dict[str, Trace]:
    """The G-code read by object, by the ids the studio labels them with. The prime tower and the printer's own
    moves belong to none."""
    out: dict[str, Trace] = {}
    now, feature, filament, thick = "", "", 1, 0.0

    def widen(box: list[float], xs: list[float], ys: list[float]) -> None:
        box[:] = min(box[0], *xs), min(box[1], *ys), max(box[2], *xs), max(box[3], *ys)

    x = y = z = 0.0
    speed = 1.0
    for line in gcode:
        if line[:1] == "G" and line[1:3] in ("0 ", "1 ", "2 ", "3 "):
            words = {w[0]: w[1:] for w in line.split(";", 1)[0].split()[1:]}
            try:
                nx, ny = float(words.get("X", x)), float(words.get("Y", y))
                z, speed = float(words.get("Z", z)), float(words.get("F", speed))
                fed = float(words.get("E", 0.0))
                length = math.hypot(nx - x, ny - y)
                xs, ys = [x, nx], [y, ny]
                if line[1] in "23" and ("I" in words or "J" in words):
                    # an arc about a centre given from where it starts
                    i, j = float(words.get("I", 0.0)), float(words.get("J", 0.0))
                    swept = math.atan2(ny - y - j, nx - x - i) - math.atan2(-j, -i)
                    swept = (swept if line[1] == "3" else -swept) % math.tau or math.tau
                    length = math.hypot(i, j) * swept
                    if now and fed > 0:
                        # as short straight lines
                        n = max(math.ceil(length / CELL), 1)
                        step = (swept if line[1] == "3" else -swept) / n
                        turns = [(math.cos(k * step), math.sin(k * step)) for k in range(1, n)]
                        xs = [x, *(x + i - i * c + j * s for c, s in turns), nx]
                        ys = [y, *(y + j - i * s - j * c for c, s in turns), ny]
            except ValueError:      # a template of the printer's, in the settings the file ends with
                continue
            if now and feature not in ("Prime tower", "Custom"):
                t = out.setdefault(now, Trace())
                t.seconds += length / max(speed, 1.0) * 60.0
                if fed > 0 and length > 0:
                    t.fed[filament] += fed
                    if feature.startswith("Support"):
                        t.support[filament] += fed
                        t.thick = max(t.thick, thick)
                        t.lines += zip(xs, ys, xs[1:], ys[1:], [z] * (len(xs) - 1))
                    elif feature == "Brim":
                        widen(t.brim, xs, ys)
                    else:
                        widen(t.walls, xs, ys)
                        if z < t.low - 1e-4:
                            t.low, t.foot = z, [math.inf, math.inf, -math.inf, -math.inf]
                        if z < t.low + 1e-4:
                            widen(t.foot, xs, ys)
            x, y = nx, ny
        elif line.startswith("; FEATURE:"):
            feature = line[10:].strip()
        elif line.startswith("; LAYER_HEIGHT:"):
            thick = float(line[15:])
        elif line.startswith("; OBJECT_ID:"):
            now = line[12:].strip()
        elif line.startswith("; stop printing object") and line.rsplit(":", 1)[1].strip() == now:
            now = ""
        elif m := re.match(r"\s*T(\d+)(?=[\s;]|$)", line):      # "T1", or "T1 H0" where nozzles are changed
            if int(m.group(1)) < 1000:      # above: the studio's own numbers for no filament
                filament = int(m.group(1)) + 1
    return out


def section(tris: np.ndarray, height: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The lines a mesh's surface makes at a height, the solid on their left: their starts, their ends, and how far the
    surface leans there, 0 for an upright wall to 1 for one facing up and -1 for one facing down."""
    above = tris[:, :, 2] >= height
    count = above.sum(1)
    cut = tris[(count == 1) | (count == 2)]
    above = above[(count == 1) | (count == 2)]
    if not len(cut):
        return np.empty((0, 2)), np.empty((0, 2)), np.empty(0)
    # the corner alone on its side, and the edges to the other two, taken from below to above so that two
    # triangles that share an edge find the same point on it
    lone = np.where(above.sum(1) == 1, above.argmax(1), (~above).argmax(1))
    rows = np.arange(len(cut))
    a = cut[rows, lone]
    ends = []
    for k in (1, 2):
        b = cut[rows, (lone + k) % 3]
        up = above[rows, lone][:, None]
        low, high = np.where(up, b, a), np.where(up, a, b)
        ends.append((low + (high - low) * ((height - low[:, 2]) / (high[:, 2] - low[:, 2]))[:, None])[:, :2])
    n = np.cross(cut[:, 1] - cut[:, 0], cut[:, 2] - cut[:, 0])
    along = ends[1] - ends[0]
    back = along[:, 1] * n[:, 0] - along[:, 0] * n[:, 1] < 0      # the outside is on the right
    lean = n[:, 2] / np.maximum(np.linalg.norm(n, axis=1), 1e-12)
    return np.where(back[:, None], ends[1], ends[0]), np.where(back[:, None], ends[0], ends[1]), lean


def outline(tris: np.ndarray, height: float) -> list[np.ndarray]:
    """The loops a mesh's surface makes at a height, each a row of points: outsides counter-clockwise, holes the
    other way."""
    start, end, _ = section(tris, height)
    return chained(zip(map(tuple, start), map(tuple, end)))


def chained(edges: Iterable[tuple[tuple, tuple]]) -> list[np.ndarray]:
    """The loops that edges, each from a point to a point, make end to start, each a row of points."""
    after: dict[tuple, list[tuple]] = {}
    for p, q in edges:
        if p != q:
            after.setdefault(p, []).append(q)
    loops = []
    while after:
        first = here = next(iter(after))
        loop = []
        while here in after:
            loop.append(here)
            follows = after[here]
            step = follows.pop()
            if not follows:
                del after[here]
            here = step
            if here == first:
                break
        if len(loop) > 2:
            loops.append(np.array(loop))
    return loops


def loop_area(loop: np.ndarray) -> float:
    p = loop - loop[0]
    q = np.roll(p, -1, 0)
    return float((p[:, 0] * q[:, 1] - p[:, 1] * q[:, 0]).sum() / 2)


def sharp_corners(loop: np.ndarray) -> int:
    """The corners of an outline that point outward (CORNER, CORNER_WITHIN); a rounding wider than that is none."""
    steps = np.roll(loop, -1, 0) - loop
    lengths = np.hypot(*steps.T)
    loop, steps, lengths = (v[lengths > 0.01] for v in (loop, steps, lengths))
    if len(loop) < 3:
        return 0
    first = int(lengths.argmax()) + 1
    steps, lengths = np.roll(steps, -first, 0), np.roll(lengths, -first)
    heading = np.arctan2(steps[:, 1], steps[:, 0])
    turns = np.degrees((heading - np.roll(heading, 1) + np.pi) % (2 * np.pi) - np.pi)
    corners, i = 0, 0
    while i < len(turns):
        turn, gone, j = turns[i], lengths[i], i + 1
        while turn < CORNER and j < len(turns) and gone <= CORNER_WITHIN:
            turn, gone, j = turn + turns[j], gone + lengths[j], j + 1
        if turn >= CORNER:
            corners, i = corners + 1, j
        else:
            i += 1
    return corners


def overhang(parts: list[np.ndarray]) -> float:
    """The area of an object's faces turned more than 45 degrees down above the bed, cm2, but for those that lie on
    another of its parts. Hole ceilings and bridges count too. `parts` are the triangles of each part."""
    tris = np.concatenate(parts)
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    size = np.linalg.norm(n, axis=1)
    down = (n[:, 2] < -0.7071 * size) & (tris[:, :, 2].min(1) > tris[:, :, 2].min() + 0.3)
    area = float(size[down].sum()) / 2
    if len(parts) > 1 and area:
        lo, hi = tris.min((0, 1))[:2], tris.max((0, 1))[:2]
        cells, z, t = rastered(tris, lo, np.ceil((hi - lo) / CELL).astype(int) + 1)
        up = n[t, 2] > 0
        # sorted by cell and then height
        tops, faces_down = np.sort(cells[up] * 1e4 + z[up]), down[t]
        # a cell on the edge between two triangles comes once for each
        under, one = np.unique(np.round(cells[faces_down] * 1e4 + z[faces_down], 3), return_index=True)
        held = np.searchsorted(tops, under + 0.05) > np.searchsorted(tops, under - 0.05)
        area -= float((size[t[faces_down]] / -n[t[faces_down], 2])[one][held].sum()) * CELL ** 2
    return max(area, 0.0) / 100


def adhesion(name: str, tris: np.ndarray, first_layer: float, kinds: Iterable[str], brim: float, how: str,
             open_printer: bool) -> list[str]:
    """What may lift an object off the bed or topple it, each with its numbers and what to change.

    `tris` is the object as it stands, `kinds` the filament_type of its parts, `brim` the width of its brim, mm, and
    `how` the words for it. What a wide enough brim holds is not reported; a material that shrinks on a printer
    without an enclosure is, whatever its brim.
    """
    low, high = tris[:, :, 2].min(), tris[:, :, 2].max()
    loops = outline(tris, low + first_layer / 2)
    contact = max(sum(loop_area(loop) for loop in loops), 0.0)
    # what it covers seen from above, floors one over another once
    lo, hi = tris.min((0, 1))[:2], tris.max((0, 1))[:2]
    shadow = len(np.unique(rastered(tris, lo, np.ceil((hi - lo) / CELL).astype(int) + 1)[0])) * CELL ** 2
    tall = float(high - low)
    ratio = tall / math.sqrt(max(contact, 1.0))
    wide = "brim_type outer_only, brim_width 8, brim_object_gap 0"
    out = []
    if brim < HOLDS:
        if contact < SMALL_CONTACT * 100 or contact < SMALL_SHARE * shadow:
            out.append(f"{name}: its first layer is {contact / 100:.2f} cm² under an outline of {shadow / 100:.1f} cm², "
                       f"{how}: too small to hold. Lay it on a larger face, or set {wide}")
        elif ratio > SLENDER:
            out.append(f"{name}: {tall:.0f} mm tall on {contact / 100:.2f} cm², {ratio:.1f} times the side of that area "
                       f"(over {SLENDER:g} is slender), {how}: it can be knocked over. Set {wide}, or lay it on a "
                       "longer face")
    found = [(limit, kind) for kind in kinds for start, limit in SHRINKS.items()
             if kind == start or kind.startswith(start if start.endswith("-") else (f"{start}-", f"{start}6"))]
    if not found:
        return out
    limit, kind = min(found)
    outsides = [loop for loop in loops if loop_area(loop) > 0]
    if not outsides:
        return out
    longest = max(outsides, key=lambda loop: np.hypot(*np.ptp(loop, axis=0)))
    length = float(np.hypot(*np.ptp(longest, axis=0)))
    corners = sharp_corners(longest)
    mild = kind.startswith("PETG")
    if length < limit or mild and not corners or brim >= HOLDS_CORNERS and (mild or not open_printer):
        return out
    todo = []
    if brim < HOLDS_CORNERS:
        todo.append(f"set {wide}" + (", or paint brim ears on the corners" if corners else ""))
    if not mild:
        todo.append("glue the plate")
        todo.append("this printer is open, so use an enclosed one or print it in PLA or PETG" if open_printer
                    else "keep the door and lid closed, the chamber at 40 °C or more")
    todo = "; ".join(todo)
    out.append(f"{name}: {length:.0f} mm of {kind} on the bed with {corners} sharp corner(s), {how}: {kind} shrinks and "
               f"can lift the ends from {limit:.0f} mm on. {todo[0].upper()}{todo[1:]}")
    return out


def levels(tris: np.ndarray, most: int = 32) -> list[float]:
    """Heights to look at a mesh at: between each two of its flat faces, and evenly where those are far apart."""
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    flat = np.abs(n[:, 2]) > 0.999 * np.linalg.norm(n, axis=1)
    z = tris[:, :, 2]
    ends = np.unique(np.r_[z.min(), z.max(), z[flat, 0]].round(2))
    between = sorted(((b - a, a) for a, b in zip(ends, ends[1:]) if b - a > 0.1), reverse=True)[:most]
    out = []
    for tall, low in between:
        many = math.ceil(tall / float(np.ptp(z)) * most)
        out += [float(low + (k + 0.5) * tall / many) for k in range(many)]
    return sorted(out)


def within(points: np.ndarray, start: np.ndarray, end: np.ndarray) -> np.ndarray:
    """Whether each point lies in the solid whose section the lines are, one body over another counted once."""
    x, y = points[:, 0][:, None], points[:, 1][:, None]
    up, down = (start[:, 1] <= y) & (end[:, 1] > y), (end[:, 1] <= y) & (start[:, 1] > y)
    rise = np.where(end[:, 1] == start[:, 1], 1.0, end[:, 1] - start[:, 1])
    right = start[:, 0] + (y - start[:, 1]) * (end[:, 0] - start[:, 0]) / rise > x
    return (up & right).sum(1) > (down & right).sum(1)


def narrow(start: np.ndarray, end: np.ndarray, lean: np.ndarray, wall: float, gap: float
           ) -> dict[str, tuple[float, np.ndarray, int]]:
    """The narrowest wall ("thin") under `wall` and the narrowest gap under `gap` in a section: how wide, its middle,
    and the line it was seen from. Two steep faces that run nearly alongside each other make one, over a
    millimetre or so, upright or both leaning one way; the point of a wedge and the edge a chamfer or a countersink runs
    out to do not."""
    way = end - start
    long = np.hypot(*way.T)
    step = max(0.2, float(long.sum()) / 20_000)
    good = (long > 1e-6) & (np.abs(lean) < 0.7)
    many = np.where(good, np.ceil(long / step), 0).astype(int)
    share = long / np.maximum(many, 1)
    line = np.repeat(np.arange(len(long)), many)
    if not len(line):
        return {}
    part = (np.arange(len(line)) - np.repeat(np.cumsum(many) - many, many) + 0.5) / many[line]
    at = start[line] + way[line] * part[:, None]
    out = np.stack([way[line, 1], -way[line, 0]], 1) / long[line][:, None]
    tilt = np.degrees(np.arcsin(np.clip(lean[line], -1, 1)))
    # points of cells side by side, as wide as what is looked for
    cell = np.floor((at - at.min(0)) / max(wall, gap)).astype(np.int64) + 1
    row = int(cell[:, 1].max()) + 2
    key = cell[:, 0] * row + cell[:, 1]
    order = np.argsort(key, kind="stable")
    width = {"thin": np.full(len(line), np.inf), "gap": np.full(len(line), np.inf)}
    for beside in [i * row + j for i in (-1, 0, 1) for j in (-1, 0, 1)]:
        first = np.searchsorted(key[order], key + beside)
        count = np.searchsorted(key[order], key + beside, "right") - first
        p = np.repeat(np.arange(len(line)), count)
        q = order[np.arange(len(p)) - np.repeat(np.cumsum(count) - count, count) + first[p]]
        facing = ((out[p] * out[q]).sum(1) < -0.9) & (np.abs(tilt[p] + tilt[q]) < WEDGE)
        p, q = p[facing], q[facing]
        to = at[q] - at[p]
        far, aside = (to * out[p]).sum(1), np.abs(to[:, 0] * out[p, 1] - to[:, 1] * out[p, 0])
        for kind, deep, limit in (("thin", -far, wall), ("gap", far, gap)):
            hit = (deep > 0.02) & (deep < limit - 0.02) & (aside <= 0.6 * step)
            np.minimum.at(width[kind], p[hit], deep[hit])
    found = {}
    for kind, sign in (("thin", -1), ("gap", 1)):
        some = np.flatnonzero(np.isfinite(width[kind]))
        skip = len(some) // 400 + 1
        some = some[::skip]
        if not len(some):
            continue
        deep = width[kind][some]
        # solid between the two and none beyond, or the other way round, with every body of the object there
        near, middle, past = (within(at[some] + out[some] * (sign * d)[:, None], start, end)
                              for d in (np.full(len(some), -0.05), deep / 2, deep + 0.05))
        some = some[(near == past) & (near == (kind == "gap")) & (middle == (kind == "thin"))]
        while len(some):
            least = some[width[kind][some].argmin()]
            close = np.hypot(*(at[some] - at[least]).T) < 3
            if share[line[some[close]]].sum() * skip >= 1.5:
                wide = float(np.median(width[kind][some[close]]))
                found[kind] = wide, at[least] + out[least] * sign * wide / 2, int(line[least])
                break
            some = some[~close]
    return found


def doubted(parts: list[np.ndarray], nozzle: float, held: float = 0.0) -> list[Doubt]:
    """What a quick look at an object finds worth checking, from the triangles of its parts as it stands: thin walls and
    narrow gaps, a narrow section under much of the object, and many faces turned down where another side has few.
    `held` is the weight of its support against its own."""
    tris = np.concatenate(parts)
    lo, hi = tris.min((0, 1)), tris.max((0, 1))
    seen: dict[str, list] = {"thin": [], "gap": []}
    areas = []
    for z in levels(tris):
        cuts = [section(p[(p[:, :, 2].min(1) < z) & (p[:, :, 2].max(1) >= z)], z) for p in parts]
        start, end, lean = (np.concatenate(column) for column in zip(*cuts))
        if not len(start):
            continue
        of = np.repeat(np.arange(len(cuts)), [len(c[0]) for c in cuts])
        # from a corner of its own, or the sums lose their last digits
        a, b = start - lo[:2], end - lo[:2]
        own = np.bincount(of, (a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) / 2, len(parts))
        areas.append((z - lo[2], max(float(own.sum()), 0.01), int(own.argmax()), start.min(0), start.max(0)))
        for kind, (wide, at, line) in narrow(start, end, lean, 2 * nozzle, nozzle).items():
            seen[kind].append((wide, z - lo[2], at, int(of[line])))
    out = []

    def spot(kind: str, text: str, part: int, at: np.ndarray, z: float, across: float = 0.0) -> None:
        out.append(Doubt(kind, text, part, tuple(round(float(v), 2) for v in (*(at - lo[:2]), z)), round(across, 2)))

    for kind, text in (("thin", "thin place, about {} mm near z {:.0f} mm "
                                f"(under {2 * nozzle:g} mm, two lines of the {nozzle:g} mm nozzle): "
                                "may print thinner than drawn or not at all"),
                       ("gap", "narrow gap, about {} mm near z {:.0f} mm "
                               f"(under {nozzle:g} mm, one line of the {nozzle:g} mm nozzle): may close up in print")):
        if seen[kind]:
            least = min(seen[kind], key=lambda s: s[0])[0]
            alike = [s for s in seen[kind] if s[0] < least + 0.05]
            wide, z, at, part = alike[len(alike) // 2]
            spot(kind, text.format(f"{wide:.2f}".rstrip("0").rstrip("."), z), part, at, z)
    necks = []
    for i, (z, area, part, least, most) in enumerate(areas):
        above, side = float(hi[2] - lo[2]) - z, math.sqrt(area)
        wider = max((a[1] for a in areas[i + 1:]), default=0.0) > NECK * area and above > NECK * side
        stem = max((a[1] for a in areas[:i]), default=0.0) > NECK * area and above > STEM * side
        if z > 1 and area < NECK_CM2 * 100 and (wider or stem):
            necks.append((above / side, z, area, above, part, least, most))
    if necks:
        _, z, area, above, part, least, most = max(necks, key=lambda n: n[0])
        spot("neck", f"narrow section, {area / 100:.2f} cm² at z {z:.0f} mm with {above:.0f} mm standing above it: "
                     "may snap between layers", part, (least + most) / 2, z, float(np.hypot(*(most - least))) / 2)
    down = overhang(parts)
    size = float(np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1).sum()) / 200
    if down >= MUCH_CM2 and (down >= MUCH_SHARE * size or held >= MUCH_HELD):
        others = []
        for way in np.concatenate([np.eye(3), -np.eye(3)[:2]]):
            turned_ = [p @ rot_to(way, DOWN).T for p in parts]
            whole = np.concatenate(turned_)
            n = np.cross(whole[:, 1] - whole[:, 0], whole[:, 2] - whole[:, 0])
            low = whole[:, :, 2].max(1) < whole[:, :, 2].min() + 0.05
            foot = -float(n[low, 2].sum()) / 200
            # a side to stand on
            if foot >= 1 and float(np.ptp(whole[:, :, 2])) <= SLENDER * math.sqrt(foot * 100):
                others.append(overhang(turned_))
        if others and min(others) <= down / 2:
            few = f"{min(others):.1f} cm²" if min(others) >= 0.05 else "none"
            out.append(Doubt("side", f"{down:.1f} cm² of faces turned down as it lies, {few} on another side: "
                                     "another side down may need less support"))
    return out


def rastered(tris: np.ndarray, lo: np.ndarray, shape: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Where the middles of a grid's cells (CELL wide, from `lo`) meet a mesh: the cell's number, the height and the
    triangle, a row for every surface over a cell."""
    a, b, c = (tris[:, k] - [*lo, 0.0] for k in range(3))
    first = np.ceil(np.minimum(np.minimum(a, b), c)[:, :2] / CELL - 0.5).clip(0).astype(int)
    last = np.minimum(np.floor(np.maximum(np.maximum(a, b), c)[:, :2] / CELL - 0.5), shape - 1).astype(int)
    size = (last - first + 1).clip(0)
    counts = size[:, 0] * size[:, 1]
    twice = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    counts[np.abs(twice) < 1e-9] = 0
    # so many cells at a time, or a large mesh's boxes fill the memory
    batch = np.cumsum(counts) // 2_000_000
    out = []
    for k in np.unique(batch[counts > 0]):
        t = np.repeat(np.arange(len(tris)), np.where(batch == k, counts, 0))
        start = np.r_[True, t[1:] != t[:-1]]
        place = np.arange(len(t)) - np.maximum.accumulate(np.where(start, np.arange(len(t)), 0))
        ix, iy = first[t, 0] + place // size[t, 1], first[t, 1] + place % size[t, 1]
        x, y = (ix + 0.5) * CELL, (iy + 0.5) * CELL
        u = ((x - a[t, 0]) * (c[t, 1] - a[t, 1]) - (y - a[t, 1]) * (c[t, 0] - a[t, 0])) / twice[t]
        v = ((b[t, 0] - a[t, 0]) * (y - a[t, 1]) - (b[t, 1] - a[t, 1]) * (x - a[t, 0])) / twice[t]
        inside = (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9)
        height = a[t, 2] + u * (b[t, 2] - a[t, 2]) + v * (c[t, 2] - a[t, 2])
        out.append(((ix * shape[1] + iy)[inside], height[inside], t[inside]))
    if not out:
        return np.empty(0, int), np.empty(0), np.empty(0, int)
    return tuple(np.concatenate(column) for column in zip(*out))


def touched(parts: list[Solid], lines: np.ndarray, bed: float, layer: float, top_gap: float, bottom_gap: float,
            frames: dict[str, tuple[np.ndarray, np.ndarray]]) -> tuple[float, list[Touch], list[Touch]]:
    """Where an object's support is: the area it covers on the bed, cm2, the faces it stands on and those it holds up.

    `lines` are the support's (Trace.lines) in the project's millimetres, `bed` the height under which they lie on the
    bed, `layer` the thicker of the part's layers and the support's. A face is touched where support ends just
    under it, or starts just over it, within the gap the settings leave and a layer; support that passes a face's
    edge on its way up touches nothing there.
    """
    steps = np.ceil(np.hypot(lines[:, 2] - lines[:, 0], lines[:, 3] - lines[:, 1]) / (CELL / 2)).astype(int) + 1
    row = np.repeat(np.arange(len(lines)), steps)
    along = ((np.arange(len(row)) - np.repeat(np.cumsum(steps) - steps, steps)) / np.repeat(np.maximum(steps - 1, 1),
                                                                                              steps))[:, None]
    xy = lines[row, :2] + (lines[row, 2:4] - lines[row, :2]) * along
    height = lines[row, 4]
    lo = xy.min(0) - 2 * CELL
    shape = (np.ceil((xy.max(0) - lo) / CELL) + 3).astype(int)
    cell = ((xy - lo) / CELL).astype(int)
    floor = min(float(p.tris[:, :, 2].min()) for p in parts)
    number = cell[:, 0] * shape[1] + cell[:, 1]
    on_bed = len(np.unique(number[height < bed])) * CELL ** 2 / 100
    # the cells with support in or beside them, sorted by cell and then height
    tall = 1e4
    spots = np.unique(number * tall + np.round(height, 2))
    beside = np.array([i * shape[1] + j for i in (-1, 0, 1) for j in (-1, 0, 1)])
    column = np.unique((spots[:, None] + beside * tall).ravel())

    def support(cells: np.ndarray, low: np.ndarray, high: np.ndarray) -> np.ndarray:
        """Whether support lies between two heights in each cell."""
        return np.searchsorted(column, cells * tall + high) > np.searchsorted(column, cells * tall + low)

    found = {True: [], False: []}
    for k, part in enumerate(parts):
        n = np.cross(part.tris[:, 1] - part.tris[:, 0], part.tris[:, 2] - part.tris[:, 0])
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        box = part.tris[:, :, :2].min(1), part.tris[:, :, :2].max(1)
        # a wall is passed, not touched
        near = (np.abs(n[:, 2]) > 0.17) & (box[1] > lo).all(1) & (box[0] < lo + shape * CELL).all(1)
        tris, n = part.tris[near], n[near]
        cells, z, t = rastered(tris, lo, shape)
        lean = np.hypot(n[t, 0], n[t, 1]) / np.abs(n[t, 2]) * CELL      # a sloping face's rise over a cell
        past = 2.5 * lean + 1.5 * layer      # above what holds the cells beside, on a slope
        up = n[t, 2] > 0
        ends = support(cells, z - top_gap - 1.5 * layer - lean, z + layer / 2 + lean) & \
            ~support(cells, z + past, z + past + 3 * layer)
        starts = support(cells, z + layer / 4 - lean, z + bottom_gap + 2.5 * layer + lean) & \
            ~support(cells, z - past - 3 * layer, z - past) & (z > floor + layer)
        for stands, hit in ((True, up & starts), (False, ~up & ends)):
            if hit.any():
                at = np.stack([lo[0] + (cells[hit] // shape[1] + 0.5) * CELL,
                               lo[1] + (cells[hit] % shape[1] + 0.5) * CELL, z[hit]], 1)
                found[stands] += faces(part, at, n[t[hit]], frames.get(part.source), k)
    return on_bed, *(sorted(found[k], key=lambda touch: -touch.cm2) for k in (True, False))


def faces(part: Solid, at: np.ndarray, normals: np.ndarray, frame: tuple[np.ndarray, np.ndarray] | None,
          index: int) -> list[Touch]:
    """The touched points of a part, one a cell, gathered into stretches of surface and told in the part's own
    coordinates: its file's, or its STL's as drawn where `frame` says how to turn them back."""
    boxes, which = np.unique(np.floor(at / REACH).astype(int), axis=0, return_inverse=True)
    left = {tuple(v): i for i, v in enumerate(boxes.tolist())}
    group = np.zeros(len(boxes), int)
    groups = 0
    while left:
        start, i = left.popitem()
        group[i], todo = groups, [start]
        while todo:
            x, y, z = todo.pop()
            for near in [(x + i, y + j, z + k) for i in (-1, 0, 1) for j in (-1, 0, 1) for k in (-1, 0, 1)]:
                if near in left:
                    group[left.pop(near)] = groups
                    todo.append(near)
        groups += 1
    points = (at - part.move) @ part.turn + part.offset
    # a normal turns with the points, whatever the scale or mirror in between
    ways = normals @ np.linalg.inv(part.turn).T
    if frame is not None:
        points, ways = (points + frame[0]) @ frame[1], ways @ frame[1]
    out = []
    of = group[which.ravel()]
    for g in range(groups):
        mine = of == g
        way = ways[mine].sum(0)
        way = way / max(np.linalg.norm(way), 1e-12)
        area = float((CELL ** 2 / np.abs(normals[mine][:, 2])).sum()) / 100
        if area >= 0.05:      # less is the grid's own noise
            out.append(Touch(part.name, area, tuple(round(float(v), 2) + 0.0 for v in way),
                             tuple(round(float(v), 1) + 0.0 for v in points[mine].min(0)),
                             tuple(round(float(v), 1) + 0.0 for v in points[mine].max(0)), index))
    return out


def stood_on(touch: Touch, parts: list[Solid], frames: dict[str, tuple[np.ndarray, np.ndarray]]) -> Doubt:
    """Support that stands on a part, as a thing worth checking."""
    k = touch.index
    at, frame = (np.array(touch.lo) + touch.hi) / 2, frames.get(parts[k].source)
    if frame is not None:
        at = at @ np.linalg.inv(frame[1]) - frame[0]
    at = (at - parts[k].offset) @ np.linalg.inv(parts[k].turn) + parts[k].move
    at = at - np.concatenate([p.tris for p in parts]).min((0, 1))
    return Doubt("support", f"support stands on the part, {touch.cm2:.1f} cm² near z {at[2]:.0f} mm: if that face mates with "
                            "another part, the fit may suffer", k, tuple(round(float(v), 2) for v in at))


def standing(plate: str, there: dict[tuple[str, int], tuple[dict[str, str], list[Solid]]]
             ) -> list[tuple[dict[str, str], dict[str, str], list[Solid]]]:
    """The objects of one plate (its body in model_settings) that print, in the plate's order: the ids the plate has
    them by, their own settings and their parts. `there` is from `solids`."""
    out = []
    for body in re.findall(r"<model_instance>(.*?)</model_instance>", plate, re.S):
        ids = metadata(body)
        own, parts = there.get((ids.get("object_id"), int(ids.get("instance_id", 0))), ({}, []))
        if own.get("printable") == "0":
            continue
        if not parts:
            print(f"warning: plate {metadata(plate).get('plater_id', '1')}: object {own.get('name', '?')} has no mesh to "
                  "check", file=sys.stderr)
            continue
        out.append((ids, own, parts))
    return out


def made(z: zipfile.ZipFile, plate: str, there: dict[tuple[str, int], tuple[dict[str, str], list[Solid]]], cfg: dict,
         machine: dict, frames: dict[str, tuple[np.ndarray, np.ndarray]]) -> list[Made]:
    """The objects of one plate (its body in model_settings) as they print, or, before a slice, what may lift them."""
    index = metadata(plate).get("plater_id", "1")
    gcode = f"Metadata/plate_{index}.gcode"
    traces = None
    if gcode in z.namelist():
        with z.open(gcode) as f:
            traces = traced(io.TextIOWrapper(f, "utf-8", "replace"))
    first = lambda v: v[0] if isinstance(v, list) else v  # noqa: E731
    layer_one = float(first(cfg.get("initial_layer_print_height", 0.2)))
    kinds = cfg.get("filament_type") or []
    grams = [math.pi / 4 * float(d) ** 2 * float(g) / 1000
             for d, g in zip(cfg.get("filament_diameter") or [], cfg.get("filament_density") or [])]
    bed = np.ptp([[float(v) for v in corner.split("x")] for corner in machine["printable_area"]], axis=0) \
        if machine.get("printable_area") else np.array([256.0, 256.0])
    open_printer = machine.get("printer_structure") == "i3" or machine.get("printer_model") in OPEN_PRINTERS
    out = []
    for ids, own, parts in standing(plate, there):
        name = own.get("name", "?")
        tris = np.concatenate([p.tris for p in parts])
        trace = (traces or {}).get(ids.get("identify_id"))
        setting = lambda k, default: first(own.get(k, cfg.get(k, default)))  # noqa: E731
        kind, width = setting("brim_type", "auto_brim"), float(setting("brim_width", 0) or 0)
        how = f"brim {kind} {width:g} mm"
        if kind in ("no_brim", "inner_only"):
            width = 0.0
            how = f"brim {kind}"
        elif kind in ("auto_brim", "brim_ears"):
            # the studio's own width, or ears where they were painted: what the slice has
            width = 0.0
            how = f"brim {kind}, not sliced"
            if trace:
                sides = [a - b for a, b in zip(trace.foot[:2], trace.brim[:2])] + \
                        [b - a for a, b in zip(trace.foot[2:], trace.brim[2:])]
                width = float(max(math.ceil(max(sides)), 0)) if trace.brim[0] < math.inf else 0.0
                how = f"brim {kind}, which gives it {f'{width:g} mm' if width else 'none'}"
        # on a raft the part does not stand on the bed
        raft = int(setting("raft_layers", 0) or 0) > 0
        risks = [] if raft else adhesion(name, tris, layer_one,
                                         [kinds[p.filament - 1] for p in parts if p.filament <= len(kinds)], width,
                                         how, open_printer)
        weights = {n: mm * grams[n - 1] for n, mm in sorted(trace.fed.items())} if trace else {}
        support = {n: mm * grams[n - 1] for n, mm in sorted(trace.support.items())} if trace else {}
        on_bed, on_part, under = 0.0, [], []
        if trace and trace.lines:
            lines = np.array(trace.lines)
            # the project sets its plates side by side, a fifth of a bed apart; the G-code knows only its own
            middle = tris[:, :, :2].reshape(-1, 2)
            away = (middle.min(0) + middle.max(0) - trace.walls[:2] - trace.walls[2:]) / 2
            lines[:, :4] += np.tile(np.round(away / (1.2 * bed)) * 1.2 * bed, 2)
            layer = float(setting("layer_height", 0.2))
            floor = float(tris[:, :, 2].min())
            if raft:      # the G-code has the part on it, the project on the bed
                lift = trace.low - layer
                lines[:, 4] -= lift
                floor -= lift
            on_bed, on_part, under = touched(parts, lines, floor + layer_one + layer / 2, max(layer, trace.thick),
                                             float(setting("support_top_z_distance", 0.2)),
                                             float(setting("support_bottom_z_distance", 0.2)), frames)
        nozzle = float(first(cfg.get("nozzle_diameter") or machine.get("nozzle_diameter") or 0.4))
        own_grams = sum(weights.values()) - sum(support.values())
        doubts = doubted([p.tris for p in parts], nozzle, sum(support.values()) / own_grams if own_grams > 0 else 0.0)
        if on_part:
            doubts.append(stood_on(on_part[0], parts, frames))
        out.append(Made(name, weights, support, trace.seconds if trace else 0.0, on_bed, on_part, under, risks, doubts))
    return out


def plates_made(z: zipfile.ZipFile, cfg: dict, machine: dict,
                frames: dict[str, tuple[np.ndarray, np.ndarray]] | None = None) -> dict[str, list[Made]]:
    """Every plate's objects as they print, by the plate's number."""
    there = solids(z)
    ms = z.read("Metadata/model_settings.config").decode()
    return {metadata(plate).get("plater_id", "1"): made(z, plate, there, cfg, machine, frames or {})
            for plate in re.findall(r"<plate>(.*?)</plate>", ms, re.S)}


def read_slice(path: Path, studio: Studio,
               frames: dict[str, tuple[np.ndarray, np.ndarray]] | None = None) -> list[tuple[Sliced, str, list[str]]]:
    """The plates of a sliced .3mf, each with its body in slice_info and its filaments on an extruder not made for
    them. `frames` (from `drawn`) tells its parts in their STLs' coordinates."""
    with zipfile.ZipFile(path) as z:
        info = z.read("Metadata/slice_info.config").decode()
        cfg = json.loads(z.read("Metadata/project_settings.config"))
        names = {i: unescape(name, {"&quot;": '"'}) for i, name in re.findall(
            r'<metadata key="plater_id" value="(\d+)"/>\s*<metadata key="plater_name" value="([^"]*)"/>',
            z.read("Metadata/model_settings.config").decode())}
        printer = cfg.get("printer_settings_id")
        machine = flattened(studio, "machine", printer) if printer in presets(studio, "machine") else {}
        parts = plates_made(z, cfg, machine, frames)
    known = presets(studio, "filament")
    filaments = [flattened(studio, "filament", f) if f in known else {} for f in cfg.get("filament_settings_id") or []]
    out = []
    for body in re.findall(r"<plate>(.*?)</plate>", info, re.S):
        own = metadata(body)
        metres = {int(i): float(m) for i, m in re.findall(r'<filament id="(\d+)"[^>]*used_m="([\d.]+)"', body)}
        weights = {int(i): float(g) for i, g in re.findall(r'<filament id="(\d+)"[^>]*used_g="([\d.]+)"', body)}
        index = own["index"]
        out.append((Sliced(names.get(index, index), int(own.get("prediction") or 0) / 60.0,
                           float(own.get("weight") or 0), metres, filament_nozzles(body), weights,
                           parts.get(index, [])), body, misplaced(body, machine, filaments)))
    return out


def sliced(path: Path, studio: Studio,
           frames: dict[str, tuple[np.ndarray, np.ndarray]] | None = None) -> list[Sliced]:
    """The project at `path` sliced as it stands, every plate: its time, weight and filament, and its objects. A
    plate the studio cannot slice stops here with its reasons; a filament on an extruder not made for it is warned
    of. `frames` as in `read_slice`."""
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        done = run(studio, ["--slice", "0", "--export-3mf", "sliced.3mf", "--outputdir", tmp,
                            str(path.resolve())], work)
        if done.returncode != 0 or not (work / "sliced.3mf").is_file():
            why = [ln for ln in (done.stdout + done.stderr).splitlines()
                   if "can't be printed" in ln or "Object:" in ln or "error" in ln.lower()]
            raise SystemExit(f"{path.name} does not slice ({done.returncode}):\n  " + "\n  ".join(why[-8:]))
        plates = read_slice(work / "sliced.3mf", studio, frames)
    for _, _, wrong in plates:
        for what in wrong:
            print(f"warning: {path.name}: {what} - give every filament its `nozzle`", file=sys.stderr)
    return [plate for plate, _, _ in plates]


def counted(lines: Iterable[str]) -> list[str]:
    """Each line once, with how many times it came."""
    return [f"{n} x {line}" if n > 1 else line for line, n in Counter(lines).items()]


def worth_checking(parts: list[Made], whose: Callable[[Made, Doubt], object] | None = None) -> list[tuple[Made, Doubt, int]]:
    """A plate's doubts, each with its object: copies tell theirs once, with how many they are. `whose` tells the
    part one is on; without it, parts of one name are told apart by what is said of them, but for the area support covers,
    which the slice makes a little different on each copy."""
    whose = whose or (lambda made, doubt: (doubt.part, doubt.text.split(" cm²")[-1] if doubt.kind == "support" else doubt.text))
    out: dict[tuple, list] = {}
    for made in parts:
        for doubt in made.doubts:
            out.setdefault((made.name, whose(made, doubt), doubt.kind), [made, doubt, 0])[2] += 1
    return [tuple(row) for row in out.values()]


#: what a report says of its `?` lines
QUICK = "is worth checking: a quick look, not a check"


def doubt_lines(parts: list[Made]) -> list[str]:
    """What is worth checking on a plate, a line each."""
    return [f"{f'{times} x ' if times > 1 else ''}{made.name}: {doubt.text}" for made, doubt, times in worth_checking(parts)]


def support_lines(made: Made, most: int = 4) -> list[str]:
    """What an object's support weighs, where it stands and what it touches: none for an object without."""
    if not made.support:
        return []

    def told(touch: Touch) -> str:
        way = next((f"{'-' if v < 0 else '+'}{axis}" for axis, v in zip("xyz", touch.faces) if abs(v) > 0.98),
                   "(" + ", ".join(f"{v:g}" for v in touch.faces) + ")")
        box = ", ".join(f"{axis} {a:g} to {b:g}" for axis, a, b in zip("xyz", touch.lo, touch.hi))
        return f"{touch.cm2:.1f} cm²{f' of {touch.part}' if touch.part != made.name else ''} facing {way} at {box}"

    def listed(touches: list[Touch]) -> list[str]:
        more = touches[most:]
        return [told(t) for t in touches[:most]] + \
            ([f"{len(more)} smaller, {sum(t.cm2 for t in more):.1f} cm²"] if more else [])

    stands = ([f"the bed ({made.on_bed:.1f} cm²)"] if made.on_bed else []) + (["the part"] if made.on_part else [])
    out = [f"{made.name}: support {sum(made.support.values()):.1f} g, stands on {' and '.join(stands) or 'neither found'}"]
    out += [f"  stands on {line}" for line in listed(made.on_part)]
    out += [f"  holds up {line}" for line in listed(made.under)]
    return out


def reach(machine: dict, nozzle: str | int = "") -> tuple[float, float, float]:
    """The width, depth and height a printer prints in, mm: of the extruder `nozzle` (Filament.nozzle) names, or
    the smallest of any of its extruders."""
    areas = [a.split(",") for a in machine.get("extruder_printable_area") or []] or [machine["printable_area"]]
    sides = [np.ptp([[float(v) for v in corner.split("x")] for corner in area], axis=0) for area in areas]
    heights = machine.get("extruder_printable_height") or [machine["printable_height"]]
    on = dict(enumerate(numbered_nozzles(nozzle_kinds(machine)))) | NOZZLES
    if 0 < on.get(nozzle, 0) <= min(len(sides), len(heights)):
        sides, heights = [sides[on[nozzle] - 1]], [heights[on[nozzle] - 1]]
    return (*(float(v) for v in np.min(sides, axis=0)), min(float(h) for h in heights))


def stance(part: Part) -> tuple[np.ndarray, float]:
    """A part's size as it stands on the bed, mm, and the area that touches the bed, mm2."""
    tris = laid(part)
    pts = tris.reshape(-1, 3)
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    low = tris[:, :, 2].max(1) < pts[:, 2].min() + 0.05
    return np.ptp(pts, axis=0), float(np.linalg.norm(n[low], axis=1).sum() / 2)


def fit_test(items: Iterable[Item], names: Iterable[str], filament: int = 1, group: str = "fit test") -> list[Item]:
    """One copy of each named part in one filament, as a group of its own: the small parts that prove the bearings,
    pins, screws and inserts before the rest is printed. Put them before the items they come from, or build them as
    a project of their own; what they show goes into `plan` as `holes` and `outlines`."""
    known = {i.part.label: i.part for i in items}
    names = list(names)
    if unknown := [n for n in names if n not in known]:
        raise SystemExit(f"fit test: no part called {', '.join(unknown)}")
    return [Item(replace(known[n], filament=filament), group=group) for n in names]


def plan(items: Iterable[Item], filaments: list[Filament], studio: Studio, *, process: dict[str, str] | None = None,
         base_process: str = "", printer: str = Project.printer, bed_type: str = Project.bed_type,
         holes: dict[str, float] | None = None, outlines: dict[str, float] | None = None, fill: float = 0.42,
         margin: float = 8.0, alone: float = 120.0, slender: float = SLENDER) -> Project:
    """The project that prints every item in its count, on plates of one group and one filament each.

    A plate is filled, the tallest parts first, until the rectangles round its parts, each `margin` mm larger, take
    the share `fill` of the bed: a failed plate then loses less, and the studio's arranger finds room. A part taller
    than `alone` mm gets a plate of its own, since the arranger does not see how far its support spreads. One taller
    than `slender` times the side of a square as large as what touches the bed gets a brim (BRIM), unless the part or
    `process` sets a `brim_type`; a width or gap they set is kept.

    `holes` and `outlines` are what a fit test showed, in mm by part name, for every copy of the part: how far to
    move the walls of its upright holes outward, and its outline outward; below zero the other way. A name
    that is none of the items' is warned of, so projects of one build can share the tables.
    """
    items = list(items)
    holes, outlines = holes or {}, outlines or {}
    parts: dict[str, Part] = {}
    for i in items:
        p = i.part
        if i.count < 1:
            raise SystemExit(f"{p.label}: a count of {i.count}")
        if not 1 <= p.filament <= len(filaments):
            raise SystemExit(f"{p.label}: filament {p.filament}, but the project has {len(filaments)}")
        if p.together or p.at is not None:
            raise SystemExit(f"{p.label}: plan() places loose parts; put one with `together` or `at` on a Plate by hand")
        same = parts.setdefault(p.label, p)
        if (same.stl, same.down, same.turn) != (p.stl, p.down, p.turn):
            raise SystemExit(f"two parts are called {p.label}: name them apart")
    if unknown := sorted((holes.keys() | outlines.keys()) - parts.keys()):
        print(f"warning: holes or outlines for no part here: {', '.join(unknown)}", file=sys.stderr)
    machine = machine_of(studio, printer)
    process = process or {}
    stances = {name: stance(p) for name, p in parts.items()}

    def settled(p: Part) -> Part:
        size, floor = stances[p.label]
        params = dict(p.params)
        if "brim_type" not in process | params and size[2] > slender * math.sqrt(max(floor, 1.0)):
            params = {k: v for k, v in BRIM.items() if k not in process} | params
        for key, moves in (("xy_hole_compensation", holes), ("xy_contour_compensation", outlines)):
            if p.label in moves:
                params[key] = f"{moves[p.label]:g}"
        return replace(p, params=params)

    groups: dict[tuple[str, int], list[Part]] = {}
    for i in items:
        groups.setdefault((i.group, i.part.filament), []).extend([settled(i.part)] * i.count)
    plates = []
    for (group, filament), members in groups.items():
        width, depth, height = reach(machine, filaments[filament - 1].nozzle)
        room = fill * width * depth
        filled: list[tuple[float, list[Part]]] = []
        for p in sorted(members, key=lambda p: -stances[p.label][0][2]):
            x, y, z = stances[p.label][0]
            if z > height or min(x, y) > min(width, depth) or max(x, y) > max(width, depth):
                raise SystemExit(f"{p.label} is {x:.1f} x {y:.1f} x {z:.1f} mm; {printer} prints "
                                 f"{width:g} x {depth:g} x {height:g}")
            area = room if z > alone else (x + margin) * (y + margin)
            for k, (taken, on) in enumerate(filled):
                if taken + area <= room:
                    filled[k] = (taken + area, [*on, p])
                    break
            else:
                filled.append((area, [p]))
        material = filaments[filament - 1].profile.split(" @")[0]
        for _, on in filled:
            plates.append(Plate(" ".join(filter(None, [str(len(plates) + 1), group, f"f{filament}", material])), on))
    return Project(plates, filaments, process, base_process, printer, bed_type)


def stock(*built: tuple[Project, list[Sliced]], start: float = 2.0, spare: float = 1.25,
          spool: float = 1000.0) -> list[Stock]:
    """The spools to buy for projects and their slices, filament by filament.

    `start` is the grams a plate loses to loading and its first purge, which the studio's weight leaves out (an
    estimate). `spare` multiplies the whole for prints that fail or are made again. `spool` is a spool's grams.
    """
    grams: Counter = Counter()
    plates: Counter = Counter()
    for project, slices in built:
        for s in slices:
            for number, g in s.weights.items():
                f = project.filaments[number - 1]
                f = Filament(f.profile.split(" @")[0], f.colour.upper())
                grams[f] += g
                plates[f] += 1
    out = []
    for f, g in grams.items():
        used = g + start * plates[f]
        out.append(Stock(f, plates[f], g, used, used * spare, math.ceil(used * spare / spool)))
    return out


def report_stock(stocks: list[Stock]) -> None:
    """The lines that say what to buy."""
    for s in stocks:
        print(f"{s.filament.profile} {s.filament.colour}: {s.plates} plate(s), {s.sliced:.0f} g sliced, {s.used:.0f} g "
              f"with starts, {s.buy:.0f} g with spare: {s.spools} spool(s)")
    print(f"to buy: {sum(s.spools for s in stocks)} spool(s)")


def cost(*built: tuple[Project, list[Sliced]], spool_price: float | dict[str, float] | None = None,
         spool: float = 1000.0, watts: float | None = None, kwh_price: float | None = None,
         hour_price: float | None = None, failure: float = 0.0, margin: float = 0.0, start: float = 2.0) -> list[Cost]:
    """What each plate of projects costs, and each part on it, from their slices. What is not given is left out.

    `spool_price` is a spool's, of `spool` grams: one for every filament, or by material ("Bambu PLA Basic"); a
    material without one is named in `unpriced`. `watts` is the printer's mean draw while it prints, `kwh_price`
    the electricity's, `hour_price` the machine's for an hour of printing. `failure` is the share of the work
    expected to be thrown away, added to the cost; `margin` the share added on top of both (0.3: 30 % more).
    `start` is the grams a plate loses to loading each filament, as in `stock`: leave out `stock`'s `spare` here,
    `failure` stands for it.

    A part pays for its own filament with its support and brim, and shares what belongs to no part: the starts, the
    purge and the prime tower of a filament by the grams it has of it, or by time where no part has any; the plate's time by the time of its own
    moves.
    """
    if (watts is None) != (kwh_price is None):
        raise SystemExit("electricity takes both `watts` and `kwh_price`")
    prices = spool_price.values() if isinstance(spool_price, dict) else [spool_price]
    if spool <= 0 or any((v or 0) < 0 for v in (*prices, watts, kwh_price, hour_price, failure, margin, start)):
        raise SystemExit("a cost takes a spool above 0 g, and no price or share below 0")
    out = []
    for project, slices in built:
        for s in slices:
            hours = s.minutes / 60.0
            per_hour = hour_price or 0.0
            power = (watts or 0.0) / 1000.0 * (kwh_price or 0.0)

            def priced(name: str, material: float, hours: float, unpriced: Iterable[str], parts: list[Cost]) -> Cost:
                electricity, machine = hours * power, hours * per_hour
                lost = (material + electricity + machine) * failure
                return Cost(name, material, electricity, machine, lost,
                            (material + electricity + machine + lost) * margin, tuple(sorted(set(unpriced))), parts)

            spent, unpriced = {}, {}
            for number, grams in s.weights.items():
                material = project.filaments[number - 1].profile.split(" @")[0]
                price = spool_price.get(material) if isinstance(spool_price, dict) else spool_price
                if price is None:
                    unpriced[number] = material
                spent[number] = (grams + start) * (price or 0.0) / spool
            own = {n: sum(m.weights.get(n, 0.0) for m in s.parts) for n in spent}
            seconds = sum(m.seconds for m in s.parts)
            parts = []
            for m in s.parts:
                time = m.seconds / seconds if seconds else 1 / len(s.parts)
                # a filament no part has, only the tower: by time
                material = sum(price * (m.weights.get(n, 0.0) / own[n] if own[n] else time) for n, price in spent.items())
                parts.append(priced(m.name, material, hours * time, [unpriced[n] for n in m.weights if n in unpriced], []))
            out.append(priced(s.plate, sum(spent.values()), hours, unpriced.values(), parts))
    return out


def report_cost(costs: list[Cost]) -> None:
    """The lines that say what the plates and their parts cost."""
    names = {"material": "material", "electricity": "electricity", "machine": "machine", "failure": "failures",
             "margin": "margin"}
    for c in costs:
        shares = ", ".join(f"{label} {getattr(c, k):.2f}" for k, label in names.items() if getattr(c, k))
        print(f"plate {c.name}: {c.total:.2f} ({shares or 'nothing priced'})")
        same: dict[str, list[float]] = {}
        for part in c.parts:
            same.setdefault(part.name, []).append(part.total)
        for name, totals in same.items():
            each = f"{len(totals)} x {name}: {sum(totals) / len(totals):.2f} each" if len(totals) > 1 else \
                f"{name}: {totals[0]:.2f}"
            print(f"  {each}")
    print(f"total: {sum(c.total for c in costs):.2f}")
    if left := sorted({m for c in costs for m in c.unpriced}):
        print(f"no spool price, left out: {', '.join(left)}")



def printed(path: Path) -> list[tuple[str, list[tuple[str, int]]]]:
    """What a written .3mf prints: each plate's name, and the name and filament (its first part's) of every object on
    it. An object counts only where the plate, the build list and its meshes are all there."""
    with zipfile.ZipFile(path) as z:
        files = set(z.namelist())
        ms = z.read("Metadata/model_settings.config").decode()
        model = z.read("3D/3dmodel.model").decode()
    objects = {}
    for number, body in re.findall(r'<object id="(\d+)">(.*?)</object>', ms, re.S):
        # the object's own keys, then its first part's filament where that part has one: the studio's for the
        # object need not be it
        head, _, first = body.partition("<part")
        own = dict(re.findall(r'<metadata key="(\w+)" value="([^"]*)"/>', head))
        own |= re.findall(r'<metadata key="(extruder)" value="([^"]*)"/>', first.split("</part>", 1)[0])
        objects[number] = unescape(own.get("name", "?"), {"&quot;": '"'}), int(own.get("extruder", 1))
    whole = {number for number, body in re.findall(r'<object id="(\d+)"[^>]*>(.*?)</object>', model, re.S)
             if all(p.lstrip("/") in files for p in re.findall(r'<component [^>]*p:path="([^"]*)"', body))}
    placed = Counter(re.search(r'objectid="(\d+)"', item).group(1) for item in re.findall(r"<item [^>]*>", model)
                     if 'printable="0"' not in item)
    out = []
    for body in re.findall(r"<plate>(.*?)</plate>", ms, re.S):
        name = re.search(r'key="plater_name" value="([^"]*)"', body)
        there = []
        for number in re.findall(r'key="object_id" value="(\d+)"', body):
            if number in objects and number in whole and placed[number] > 0:
                placed[number] -= 1
                there.append(objects[number])
        out.append((unescape(name.group(1), {"&quot;": '"'}) if name else "", there))
    return out


def verify(path: Path, items: Iterable[Item]) -> list[str]:
    """What a written .3mf lacks or has too many of against the items it was planned from: a line a part and
    filament, none when every part is there in its count."""
    have = Counter(o for _, there in printed(path) for o in there)
    need: Counter = Counter()
    for i in items:
        need[i.part.label, i.part.filament] += i.count
    return [f"{path.name}: {name} in filament {f}: {need[name, f]} needed, {have[name, f]} there"
            for name, f in sorted(need | have) if need[name, f] != have[name, f]]


def build(project: Project, studio: Studio, out: Path) -> list[Sliced]:
    """The project written to `out`, checked, and sliced: each plate's time, weight and filament, and its parts as
    they print."""
    export(project, studio, out)
    return sliced(out, studio, drawn(project))


def report(out: Path, project: Project, plates: list[Sliced]) -> None:
    """The lines a build prints for one project, its presets as the file at `out` names them."""
    with zipfile.ZipFile(out) as z:
        cfg = json.loads(z.read("Metadata/project_settings.config"))
    changed = ", ".join(f"{k} {v}" for k, v in project.process.items()) or "nothing"
    print(f"{out.name}: {cfg['printer_settings_id']} / {cfg['print_settings_id']} + {changed} / {project.bed_type}")
    for i, (f, name) in enumerate(zip(project.filaments, cfg["filament_settings_id"]), start=1):
        print(f"  filament {i}: {name} {f.colour}{f', nozzle {f.nozzle}' if f.nozzle != '' else ''}")
    for p, plate in zip(plates, project.plates):
        used = ", ".join(f"f{i} {m:.1f} m" for i, m in sorted(p.metres.items()))
        print(f"  plate {p.plate}: {round(p.minutes) // 60} h {round(p.minutes) % 60:02d} min, {p.grams:.1f} g ({used})")
        lines = Counter()
        for part in plate.parts:
            own = ", ".join(f"{k} {v}" for k, v in part.params.items())
            lines[f"{part.label} (f{part.filament}){': ' + part.role if part.role else ''}"
                  f"{' [' + own + ']' if own else ''}"] += 1
        for line, copies in lines.items():
            print(f"    {f'{copies} x ' if copies > 1 else ''}{line}")
        for line in counted(line for made in p.parts for line in support_lines(made)):
            print(f"    {line}")
        for line in counted(risk for made in p.parts for risk in made.risks):
            print(f"  ! {line}")
        for line in doubt_lines(p.parts):
            print(f"  ? {line}")
    if any(made.doubts for p in plates for made in p.parts):
        print(f"  ? {QUICK}")
