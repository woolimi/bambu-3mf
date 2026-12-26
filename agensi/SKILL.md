---
name: bambu-3mf
description: Make a Bambu Studio project (.3mf) from STL files, or review one. Use when someone wants to turn STL parts into a 3MF for a Bambu Lab printer, slice an STL, get the print time and filament weight, pick material, walls, infill, supports, brim or orientation for a 3D printed part, put several parts or colours on a plate, or check the print settings of an existing 3MF. Works with every Bambu Lab printer (P2S, P1S, P1P, X1C, X1E, A1, A1 mini, A2L, H2S, H2D, H2C, H3C, P3C, X2D). Needs Bambu Studio on the same computer.
version: 1.0.0
---

# Bambu Studio 3MF from STL

- Writes a Bambu Studio project (`.3mf`) from STL parts, with the printer's own start G-code, speeds and filament data.
- Chooses material, walls, infill, supports, brim and orientation from what each part has to do.
- Slices every plate and reports its print time, weight and filament length.
- Stops, and says what to change, when a mesh, a setting, a plate or a material would not print as asked.
- Reviews an existing `.3mf`: the settings it will really print with, what looks wrong, and its time and weight.

## When to use it

- "Make a 3MF of these STLs", "slice this STL for my A1 mini", "how long will this take and how much filament?"
- "Which filament and settings should I print this bracket with?"
- "Check the settings in this 3MF before I print it."

It does not design or change shapes, and it does not send anything to a printer. The person opens the `.3mf` in Bambu
Studio, looks at the preview and prints from there.

## What it needs

- Bambu Studio on this computer. It is found in its usual place on macOS, Linux and Windows; otherwise pass `--studio` with
  its `.app`, folder or program. On Linux the AppImage has to be unpacked; the script says how.
- Python 3.9 or newer with `numpy` (on PyPI). The script says what to install when it is missing. With `uv` installed,
  `uv run make_3mf.py ...` brings numpy by itself.

Each script is one file that needs no other. Run it as it is, from any folder. If a script stops, it prints one message
that names what to change: change that and run it again. Do not edit the script.

## Make a 3MF

1. Find the STL files. They must be in millimetres.
2. Fill in a part card for each part, then choose the settings (both below). Ask the person what you cannot tell from the
   files, above all which printer they have, what the part carries and which filament they own.
3. Write the project as JSON beside the STL files, for example `parts.json`:

   ```json
   {
     "printer": "P2S",
     "filaments": [{"material": "Bambu PLA Basic", "colour": "#FFFFFF"}],
     "process": {"wall_loops": 4, "sparse_infill_density": "20%", "sparse_infill_pattern": "gyroid"},
     "parts": [
       {"stl": "bracket.stl", "down": "-z", "role": "carries a servo, twisted by its horn"},
       {"stl": "jaw.stl", "count": 2, "down": "+x", "settings": {"brim_type": "outer_only", "brim_width": 5}}
     ]
   }
   ```

4. Run `python3 make_3mf.py parts.json --out parts.3mf`. Leave `--out` out to write `parts.3mf` beside the definition; use
   `-` in place of the file to send the JSON through stdin. An existing file at the output path is replaced.
5. Run `python3 review_3mf.py parts.3mf` on the result. It flags parts that hang over the bed with supports off, and tall
   parts on a small base. Turn the part, or change its settings, and make the file again.
6. Tell the person the output path, each plate's time and weight, and in one line per part the settings chosen and why. Ask
   them to open the file in Bambu Studio and check orientation and supports in the preview.

The file is written only after every plate has sliced. It holds the project, not G-code, so Bambu Studio slices it once more
when it is opened to print.

### Fields of the project

| Field | Meaning | Default |
|---|---|---|
| `printer` | `"P2S"`, `"A1 mini"`, `"X1C"`, with a nozzle size if it is not 0.4: `"A1 mini 0.6"` | `"P2S"` |
| `bed` | the build plate: `Textured PEI Plate`, `Smooth PEI Plate`, `Engineering Plate`, `Supertack Plate`, `Cool Plate` | `Textured PEI Plate` |
| `base_process` | the system process to start from, `"0.16mm High Quality"` | the printer's default |
| `process` | settings changed for the whole project | none |
| `filaments` | a list, see below | one white Bambu PLA Basic |
| `parts` | the parts of a single plate | |
| `plates` | in place of `parts`, for several plates: a list of `{"name", "parts", "tower"}` | |
| `tower` | corner `[x, y]` in mm of the prime tower; needed only when parts are placed with `at` and use two filaments | |

| Field of a part | Meaning | Default |
|---|---|---|
| `stl` | path of the STL, counted from the JSON file's folder | required |
| `count` | copies on the plate | 1 |
| `filament` | number of its filament in `filaments`, from 1 | 1 |
| `down` | the side of the STL that goes on the bed: `"-z"`, `"+x"` ... or a direction `[x, y, z]` | as drawn |
| `turn` | degrees about the vertical after laying; the arranger may turn it again unless `at` is given | 0 |
| `settings` | settings for this part alone | none |
| `together` | parts with the same number (from 1) become one object and keep their places, each in its own filament: two-colour parts | 0 |
| `at` | `[x, y]` in mm of the middle of its footprint; give it to every part of a plate or to none | arranged |
| `name`, `role` | the name shown in Bambu Studio; what the part does, printed in the report | file name, none |

