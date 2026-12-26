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
"""
from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from collections import Counter
from collections.abc import Iterable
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


def laid(part: Part) -> np.ndarray:
    """The part's triangles turned onto its printing face and about the vertical, with the triangles of no area
    dropped: two corners on one float32 point, which the studio drops on import."""
    tris = read_tris(part.stl)
    rot = np.eye(3) if part.down is None else rot_to(np.asarray(part.down, float), DOWN)
    t = np.radians(part.turn)
    yaw = np.array([[np.cos(t), -np.sin(t), 0.0], [np.sin(t), np.cos(t), 0.0], [0.0, 0.0, 1.0]])
    tris = tris @ (yaw @ rot).T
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


def assemble(project: Project, work: Path) -> tuple[list[dict], dict[str, tuple[Part, int]]]:
    """The command line's assemble list, the laid STLs written beside it, and each file's part and triangle count."""
    plates, sent = [], {}
    for i, plate in enumerate(project.plates, start=1):
        laid_parts = [(p, laid(p)) for p in plate.parts]
        # an object's footprint middle at its STL origin, its floor at zero: the studio puts the origin at `at`,
        # and slices an object where it sits, not set down
        lo: dict[int, np.ndarray] = {}
        hi: dict[int, np.ndarray] = {}
        for j, (p, tris) in enumerate(laid_parts):
            key = p.together or -1 - j
            pts = tris.reshape(-1, 3)
            lo[key] = np.minimum(lo.get(key, np.inf), pts.min(0))
            hi[key] = np.maximum(hi.get(key, -np.inf), pts.max(0))
        objects = []
        for j, (p, tris) in enumerate(laid_parts):
            key = p.together or -1 - j
            tris -= [(lo[key][0] + hi[key][0]) / 2, (lo[key][1] + hi[key][1]) / 2, lo[key][2]]
            path = work / f"p{i}_{j + 1}.stl"
            write_tris(tris, path)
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


def sliced(path: Path, studio: Studio) -> list[Sliced]:
    """The project at `path` sliced as it stands, every plate: its time, weight and filament. A plate the studio
    cannot slice stops here with its reasons; a filament on an extruder not made for it is warned of."""
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        done = run(studio, ["--slice", "0", "--export-3mf", "sliced.3mf", "--outputdir", tmp,
                            str(path.resolve())], work)
        if done.returncode != 0 or not (work / "sliced.3mf").is_file():
            why = [ln for ln in (done.stdout + done.stderr).splitlines()
                   if "can't be printed" in ln or "Object:" in ln or "error" in ln.lower()]
            raise SystemExit(f"{path.name} does not slice ({done.returncode}):\n  " + "\n  ".join(why[-8:]))
        with zipfile.ZipFile(work / "sliced.3mf") as z:
            info = z.read("Metadata/slice_info.config").decode()
            cfg = json.loads(z.read("Metadata/project_settings.config"))
            names = {i: unescape(name, {"&quot;": '"'}) for i, name in re.findall(
                r'<metadata key="plater_id" value="(\d+)"/>\s*<metadata key="plater_name" value="([^"]*)"/>',
                z.read("Metadata/model_settings.config").decode())}
    printer = cfg.get("printer_settings_id")
    machine = flattened(studio, "machine", printer) if printer in presets(studio, "machine") else {}
    known = presets(studio, "filament")
    filaments = [flattened(studio, "filament", f) if f in known else {} for f in cfg.get("filament_settings_id") or []]
    out = []
    for body in re.findall(r"<plate>(.*?)</plate>", info, re.S):
        for what in misplaced(body, machine, filaments):
            print(f"warning: {path.name}: {what} - give every filament its `nozzle`", file=sys.stderr)
        index = re.search(r'key="index" value="(\d+)"', body).group(1)
        seconds = int(re.search(r'key="prediction" value="(\d+)"', body).group(1))
        grams = float(re.search(r'key="weight" value="([\d.]+)"', body).group(1))
        metres = {int(i): float(m) for i, m in re.findall(r'<filament id="(\d+)"[^>]*used_m="([\d.]+)"', body)}
        weights = {int(i): float(g) for i, g in re.findall(r'<filament id="(\d+)"[^>]*used_g="([\d.]+)"', body)}
        out.append(Sliced(names.get(index, index), seconds / 60.0, grams, metres, filament_nozzles(body),
                          weights))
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
         margin: float = 8.0, alone: float = 120.0, slender: float = 2.9) -> Project:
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
    """The project written to `out`, checked, and sliced: each plate's time, weight and filament."""
    export(project, studio, out)
    return sliced(out, studio)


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
