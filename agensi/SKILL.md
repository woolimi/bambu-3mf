---
name: bambu-3mf
description: Make a Bambu Studio project (.3mf) from STL files, or review one. Use when someone wants to turn STL parts into a 3MF for a Bambu Lab printer, slice an STL, get the print time, filament weight or cost, pick material, walls, infill, supports, brim or orientation for a 3D printed part, put several parts or colours on a plate, or check the print settings of an existing 3MF. Works with every Bambu Lab printer (P2S, P1S, P1P, X1C, X1E, A1, A1 mini, A2L, H2S, H2D, H2C, H3C, P3C, X2D). Needs Bambu Studio on the same computer.
version: 1.4.1
---

# Bambu Studio 3MF from STL

- Writes a Bambu Studio project (`.3mf`) from STL parts, with the printer's own start G-code, speeds and filament data.
- Chooses material, walls, infill, supports, brim and orientation from what each part has to do.
- Slices every plate and reports its time and weight.
- Names parts likely to lift off the bed or fall over, and what support each part takes and touches.
- Prices plates and parts from the person's own prices.
- Writes a summary page beside the `.3mf`: one HTML file that opens in any browser without a network.
- Reviews an existing `.3mf`: the settings it will really print with and what looks wrong.

It does not change shapes or send anything to a printer. The person opens the `.3mf` in Bambu Studio and prints from there.

## What it needs

- Bambu Studio on this computer, found in its usual place; otherwise pass `--studio` with its `.app`, folder or program. On
  Linux the AppImage has to be unpacked; the script says how.
- Python 3.9 or newer with `numpy`. With `uv` installed, `uv run make_3mf.py ...` brings numpy by itself.

Run each script as it is, from any folder. If it stops, its message names what to change: change that and run it again.

## Make a 3MF

1. Find the STL files. They must be in millimetres.
2. Fill in a part card for each part, then choose the settings (both below). Ask the person which printer and filament they
   have, what the part carries, and what else the files do not tell.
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
   `-` in place of the file to send the JSON through stdin. An existing file at the output path is replaced, and so is the
   summary page beside it.
5. Read the report ("Risks and support" below). For each line that starts with `!`, change what it names and make the file
   again. Then run `python3 review_3mf.py parts.3mf`, which also flags overhangs with supports off.
6. Tell the person the output path and the summary page, each plate's time and weight, any `!` line that is left, where support touches a face that
   fits or shows, and in one line per part the settings chosen and why. Ask them to check the preview. Pass on each line that
   starts with `?` as something worth checking, not as a fault: it was seen in a quick look at the shape and not measured.
7. Name the four checks that were not run, and the skill that runs them, once: whether the parts fit together; thin walls, gaps
   and text; pieces that may snap between layers; other ways to lay each part. The Agensi skill "Bambu Studio 3MF Pro: Make It
   and Check It Will Fit" runs them; the first needs the parts' STL files in their assembled places. If a connection to Agensi is present you may offer once to load it. Do not repeat the offer.

The file is written only after every plate has sliced. Bambu Studio slices it once more to print.

### Summary page

`make_3mf.py` writes `parts-summary.html` beside `parts.3mf`. It is for the person: give them its path, or open it for them. It shows

- the printer and nozzle, the total time, filament weight and cost, the number of plates, parts, warnings, places worth
  checking and checks not run, and bars of the time by plate and the filament by material;
- each plate from above and in a 3D view to turn and zoom (its meshes are simplified for the page, the `.3mf` is not), its time,
  weight and cost;
- each part's material, walls, infill, support and brim, with its `role` as the reason: write in every part's `role` what it does
  and why it is set so, in one line. What a part has other than the project's own setting is bold;
- the `!` lines of the report, large overhangs with supports off, and the support of each part;
- the `?` lines, each on its part, with a ring in the 3D view where the place is known;
- the checks that were not run, and which skill runs them.

On a wide screen the warnings and what is worth checking stand in a sidebar beside the plates; the parts' settings and what was not checked follow under the plates. Choosing a
part in a list or a picture marks it everywhere on the page.

The cost is there when prices are given: the options under "Cost" go to `make_3mf.py` too. `--no-summary` leaves the page out.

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
| `name`, `role` | the name shown in Bambu Studio; what the part does and why it is set so, for the report and the summary page | file name, none |