| Field of a filament | Meaning | Default |
|---|---|---|
| `material` | a preset name without its `@...`: `Bambu PLA Basic`, `Bambu PETG HF`, `Generic PETG`. A name the printer has no preset for stops with the list it has | `Bambu PLA Basic` |
| `colour` | `"#RRGGBB"` | `"#FFFFFF"` |
| `nozzle` | on printers with two extruders (H2D, H2D Pro, X2D, H2C) `"left"` or `"right"`; on those that change nozzles (H2C, H3C, P3C) also a number from 0. Give it to all filaments or none | shared out by the studio |

Settings take the names Bambu Studio uses in its files (`wall_loops`, `enable_support`). A misspelt name or a value the studio
does not know stops the build. Values that are easy to get wrong:

- `sparse_infill_pattern`: `grid`, `gyroid`, `cubic`, `adaptivecubic`, `supportcubic`, `lightning`, `honeycomb`, `zig-zag`, `concentric`
- `brim_type`: `auto_brim`, `outer_only`, `outer_and_inner`, `brim_ears`, `no_brim`
- `support_type`: `tree(auto)`, `normal(auto)`; `support_style`: `default`, `tree_hybrid`, `tree_organic`, `snug`
- `seam_position`: `aligned`, `back`, `nearest`, `random`; `wall_generator`: `classic`, `arachne`
- `ironing_type`: `no ironing`, `top`, `topmost`; `top_one_wall_type`: `not apply`, `all top`, `topmost`
- `enable_support`, `precise_outer_wall`: `true` or `false`

`initial_layer_speed`, `print_sequence` and `enable_prime_tower` belong in `process`: a part cannot have its own. Parts that need
different values go in separate projects.

## Choose the settings

Settings follow from what the part does. The same PLA bracket needs other walls and another orientation when a servo twists it
than when a board only rests on it. Go in this order, and confirm with the person any choice that changes how the part works,
such as the material.

1. **Part card.** For each part, note:
   - what it holds and what it is fixed to
   - its load: twisting, bending, impact, or a steady load; from which direction and how large
   - what mates with it: screws into the plastic, press-fit pockets, snaps, sliding faces, faces that lie on the bed
   - where it works: heat from motors or sun, outdoors, in the hand, likely to be dropped
   - which faces show, and where a seam can hide
2. **Material**, from the load and the surroundings. Start from Bambu PLA Basic.
3. **Bed.** Textured PEI unless the bottom has to be smooth or its size matters; then Smooth PEI.
4. **Base process.** The printer's default. Finer surface: `0.16mm High Quality` or `0.12mm High Quality`. Quick prototype:
   `0.24mm Standard`. These names are for a 0.4 nozzle; a name the printer does not have stops with the list it has.
5. **`process`**: only what most parts share.
6. **A part's `settings`**: only where its card differs.
7. **Orientation and plates.** Lay the part so that its load runs along the layers and does not pull them apart. Then prefer
   less overhang and a wide base, and keep fitted faces away from supports and brim. Turn the part before turning supports
   on. One filament a plate is simplest without an AMS.

### Settings by what the part does

Apply every line that fits the card. Where two lines disagree, follow the one for load or fit. Wall counts are for a 0.4 nozzle,
with the thickness in brackets.

| The part | Settings | Why |
|---|---|---|
| carries repeated heavy load: servo horn, cantilever | `wall_loops` 4 to 5 (1.6 to 2.1 mm), infill 25 to 40% gyroid or cubic, load along the layers | walls carry most of the load; layers separate several times more easily than they break |
| is a general working part in PLA | `wall_loops` 4 (1.6 mm), infill 20 to 25% gyroid, `seam_position` back, supports only if it overhangs | used for robot arms, mounts and grippers |
| takes self-tapping screws | `wall_loops` 3 or more (1.2 mm) | the thread has to bite into walls, not infill |
| has a press-fit pocket or a motor seat | `precise_outer_wall` true, no support or brim on that face | the size is the function |
| works near 50 °C: beside motors, in a car | PETG or better | PLA softens from about 45 °C and sags under load |
| is held in the hand or may fall | `wall_loops` 4, infill 25%; PLA Tough+ or PETG if it falls often | walls and toughness take the impact |
| is a cover or carries nothing | `wall_loops` 2 to 3, infill 15%, seam back or aligned | the system defaults are enough |
| is a thread, a snap or a knob | `layer_height` 0.08, infill 100% | such parts fitted as printed |
| bends and has to spring back | PETG | PLA stays bent |
| is pressed from the side | cubic or gyroid, never lightning | lightning holds up only the top; a part pressed from the side broke |
| is tall on a small base | `brim_type` outer_only, `brim_width` 5 to 10, `brim_object_gap` 0 | a 99 mm part on 1.1 cm² fell over without a brim |
| has a fitted face on the bed | `brim_type` no_brim | a brim spoils that face |
| is a 1 to 2 mm sheet | `wall_loops` 2 | |
| has a counterbore facing down | `counterbore_hole_bridging` partiallybridge | the hole's ceiling holds without support |
| only checks a shape, fast | `layer_height` 0.24 to 0.28, infill 5 to 10% supportcubic, `top_shell_layers` 3, `bottom_shell_layers` 2 | layer height saves the most time |
| has a gap under 0.1 mm on purpose | `slice_closing_radius` 0.02 | the default closes gaps under about 0.1 mm |
| has walls thinner than a line | `wall_generator` arachne | |

