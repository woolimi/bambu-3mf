# Listing draft

Not part of the package: upload `SKILL.md`, `make_3mf.py` and `review_3mf.py`.

## Name

Make a Bambu Studio 3MF from STL Files

## Summary

Turn STL files into a Bambu Studio project (.3mf) for your Bambu Lab printer, with print settings chosen for each part, a warning for parts likely to lift or fall over, and the print time, weight and cost, or review a 3MF you already have.

## What it does

- Makes a 3MF from your STL files that opens in Bambu Studio ready to print
- Tells you the print time and filament weight, and the cost from your own prices
- Warns of parts likely to warp, come loose or fall over, and says what to change
- Writes a summary page you can open offline: each plate from above and in 3D, time, weight, cost, and every part's settings with the reason
- Takes a quick look at each shape and marks places worth checking, such as a thin wall or a narrow neck
- Shows how much support each part takes and which faces it touches
- Picks material, walls, infill, supports and brim from what each part has to do
- Reviews a 3MF before you print it and points out settings that look wrong

## Version

1.4.0

## Changelog

The summary page is now a dashboard: totals and bars at the top, every part's settings in a table under the plates, and a sidebar that follows as you scroll when it fits the window. A quick look at each shape marks places worth checking on the parts themselves, and the page says which checks were not run. Warnings now stand out in red.

## Tags

productivity, workflow-automation

## Search keywords

3mf, make a 3mf, stl to 3mf, slice stl, slicer, bambu studio, bambu lab, 3d printing, print settings, print time, print cost, warping, filament, review 3mf, P2S, P1S, X1C, A1 mini, H2D

## Requires

- Bambu Studio
- Python 3.9+
- numpy

## Requirement note

Runs on the computer that has Bambu Studio. Tested on macOS; it also looks for Bambu Studio on Linux and Windows, where it has not been run yet. On Linux the AppImage has to be unpacked.

## Known limitations

Printed on a P2S with a 0.4 nozzle only; the other printers and nozzles are checked by slicing. The warnings follow published guidance and rules of thumb and do not promise a good print. The quick look at thin walls, narrow gaps and necks is rough and measures nothing on the slice. Does not check whether parts fit together. Does not design or repair shapes, and does not send prints to the printer.

## Permissions

- Tools: terminal, file_read, file_write
- Network hosts: none

## Example request

Make a 3MF of bracket.stl and two of jaw.stl for my P2S in PLA. The bracket holds a servo. How long will it take?
