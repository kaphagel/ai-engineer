# ADR-0026: Collecting plates in rows between the portals

- **Status:** Accepted (product owner, 7 Dec 2026: collecting plates before the gable panels, "lets use the dwg"); slices 1–2 built
- **Date:** 2026-12-07
- **Related:** v4 §9.1, Appendix C.7; ADR-0007 (capabilities, rules as data), ADR-0017 (bent plates), ADR-0019 (design basis), ADR-0020 (system records), ADR-0025 (primary structure, column lines); ADR-0001 finding 22 (drawings off by default); reference delivery Sub1019-1&2 (collecting suspension system), confidential
- **Code:** pattern and rule package `esp.collecting-plates`

## Context

The collecting plates are the core of an ESP: their rows and the duct spacing make the collecting area. The reference collecting system (one assembly per field) lists its collecting plates from a plate drawing (Sub1020-4) that is not in the deliveries. The assembly's DWG still gives everything needed, measured at true scale (values only in the local reference record):

- **the profile** (an enlarged detail): a thin sheet whose face carries a U-shaped stiffening edge on each side, both on the same side of the face, and two small beads; the plates stand side by side at a pitch slightly larger than their width;
- **the arrangement**: rows across the casing at the duct spacing, the outer rows a little inside the side walls; in every field a whole number of plates per row, starting a gap after one column line and ending a smaller gap before the next; from a bottom level above the break line up to the suspension level under the roof;
- **the carrying**: suspension beams on the roof girders of the primary structure, hinges, bottom guides and shock bars, stabilizers to the casing walls, a rapping drive on the roof.

## Decision

1. **Pattern and rules `esp.collecting-plates`** on the existing bent-plate capability: every plate is one sheet bent to the profile (legs and bends as data), repeated with `each` over the positions the rules compute. Each field is one sub-assembly; all plates of a profile and length are one part.
2. **The rules** lay out as many rows as fit at the duct spacing between the wall gaps (centred), and in every field between two column lines as many plates as fit at the pitch between the inlet and outlet gaps; the plates run from the bottom level up to the top gap under the roof. Slice 2 adds suspension beams, hinges, beam-end tubes, outer-row supports and bottom guides. Their sections, levels, offsets and clearances are design-basis data; prototype defaults remain unapproved.
3. **In the ESP:** subsystem `collecting`, driven with the column lines and the casing's inside width and height, on the casing's bottom level; interface `structure-collecting`: the same column lines, portal clearances, matching hanger line and level, and hooks larger than their suspension pipes (ADR-0025).
4. **Placeholder designation codes** CP (collecting plate) and CL (collecting system).
5. **Found on the way:** the drawings of 108 plates took minutes in FreeCAD's GUI; drawings are now off by default (ADR-0001 finding 22).

## Evidence

- Synthetic collecting plates (9 rows × 6 plates × 2 fields = 108): 20 checks, 0 failed, 5 s without drawings (with drawings 48 checks, 0 failed, 7 min).
- Slice 2 reference build (local record, measured from the DWG): 34 checks, 0 failed; mass differences per item are about -14% for intermediate beams, -15% for outer beams, +7% for hinges, and +1% for a guide assembly. The beam masses and the hanger level still need confirmation.
- Synthetic ESP with slice 2: 117 system checks, 0 failed; the arrangement has no unclassified interference. Connection-overlap results include the hinge/beam joints and collecting supports at girder stiffeners; their cut-outs and weld details are simplified and remain to be resolved.
- Confidential reference (local record, measured from the DWG): rows, plates per field and fields as in the parts list; 20 checks, 0 failed; each plate about 2 % lighter than the parts list (the beads and the hinge holes are not modelled).

## Not yet

- Confirm the suspension-beam mass difference and the collecting-hinge/suspension-pipe level with the engineering owner.
- Detail the connections at the roof-girder stiffeners (cut-outs, holes and welds); these are represented as connection overlaps, not detailed geometry.
- Later collecting slices: stabilizers, bearing frame, hinge guides, shock bars and washers, rapping mechanism and drive, and cross-gas guides.
- The plates' beads and holes; a hopper per field.

## Consequences

- The ESP's field layout drives two subsystems; a change of field length moves the portals and the plates together, and the interface catches a subsystem that does not follow.