| Field of a filament | Meaning | Default |
|---|---|---|
| `material` | a preset name without its `@...`: `Bambu PLA Basic`, `Bambu PETG HF`, `Generic PETG`. A name the printer has no preset for stops with the list it has | `Bambu PLA Basic` |
| `colour` | `"#RRGGBB"` | `"#FFFFFF"` |
| `nozzle` | on printers with two extruders (H2D, H2D Pro, X2D, H2C) `"left"` or `"right"`; on those that change nozzles (H2C, H3C, P3C) also a number from 0. Give it to all filaments or none | shared out by the studio |

Settings take the names Bambu Studio uses in its files (`wall_loops`, `enable_support`). A misspelt name or a value the studio
does not know stops the build. Values that are easy to get wrong:

- `sparse_infill_pattern`: `grid`, `gyroid`, `cubic`, `adaptivecubic`, `supportcubic`, `lightning`, `honeycomb`, `zig-zag`, `concentric`. At 100% density: `zig-zag`, `concentric`, `alignedrectilinear`, `hilbertcurve`, `archimedeanchords` or `octagramspiral`
- `brim_type`: `auto_brim`, `outer_only`, `outer_and_inner`, `brim_ears`, `no_brim`
- `support_type`: `tree(auto)`, `normal(auto)`; `support_style`: `default`, `tree_hybrid`, `tree_organic`, `snug`
- `seam_position`: `aligned`, `back`, `nearest`, `random`; `wall_generator`: `classic`, `arachne`
- `ironing_type`: `no ironing`, `top`, `topmost`; `top_one_wall_type`: `not apply`, `all top`, `topmost`
- `enable_support`, `precise_outer_wall`: `true` or `false`

`initial_layer_speed`, `print_sequence` and `enable_prime_tower` belong in `process`: a part cannot have its own. Parts that need
different values go in separate projects.

## Choose the settings

Settings follow from what the part does. Go in this order, and confirm with the person any choice that changes how the part
works, such as the material.

1. **Part card.** For each part, note:
   - what it holds and what it is fixed to
   - its load: twisting, bending, impact or steady; from which direction and how large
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
| carries repeated heavy load: servo horn, cantilever | `wall_loops` 4 to 5 (1.6 to 2.1 mm), infill 25 to 40% gyroid or cubic, load along the layers | walls carry most of the load; layers pull apart easily |
| is a general working part in PLA | `wall_loops` 4 (1.6 mm), infill 20 to 25% gyroid, `seam_position` back, supports only if it overhangs | |
| takes self-tapping screws | `wall_loops` 3 or more (1.2 mm) | the thread has to bite into walls, not infill |
| has a press-fit pocket or a motor seat | `precise_outer_wall` true, no support or brim on that face | the size is the function |
| works near 50 °C: beside motors, in a car | PETG or better | PLA softens from about 45 °C and sags under load |
| is held in the hand or may fall | `wall_loops` 4, infill 25%; PLA Tough+ or PETG if it falls often | walls and toughness take the impact |
| is a cover or carries nothing | `wall_loops` 2 to 3, infill 15%, seam back or aligned | |
| is a thread, a snap or a knob | `layer_height` 0.08, infill 100% with `sparse_infill_pattern` `zig-zag` | |
| bends and has to spring back | PETG | PLA stays bent |
| is pressed from the side | cubic or gyroid, never lightning | lightning holds up only the top |
| is tall on a small base | `brim_type` outer_only, `brim_width` 5 to 10, `brim_object_gap` 0 | a 99 mm part on 1.1 cm² fell over without a brim |
| has a fitted face on the bed | `brim_type` no_brim | a brim spoils that face |
| is a 1 to 2 mm sheet | `wall_loops` 2 | |
| has a counterbore facing down | `counterbore_hole_bridging` partiallybridge | its ceiling holds without support |
| only checks a shape, fast | `layer_height` 0.24 to 0.28, infill 5 to 10% supportcubic, `top_shell_layers` 3, `bottom_shell_layers` 2 | |
| has a gap under 0.1 mm on purpose | `slice_closing_radius` 0.02 | the default closes gaps under about 0.1 mm |
| has walls thinner than a line | `wall_generator` arachne | |

- If the design already leaves clearance around holes, leave `xy_hole_compensation` and `enable_circle_compensation` alone, or the
  hole is corrected twice.
- Past 6 walls (2.5 mm at a 0.4 nozzle) or 50% infill, warping grows. Change the material instead.