- If the design already leaves clearance around holes, leave `xy_hole_compensation` and `enable_circle_compensation` alone, or the
  hole is corrected twice.
- Past 6 walls (2.5 mm at a 0.4 nozzle) or 50% infill, warping grows. Change the material instead.

The same number of walls is thicker with a larger nozzle. Choose the count nearest to the thickness wanted (mm, default process):

| Walls | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|---|
| 0.2 nozzle | 0.22 | 0.42 | 0.62 | 0.82 | 1.01 | 1.21 |
| 0.4 nozzle | 0.42 | 0.83 | 1.23 | 1.64 | 2.05 | 2.46 |
| 0.6 nozzle | 0.62 | 1.18 | 1.73 | 2.29 | 2.84 | 3.40 |
| 0.8 nozzle | 0.82 | 1.55 | 2.29 | 3.02 | 3.76 | 4.49 |

### Material

Bed heat is for Textured PEI on the P2S; softening is the temperature in the filament's own preset.

| Material | Use it for | Bed °C | Softens °C | Mind |
|---|---|---|---|---|
| Bambu PLA Basic | jigs, cases, prototypes | 55 | 45 | sags when warm, keeps a bend under long load |
| Bambu PLA Tough+ | PLA that takes knocks | 55 | 45 | |
| Bambu PLA-CF | stiff parts that hold their size | 55 | 45 | rough surface, hardened nozzle |
| Bambu PETG Basic, PETG HF | springs, clips, warmth, a car | 70 | 55 | dry it first, warps more than PLA |
| Bambu TPU 95A HF | pads, grips | 35 | 70 | slow, takes up water quickly; right nozzle on H2D and H2C |
| Bambu ASA | outdoors, heat | 100 | 85 | closed chamber, fumes |
| Bambu ABS | heat | 90 | 75 | closed chamber, fumes |
| Bambu PC | high heat and strength | 100 | 90 | closed chamber, glue |
| Bambu PA6-CF, PET-CF | stiff parts in high heat | 100 | 150 | must be dry, glue, hardened nozzle |

Stay with PLA when it is enough: the stronger the material, the stricter its heat, chamber and drying. Dry everything but PLA
before printing. With PLA, TPU or PETG on a warm bed, open the door or lid of a closed printer.

### Bed

| Bed | Use it for | Not on |
|---|---|---|
| Textured PEI Plate | PLA, PETG, TPU without glue | |
| Smooth PEI Plate | a smooth bottom; glue under PETG to protect the plate | H2C, H3C, P3C |
| Engineering Plate | nearly any material, with glue | A1 mini |
| Supertack Plate | PLA and PETG at low heat | |
| Cool Plate | PLA | all but A1, P1P, P1S, X1, X1 Carbon, X1E |

### Supports and warping

- `enable_support` true uses tree supports. For wide flat overhangs use `support_type` `normal(auto)` or `support_style` `tree_hybrid`.
- For supports of the part's own material keep `support_top_z_distance` near the layer height (0.2). 0 is for a separate support
  material only.
- Corners lifting: `brim_type` brim_ears.

## Review a 3MF

Run `python3 review_3mf.py project.3mf` (several files at once, or `--json` for one JSON line a file). It prints the printer,
process, filaments and changed settings, each plate's time and weight, and for each part its size, the area it stands on and
the settings it will print with. Lines that start with `!` are flags.

The script gives the numbers; the judgement is yours:

1. Fill in a part card for each part listed. Ask the person what the parts are for.
2. Compare each part's settings with the tables above and answer in one line a part: what it does, its settings, whether they
   fit, what to change.
3. Read the flags with the card. The area of faces turned down includes the ceilings of holes and short bridges, which may
   print well without support.
4. A plate with two filaments or more takes longer than shown, as its prime tower is left out.

Settings the person changed on their own filament or printer preset are flagged and not part of the slice.

## Limits

- Printed on a P2S with a 0.4 nozzle only. The other printers and nozzle sizes are checked by building and slicing, not by
  printing. The advice comes from P2S prints and from the presets and guidance Bambu Lab publishes.
- Run on macOS with Bambu Studio 2.09.02. On Linux and Windows the scripts look where Bambu Studio is
  installed, but they have not been run there.
- A mesh with holes or doubled faces is refused, not repaired. ASCII and binary STL are read; STEP, OBJ and others have to be
  exported as STL first.
- Third-party printers are not supported.
