# ADR-0036: Corner brackets as measured plate outlines, and the hopper's top-edge levels

- **Status:** Accepted (product owner, 10–11 Dec 2026: "extend the capability", "continue: levels and side bracket",
  "model the gap and ask"); implemented
- **Date:** 2026-12-11
- **Related:** ADR-0004 (simplified brackets), ADR-0007, ADR-0033 (one body), ADR-0034 (joints), ADR-0035 (arguments)
- **Code:** `wall_brackets` and `edge_members` in `src/iaiep/cad/members.py` (plate outlines, `z_stub`,
  `underside_level_mm`), `src/iaiep/cad/arguments.py`; hopper pattern 0.8.0 (corner layouts, top beams);
  rule package `esp.hopper-structure` 0.3.0 (`support-top-level` 0.2.0); test
  `domains/esp/tests/test_esp_system.py::test_a_corner_bracket_given_as_plate_outlines_hangs_on_its_column`

## Context

The reference hopper's top end panel had −37 % bracket plate mass (one of the findings of the 10 Dec dry run). The
corner bracket was modelled with the side bracket's layout (ADR-0004 simplification), which moves the bracket onto the
host wall and clips every plate to the wall's outside. Measured in the end panel's DWG (Sections F-F, G-G and the
elevation, true size), the reference corner bracket is a box between the end wall's end and the corner column, hanging
on the column: a plate lapping the end wall along its slope, a web parallel to it, a shaped face plate against the
column flange running past the end wall's line, and two seat plates; the box reaches beyond the host wall.

## Decision

1. **Bracket plates may be given as outlines.** A `wall_brackets` layout gives a plate's `outline` in one plane of the
   column's frame (`n_z` across the wall, `u_z` parallel to it, `u_n` horizontal) and its `range` across that plane.
   `u` runs from the column's face towards the wall, so both ends of a wall mirror; these plates are not clipped to the
   wall and are not moved onto the host. A plate row may give `dims_mm` (`d0`, `d1`, …) for further sizes, so every
   number stays named in the record (ADR-0032); `w_stub` (the stub's width along the wall) lets plates sit on both
   sides of a column. Existing layouts are unchanged.
2. **The corner box hangs on its column:** heights from the stub's bottom (`z_stub`, the base plate's top) and the
   seat `level_mm` above it, as the reference dimensions it.
3. **Levels at the top edge, measured on both top panels:** the column cap plates are flush with the top beams' top
   (the old record value "25 above the top" was a workaround that lifted square cap plates clear of the walls), and the
   top beams' web underside is the hopper top with the wall plates ending the top gap below it (the beams used to rest
   on the plates). Rule `support-top-level` 0.2.0: `height_mm` + the side top beam's web thickness; `edge_members`
   gets `underside_level_mm`. In the synthetic hopper only the top beams move (by the top gap).

4. **The side bracket is built around the truss plate:** the truss connection plate passes through a slot in the wall
   on the column line (`spans` trusses: `end_plate_width_mm`, `end_plate_height_mm`, `end_plate_above_top_mm`: a
   rectangle from the wall's outer face at the top, its top flush with the top beam), and is the bracket's central
   plate; back plates either side of the column (the same shaped part as the corner's face plate) and seat plates
   from it along the wall. The separate side gusset is gone.

## Findings (reference, local; percentages only)

- Top end panel bracket plates: −37 % → +0.6 % mass; each modelled plate within about 1 % of its parts-list item; the
  welded top end panel +0.2 %. No interference; the hopper is one body joined by declared joints.
- At the true level the corner cap plates reach a few millimetres below the wall top and over the hopper's inside, in the
  reference's own geometry as much as in ours: `model.keep_out_free` fails on them. A question for the engineering
  owner (notch, packer or a real clash), not something to fit.
- The end panel parts list has one plate of the corner bracket whose position no view shows; it is left
  where the old layout puts it and is reported as joined to nothing (`inconclusive`), not placed by guess. Two small
  plates of the corner bracket still use the old layouts.
- The side bracket's earlier +2.5 % came from errors cancelling (a phantom gusset, rectangular back plates, clipped
  side plates). Rebuilt from the side panel's DWG (Detail F, Section J-J): the plate count now equals the parts list
  (the local comparison had counted two plates too many: corrected), each measured plate within about 1.5 % of its
  item, the panel's bracket plates +2.0 % (the rest from the small unmeasured plates), the welded side panel +1.1 %.
  `bom.fittings_mass` passes: same-size plates are now the same shaped part.
- Every declared joint passes; the hopper is one body. The truss plate's slot and the stiffener it meets outside the
  wall are not modelled (connection overlaps, question 9 of the markup template).

## Not yet

- The owner's answers (joint markup template, questions 7 to 9): the corner cap plates, the unplaced corner plate, the
  stiffener at the truss plate.
- The small bracket plates still on the old layouts (bars, the small bottom plates); the synthetic hopper's brackets
  keep the old layouts (its examples are synthetic, not measured).
