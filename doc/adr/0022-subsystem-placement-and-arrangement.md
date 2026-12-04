# ADR-0022: Subsystem placement and the system's general arrangement

- **Status:** Accepted (product owner, 4 Dec 2026: option 1, the ESP general arrangement first); first version built
- **Date:** 2026-12-04
- **Related:** v4 §6.3 (AP242 product structure), §9.1, Appendix C.7 (an ESP general arrangement when subsystem records are connected by interfaces; model as master, drawing scope); ADR-0015, ADR-0016 (D-15 to D-17), ADR-0020
- **Code:** `src/iaiep/cad/arrangement.py`, `SubsystemPlacement` in `src/iaiep/ekm/model.py`, `Assembly.drawing_number` and `DrawingDefinition.assembly_drawings` in `src/iaiep/cad/plan.py`, worker template `weldment` 0.12.0, `iaiep-system --build`

## Context

A system record (ADR-0020) connects subsystem records, but each subsystem was still built and drawn on its own. Appendix C.7 foresees an ESP general arrangement once the subsystems are connected: one model of the whole ESP and a drawing of it whose parts list refers to the subsystems' drawings.

## Decision

1. **Placement.** A subsystem may have a `placement`: `origin_mm` (where its own origin lies in the system's frame) and `rotation_deg` (about the vertical axis), as values or expressions on the system's values and the subsystems' final values (`hopper.height_mm`). In the synthetic ESP the hopper defines the frame and the casing stands on the hopper top: `origin_mm = "=[0, 0, hopper.height_mm]"`.
2. **One plan for the system.** When its subsystems have placements, `iaiep-system` merges their plans into one arrangement plan:
   - every part, cut and keep-out region is moved rigidly and renamed `<subsystem>-<name>`;
   - each subsystem becomes one top-level sub-assembly carrying the subsystem's own drawing number (new optional `Assembly.drawing_number`), with the subsystem's sub-assemblies nested in it and its loose parts in it;
   - bought-in items stay delivered loose (ADR-0015);
   - part identities are unchanged.
3. **One general arrangement.** The drawing comes from the system record's `drawing` (title block) and `drawing_layout`. Dimensions and notes may use subsystem values by their prefixed names (`hopper.top_length_outside_mm`); note texts now accept dotted parameter names. The new `DrawingDefinition.assembly_drawings = false` tells the worker to draw only the general arrangement: the subsystems' drawings come from their own builds. Its parts list shows the subsystems with their own drawing numbers, and the loose bought-in items.
4. **Checks.** The arrangement is built by the same worker and checked with the generic model checks (valid solids, no interference **between and within** subsystems, keep-out regions, BOM, drawing), reported in the system report as `arrangement.*`. The drawing-register checks now accept sub-assemblies drawn elsewhere: a sub-assembly with its own drawing number, and everything nested in it, must be in none of this build's drawings, and a parts list may show its number.
5. **Outputs:** `arrangement/plan.json` always (without FreeCAD); with `--build` also the model (FCStd, STEP), the general arrangement PDF, `register.json`/`.md` and `report.json` in `arrangement/`.

## Evidence

- `iaiep-system esp_synthetic.toml --build`: hopper and casing as before; the arrangement (259 parts) builds with no interference between the hopper and the casing standing on it; the general arrangement P0000-ESP-0001 lists P0000-HOP-0001, P0000-CAS-0001 and the bought-in items, with overall length 8000, width 3800, interface level 4200 and overall height 10 200 mm; all checks pass.
- Tests: a rigid move with rotation keeps a part's volume; the merged plan nests every part under its subsystem, keeps the hopper where its own plan has it and stands the casing on the hopper top; a subsystem drawn again in the arrangement fails the register check.

## Not yet

- **Repeated subsystems** (a hopper per field and chamber) with identities derived per instance.
- Item marks: the general arrangement numbers its items over all sub-assembly groups, so the casing shows as A12, not A2; number only the items the parts list shows.
- Flat patterns in the arrangement duplicate the subsystems' own (the worker writes them for every plate); a flag to leave them out.
- Rotations other than about the vertical axis; placement derived from interface definitions instead of written expressions.
- Designations nested under the system (`-EP1-HP1`), the AP242 structure system → subsystem → part (ADR-0009), and sections and details on the general arrangement.

## Consequences

- An ESP now has one model and one general arrangement generated from data, with the subsystems' drawings as its sub-documents (ADR-0016 D-15 to D-17), and interferences between subsystems are found by the same check as within one.
