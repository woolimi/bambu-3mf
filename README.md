# bambu-3mf

![Eight STL parts built into a two-plate P2S project, opened and sliced in Bambu Studio, then reviewed](docs/demo.gif)

Give Claude Code your STL parts and get Bambu Studio projects (`.3mf`) that open ready to print: the printer's real
start G-code, speeds and filament data, settings for each part chosen from what that part does, and the time and
weight of every plate. Bambu Studio's own command line writes, checks and slices each project. Left to itself, that
command line writes 500 mm/s² acceleration, filament density 0 and a Cool Plate into the file; the skill flattens the
system profiles first so it does not.

![The summary page of a three-plate robot leg: print time, filament, cost and warning counts, bars of time by plate and filament by material, two plates in 3D with places worth checking circled, and the list of warnings beside them](docs/summary-page.png)

Built for the **Bambu Lab P2S**; also builds and slices for every other printer and nozzle size Bambu Studio ships.
Name the printer and the materials, and it finds the presets.

Checking a 3MF you already have needs no Claude: `python3 scripts/review_3mf.py part.3mf` prints the settings the
GUI will print with, flags what to look at, and slices it.

The skill's documents (`SKILL.md`, `references/`) are written in Korean. Technical terms and every setting key are
left in English. The Python module and its docstrings are in English.

## What it does

- **Projects from real profiles.** The system profiles (`inherits` chain and `include` templates) are flattened
  before they go to the CLI. The project file then carries the printer's
  real start G-code, speeds and filament data. Studio's CLI otherwise falls back to its defaults: 500 mm/s²
  acceleration, filament density 0, Cool Plate.
- **Settings the GUI keeps.** Changed process keys are listed in `different_settings_to_system`, so Bambu Studio
  shows them as changes on top of the system preset instead of resetting them.
- **Per-part control.** Orientation (`down`, `turn`), per-object settings, multi-part / multi-colour objects,
  fixed or arranged placement, the prime tower position, and the nozzle each filament runs
  through on printers with more than one.
- **Checks before writing.** The build stops if the studio repaired or dropped triangles, if a global-only key was
  set on an object, if a process key is misspelled, if a filament cannot stick to the chosen plate, if the printer
  does not take that plate, or if a plate does not slice. On success it prints each plate's time,
  weight and filament length.
- **Plates for many parts.** Give the parts and how many of each you need: `plan` sorts them by filament onto plates
  sized to the printer's bed, gives slender parts a brim, and `stock` says how many spools to buy. A fit-test plate
  can go first, and the hole and outline corrections it shows go into every copy. `verify` reads the written file
  back and names any part that is missing.
