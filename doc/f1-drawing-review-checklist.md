# F-1 drawing review checklist

For the F-1 review (v4 Appendix B.2): the engineering owner, or the product owner on their behalf, compares a
generated drawing set with the issued reference drawings of the same component. This template holds no company data.
Copy it next to the evaluation data (`data/evaluation/`, local, never committed) and fill it in there.

**Target (F-1):** no major findings, and every correction can be made by changing parameters, rules or templates,
not by editing the drawing.

## How to classify a finding

| Class | Meaning | Example |
|:---|:---|:---|
| **Major** | Would lead to wrong fabrication or a wrong delivery if the drawing were used | wrong plate thickness, missing part, hole in the wrong place, wrong quantity |
| Minor | Needs correcting, but a fabricator would notice or it does not change the product | missing reference dimension, unclear view, untidy note |
| Style | Differs from the company's drawing practice, not from the product | title block layout, view arrangement, lettering |

For every finding also record **where it is corrected**: parameter (record value), rule, template (drawing
definition or worker), library item, or **hand edit only** (counts against F-1).

## Checklist

| # | Check | Result (ok / finding) | Class | Corrected in |
|:---|:---|:---|:---|:---|
| 1 | The set has a drawing for every sub-assembly and part the reference set has (and none missing in the delivery list) | | | |
| 2 | Overall dimensions match the reference | | | |
| 3 | Plate thicknesses and materials match | | | |
| 4 | Every part is present, with the right quantity (parts list against the reference delivery list) | | | |
| 5 | Masses per item within the expected range (state the difference as a percentage) | | | |
| 6 | Openings, holes and their positions (doors, nozzles, level indicators) | | | |
| 7 | Stiffeners, beams and bracing: sections, positions, interruptions at openings | | | |
| 8 | Flat patterns (DXF): developed sizes, bend lines, bend rule note (K-factor assumed until the company rule) | | | |
| 9 | Weld symbols (ISO 2553) present where the reference has welds; weld quality note | | | |
| 10 | Views, sections and details enough to fabricate without the 3D model | | | |
| 11 | Dimensions readable, not overlapping, and in the right views | | | |
| 12 | Title block, drawing number, revision, scale, projection symbol, "DRAFT – NOT FOR FABRICATION" | | | |
| 13 | General tolerances and standard notes | | | |
| 14 | Item references (balloons) match the parts list | | | |
| 15 | Anything in the reference set the platform does not make at all (list it) | | | |

## Result

- Major findings: ___ (target 0)
- Findings that need a hand edit: ___ (target 0)
- Minor / style findings: ___ / ___
- Reviewer, date, reference revision used:
