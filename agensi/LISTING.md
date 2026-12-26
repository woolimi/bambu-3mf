# Listing draft

Not part of the package: upload `SKILL.md`, `make_3mf.py` and `review_3mf.py`.

## Name

Make a Bambu Studio 3MF from STL Files

## Summary

Turn STL files into a Bambu Studio project (.3mf) for your Bambu Lab printer, with print settings chosen for each part and the print time and weight of every plate, or review a 3MF you already have.

## What it does

- Makes a 3MF from your STL files that opens in Bambu Studio ready to print
- Slices every plate and tells you the print time and filament weight
- Picks material, walls, infill, supports and brim from what each part has to do
- Reviews a 3MF before you print it and points out settings that look wrong
- Stops and says what to change when a part, a setting or a plate would not print

## Tags

productivity, workflow-automation

## Search keywords

3mf, make a 3mf, stl to 3mf, slice stl, slicer, bambu studio, bambu lab, 3d printing, print settings, print time, filament, review 3mf, P2S, P1S, X1C, A1 mini, H2D

## Requires

- Bambu Studio
- Python 3.9+
- numpy

## Requirement note

Runs on the computer that has Bambu Studio. Tested on macOS; it also looks for Bambu Studio on Linux and Windows, where it has not been run yet. On Linux the AppImage has to be unpacked.

## Known limitations

Printed on a P2S with a 0.4 nozzle only; the other printers and nozzles are checked by slicing. Does not design or repair shapes, and does not send prints to the printer.

## Permissions

- Tools: terminal, file_read, file_write
- Network hosts: none

## Example request

Make a 3MF of bracket.stl and two of jaw.stl for my P2S in PLA. The bracket holds a servo. How long will it take?