- **Told before you print.** Every build and review names the parts likely to lift or fall over, with the numbers and
  what to change: tall on a small base, long in a material that shrinks (ABS, ASA, PC, PA, PETG), or a first layer too
  small to hold. It weighs each part's support and says where it stands and which faces it touches, in the part's own
  coordinates. Given prices, it says what each plate and part costs. See [Before you print](#before-you-print).
- **A summary page.** Beside each project goes one HTML file that opens offline: every plate drawn from above and in a
  3D view to turn and zoom, its time, weight and cost, every part's settings with the reason, the warnings, places
  worth checking, and what was not checked. See [Summary page](#summary-page).
- **Settings from what each part does.** Before any setting, each part gets a card: what it carries, how it is
  loaded, what mates with it (self-tapping screws, press-fit pockets, snaps, faces on the bed), and where it works
  (heat, outdoors, in the hand). Material, walls, infill, support, brim and orientation follow from the card.
  `Part.role` keeps the card's summary next to the settings in the build report. P2S profile values and rules
  of thumb are in `references/print-settings.md`.
- **Review of existing projects.** `scripts/review_3mf.py` reads any `.3mf` the way the GUI does: the system
  preset plus the listed changes, each object's own settings and footprint, and a slice with the flattened
  system profiles. It flags plates the printer does not take, presets of another printer, keys an object
  cannot hold, repaired meshes, tall parts on narrow brims, and support turned off over downward faces.
- **Internals.** Project-file structure, the CLI's assemble list, and the pitfalls found on the way are in
  `references/3mf-internals.md`.

## Install

As a Claude Code plugin:

```
/plugin install bambu-3mf --marketplace woolimi/bambu-3mf
```

Before Claude Code 2.1.275, add the marketplace first:

```
/plugin marketplace add woolimi/bambu-3mf
/plugin install bambu-3mf@bambu-3mf
```

Or as a plain skill:

```bash
git clone https://github.com/woolimi/bambu-3mf ~/.claude/skills/bambu-3mf
```

It is also listed on [Agensi](https://agensi.io/skills/make-a-bambu-studio-3mf-from-stl-files) as "Make a Bambu Studio 3MF from STL Files", free of charge.

Requirements:
- Bambu Studio. Tested with 2.09.02 on macOS. On Linux, extract the AppImage with `--appimage-extract`.
- Python 3.9+ with `numpy`.

## Use

Ask Claude Code for a 3MF of your printed parts ("make a 3MF of these parts", "출력 파일 만들어줘") or for a
review of one ("review this 3MF", "이 3MF 검토해줘"), or run the review from a clone of this repo:

```bash
python3 bambu-3mf/scripts/review_3mf.py print/*.3mf
```

To write projects from your own build:

1. Copy `templates/bambu3mf.py`, `templates/summary_page.py` and `templates/make_3mf.py` into your repo's `scripts/`.
2. Add `studio`, `studio_profiles` and `print` paths to your `config.py` (`SKILL.md` §1 has the snippet).
3. Describe your projects in `make_3mf.py`.
4. Run `python scripts/make_3mf.py`.

```python
from pathlib import Path
from bambu3mf import Filament, Part, Plate, Project, Studio, build, report
from summary_page import write_summary

studio = Studio(Path("/Applications/BambuStudio.app/Contents/MacOS/BambuStudio"),
                Path("/Applications/BambuStudio.app/Contents/Resources/profiles/BBL"))
project = Project(
    plates=[Plate("parts", [
        Part(Path("print/bracket.stl"), down=(0, 0, -1)),
        Part(Path("print/jaw.stl"), down=(1, 0, 0), params={"brim_type": "outer_only", "brim_width": "5"}),
    ])],
    filaments=[Filament("Bambu PLA Basic", "#FFFFFF")],
    process={"wall_loops": "4", "sparse_infill_density": "20%", "sparse_infill_pattern": "gyroid"},
)
out = Path("print/parts.3mf")
slices = build(project, studio, out)
report(out, project, slices)
write_summary(out, project, slices)      # print/parts-summary.html
```

For a project of many parts, list the parts and their counts and let `plan` make the plates:

```python
from bambu3mf import Item, fit_test, plan, report_stock, stock, verify

items = [Item(Part(Path("print/bracket.stl")), 8), Item(Part(Path("print/hub.stl")), 4),
         Item(Part(Path("print/cover.stl"), filament=2), 6)]
filaments = [Filament("Bambu PETG Basic", "#FFFFFF"), Filament("Bambu PLA Basic", "#2A66C8")]

wanted = fit_test(items, ["hub"]) + items      # one hub on a plate of its own, first
project = plan(wanted, filaments, studio, printer="Bambu Lab A1 mini 0.4 nozzle", holes={"hub": 0.05})
slices = build(project, studio, out)
print(verify(out, wanted))                     # a line for each part missing or left over; [] when all are there
report_stock(stock((project, slices)))         # grams with starts and spare, and spools to buy
```

A plate holds one filament and is filled to 42 % of the bed. Parts taller than 120 mm stand alone. These limits, the
brim's and the spool count's are arguments; `SKILL.md` §1 lists them.

### Before you print

A build's report, and a review, end each plate with what to look at:

```
    arm: support 10.4 g, stands on the bed (12.3 cm²) and the part
      stands on 9.7 cm² facing +z at x 10.4 to 59.9, y 0.3 to 19.3, z 5 to 5
      holds up 16.0 cm² facing -z at x 7.9 to 89.9, y 0.3 to 19.8, z 30 to 30
  ! bar: 201 mm of ABS on the bed with 4 sharp corner(s), brim auto_brim, which gives it none: ABS shrinks and can
    lift the ends from 100 mm on. Set brim_type outer_only, brim_width 8, brim_object_gap 0, or paint brim ears on the
    corners; glue the plate; keep the door and lid closed, the chamber at 40 °C or more
```

A line that starts with `?` is something worth checking, seen in a quick look at the shape or at where support stands ([Summary page](#summary-page)).

The others are read from the slice, so the brim is the one the studio really made. Faces are told to about a millimetre, in
the STL's coordinates; a review tells them in those of the file the project was made from. Where the limits come from,
and which are our own judgement, is in `references/print-settings.md`.

`cost` prices plates and parts from the same slices, for one project or many. Every price is an argument in your own
currency, and what you leave out is left out of the sum:

```python
from bambu3mf import cost, report_cost

report_cost(cost((project, slices), spool_price={"Bambu PETG Basic": 25, "Bambu PLA Basic": 20},
                 watts=150, kwh_price=0.3, hour_price=0.5, failure=0.05, margin=0.3))
```

For a project you already have:

```bash
python3 scripts/review_3mf.py part.3mf --spool-price 20 --watts 150 --kwh-price 0.3 --hour-price 0.5 --margin 0.3
```

A part pays for its own filament with its support and brim. Starts and the prime tower are shared by weight (by time, for a filament no part has), and the
plate's time by how long the nozzle works on each part, so the parts add up to the plate.

### Summary page

`write_summary(out, project, slices, prices)` writes `<name>-summary.html` beside the project. Its numbers are those of
the build's slices, its drawings the parts where the project has them. `prices` is a dictionary of `cost`'s arguments;
leave it out and the page has no cost. `work` is a folder that goes away after the build, if the STL files lie in one:
the page does not name them then. `Part.role` is shown as the reason for a part's settings. `make_3mf.py` writes the
page by default, `--no-summary` leaves it out. The page is one file with nothing to fetch, so it can be sent along with
the `.3mf`.

![Plates of the summary page turned in 3D, then the Parts table with each part's settings and reason, and a chosen part marked in the table and in its plate](docs/summary-page.gif)

Under the head stand the totals, the time by plate and the filament by material. On a screen 1100 px wide or more, the warnings and what is worth
checking stand in a sidebar, which stays in view while the page scrolls if the window is tall enough for all of it. A list of more than five opens in place.
Under the plates come every part's settings and what was not checked. On a narrower screen, and on paper, the warnings and what is worth checking come first. Choosing a part in a
list or a picture marks it in all of them.

Each plate turns in 3D: drag it or press "3D", scroll or pinch to zoom, point at a part or tap it for its number and
name. The meshes in the page are simplified copies, up to 20,000 triangles a plate and 60,000 a page, which keeps the page
under about 1 MB; the `.3mf` is not touched. Without WebGL 2, and on paper, the page shows the drawing from above.

**Worth checking** holds what a quick look at each shape finds, the `?` lines of the report. Each names what was seen and
where, marks it in the 3D view where the place is known, and is no finding: the shapes were not measured against the slice, and
where support stands on a part is read from the slice, not whether that face has to fit.

| Seen | When |
|---|---|
| Thin place | a wall under two nozzle widths, over a millimetre or so; not the edge a chamfer or a countersink runs out to |
| Narrow gap | a gap under one nozzle width; not the bottom of a V groove |
| Narrow section | under 1 cm², a third of a section above it with 3 times its side standing on it, or of one below it with 8 times |
| Support on the part | support stands on one of its faces |
| Another side down | 1 cm² or more of faces turned down, a tenth of the surface or support of a fifth of the weight, and another side to stand on with half of that or less |

![The fork chosen on the summary page: outlined in the 3D view with an amber ring at the place to check, and its entry under Worth checking highlighted](docs/summary-page-worth-checking.png)

A build does not check whether the parts fit together, and the page says so. That check needs the parts' STL files in their
assembled places. That is what the Pro edition adds:

| Feature | Free | Pro |
|---|---|---|
| Bambu Studio project from STL files | Yes | Yes |
| Settings chosen from what each part does | Yes | Yes |
| Print time, filament weight and cost | Yes | Yes |
| Warnings of parts that may lift, warp or fall over | Yes | Yes |
| Quick look for places worth checking | Yes | Yes |
| Support of each part: weight and the faces it touches | Yes | Yes |
| Review of an existing 3MF | Yes | Yes |
| Summary page with a 3D view of each plate | Yes | Yes |
| Check that the parts fit together | No | Yes |
| Check of thin walls, small gaps and small text | No | Yes |
| Check for pieces that may snap between layers | No | Yes |
| Other ways to lay each part, compared | No | Yes |
| Findings marked in a 3D view | No | Yes |

Free is this repo, and ["Make a Bambu Studio 3MF from STL Files"](https://agensi.io/skills/make-a-bambu-studio-3mf-from-stl-files)
on Agensi. Pro is ["Bambu Studio 3MF Pro: Make It and Check It Will Fit"](https://agensi.io/skills/bambu-studio-3mf-pro-make-it-and-check-it-will-fit)
on Agensi.

![The "Not checked on this project" section of the summary page: fit, thin walls, gaps and text, weakness across the layers and other ways to lay each part, above the Free and Pro feature table](docs/summary-page-not-checked.png)

### Printers and nozzles

The defaults are a P2S with a 0.4 mm nozzle, its default process (`0.20mm Standard @BBL P2S`) and the Textured PEI
plate. For another printer set `printer`, by its machine profile's name (`"Bambu Lab A1 mini 0.6 nozzle"`): the process
is that profile's default, and a material such as `"Bambu PETG HF"` becomes the filament preset that lists the printer
as compatible. Whole preset names are taken as they are.

| Printer, with a 0.2, 0.4, 0.6 or 0.8 nozzle | Nozzles, and what `Filament(..., nozzle=)` takes | Plates it refuses |
|---|---|---|
| A1, P1P, P1S, X1, X1 Carbon, X1E | one nozzle | - |
| A1 mini | one nozzle | Engineering Plate, Cool Plate |
| A2L, H2S, P2S | one nozzle | Cool Plate |
| H2C | left, and six nozzles changed on the right; `"left"`, `"right"` or 0 to 6 | High Temp Plate, Cool Plate |
| H2D, H2D Pro, X2D | `nozzle="left"` or `"right"` | Cool Plate |
| H3C | nine nozzles changed, eight of them Standard (all nine at 0.2); 0 to 7 (to 8 at 0.2) | High Temp Plate, Cool Plate |
| P3C | seven nozzles changed; 0 to 6 | High Temp Plate, Cool Plate |

Leave `nozzle` out and the studio shares the filaments out. All 64 machine profiles of Bambu Studio 2.09.02 build and
slice through the CLI; [docs/printers.md](docs/printers.md) has each one's presets, time and weight. Run
`python3 scripts/check_printers.py` after a Studio upgrade to write it again.

The same loop count is a different wall at each nozzle size (default process, mm):

| `wall_loops` | 2 | 3 | 4 | 5 |
|---|---|---|---|---|
| 0.2 nozzle | 0.42 | 0.62 | 0.82 | 1.01 |
| 0.4 nozzle | 0.83 | 1.23 | 1.64 | 2.05 |
| 0.6 nozzle | 1.18 | 1.73 | 2.29 | 2.84 |
| 0.8 nozzle | 1.55 | 2.29 | 3.02 | 3.76 |

The CLI gives a project Standard nozzles only, so a filament that prints through another kind alone (2.85 mm TPU on the
H3C and P3C, TPU 85A on a 0.4 mm H2D) stops the build with a message.

Opened in the GUI and printed: P2S only. macOS is tested; Linux paths are built in (extracted AppImage) and Windows
needs the studio's paths passed in; neither has been run yet.

## Marketplace package

`python3 scripts/build_agensi.py` writes a package of three files into `dist/agensi/` for the Agensi marketplace, where
each script runs alone: `make_3mf.py` (a project from a JSON definition, and its summary page) and `review_3mf.py`, with
what they use of `bambu3mf.py` and `summary_page.py` written into them, and their `SKILL.md`. `LISTING.md`, a draft of
the listing, lands beside them and is not uploaded.
The sources are in `agensi/`.

## Related

[partproof](https://github.com/woolimi/partproof) takes the parts of a SolidCraft design to a `.3mf`: it exports them
as STL, shows them in a browser, checks that they go together and can be printed, and writes the project through
`bambu-3mf`.

## License

[PolyForm Noncommercial License 1.0.0](LICENSE): free for personal, hobby, research and other noncommercial use,
including by charities, schools and government bodies. Commercial use, such as selling it or using it in a paid product
or service, needs the author's permission.

The setting-key lists in `bambu3mf.py` follow BambuStudio's `PrintConfig` (AGPL-3.0) and name its options.
No BambuStudio code is included.