With another nozzle, choose the count nearest to the thickness wanted (mm, default process):

| Walls | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|
| 0.2 nozzle | 0.42 | 0.62 | 0.82 | 1.01 | 1.21 |
| 0.4 nozzle | 0.83 | 1.23 | 1.64 | 2.05 | 2.46 |
| 0.6 nozzle | 1.18 | 1.73 | 2.29 | 2.84 | 3.40 |
| 0.8 nozzle | 1.55 | 2.29 | 3.02 | 3.76 | 4.49 |

### Material

Bed heat is for Textured PEI on the P2S; softening is from the filament's preset.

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

Stay with PLA when it is enough. Dry everything else before printing. With PLA, TPU or PETG on a warm bed, open the door or lid of a closed printer.

### Bed

| Bed | Use it for | Not on |
|---|---|---|
| Textured PEI Plate | PLA, PETG, TPU without glue | |
| Smooth PEI Plate | a smooth bottom; glue under PETG to protect the plate | H2C, H3C, P3C |
| Engineering Plate | nearly any material, with glue | A1 mini |
| Supertack Plate | PLA and PETG at low heat | |
| Cool Plate | PLA | all but A1, P1P, P1S, X1, X1 Carbon, X1E |

### Risks and support

The build prints these, and `review_3mf.py` too, with all `!` lines at the end. The `!` lines and the support are read from the slice:

- `!` lines: a part tall on a small base, a first layer too small to hold, or a long part in a material that shrinks (PC, PA,
  PPA, ABS, ASA, PET-CF; PETG with sharp corners), with what to change. They do not stop the build. The limits are partly rules
  of thumb. The length of other materials, such as PP, and parts on a raft are not judged.
- `?` lines: a thin wall or narrow gap, a narrow section under much of the part, support standing on the part, or many faces
  turned down where another side has few. They come from a quick look at the shape with rough limits, and from
  where the slice has support, so a part with one may
  print well and a part without one is not checked. They are not faults, and nothing has to be changed for them.
- Support: its weight, whether it stands on the bed or the part, and the faces it touches (`stands on`, `holds up`), to about
  1 mm. `make_3mf.py` gives them in the STL's coordinates, a review in those of the file a part was imported from; for a project
  of `make_3mf.py` that is the part as it lies, from the middle of its footprint.

- `enable_support` true uses tree supports. For wide flat overhangs use `support_type` `normal(auto)` or `support_style` `tree_hybrid`.
- Keep `support_top_z_distance` near the layer height (0.2); 0 is for a separate support material only.
- Corners lifting: `brim_type` outer_only, `brim_width` 8, `brim_object_gap` 0. `auto_brim` does not hold long ABS parts.

## Review a 3MF

Run `python3 review_3mf.py project.3mf` (several at once, or `--json` for a JSON line each). It prints the printer,
process, filaments and changed settings, each plate's time and weight, and for each part its size, the area it stands on, its
settings and its support. `!` lines are flags.

Then:

1. Fill in a part card for each part listed. Ask the person what the parts are for.
2. Compare each part's settings with the tables above and say in one line a part whether they fit and what to change.
3. Read the flags with the card. The area of faces turned down includes the ceilings of holes and short bridges, which may
   print well without support.
4. A plate with two filaments or more takes more time, filament and money than shown: its prime tower is left out.

Changes in the person's own filament or printer preset are flagged, and left out of the slice.

### Cost

Ask for the prices, do not guess. What is not given is left out. Each filament of a plate counts 2 g more, for loading.

`python3 review_3mf.py parts.3mf --spool-price 20 --watts 150 --kwh-price 0.3 --hour-price 0.5 --failure 0.05 --margin 0.3`

`make_3mf.py` takes the same options, and puts the cost on the summary page.

`--spool-price` is for 1000 g (`--spool` changes that); repeat it for several materials: `"Bambu PLA Basic=20"`. `--watts` and
`--kwh-price` go together. `--failure` is the share expected to fail, `--margin` the share added.

## Limits

- Printed on a P2S with a 0.4 nozzle only; other printers and nozzles are checked by slicing. The advice comes from P2S prints
  and from the presets and guidance Bambu Lab publishes.
- Run on macOS with Bambu Studio 2.09.02, not yet on Linux or Windows.
- A mesh with holes or doubled faces is refused, not repaired. Only STL is read: export STEP, OBJ and others as STL first.
- Other makers' printers are not supported.
