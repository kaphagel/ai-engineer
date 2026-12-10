# ADR-0027: Discharge rapping drive envelope model

- **Status:** Accepted for exploration (product owner, 9 Dec 2026); assembly-envelope prototype implemented
- **Date:** 2026-12-09
- **Related:** ADR-0001 (FreeCAD execution), ADR-0007 (generic capabilities and rules as data), ADR-0019 (design basis), ADR-0024 (casing hot roof), ADR-0026 (collecting system)
- **Code:** pattern and rule package `esp.rapping-drive`

## Context

The discharge rapping drive roof assembly includes a support frame, housings, shaft, drive bracket and drive
arrangement. Its delivery list excludes the gear motor and heating element. The separately detailed support frame
has clear section and envelope information; other assembly and component drawings provide a basis for a recognizable
3D arrangement, but not every interface or internal detail is established.

The first implementation stopped at the support frame. That was too narrow to represent the assembly the product
owner asked to explore. The next step is a deliberately simplified assembly envelope, not a fabrication model.

## Decision

1. Extend `esp.rapping-drive` with the support bracket, base and housing envelopes, tapered head panels, shaft and
   head-support plates. Use the existing generic `member`, `flat_plate` and `shell_from_sections` capabilities.
2. Keep the synthetic example wholly invented. Store reference inputs only in the ignored local reference record.
   Mark dimensions inferred from assembly views as assumed; keep the excluded gear motor out of the reference build
   and its BOM.
3. Add a reusable generic `surface` component-library mounting for bought-in envelopes. The synthetic example uses
   it for an invented gear-motor placeholder; it does not imply a manufacturer model or supply inclusion.
4. Keep equipment-specific geometry in the domain's data-driven pattern. The FreeCAD worker remains generic; its
   overall drawing extents include every modeled part type (ADR-0001 finding 23).
5. Treat all generated geometry as an envelope only. Do not claim internal mechanism, bearing fit, shaft alignment,
   weld details, structural sizing or hammer/anvil clearance.
6. Preserve the unresolved support-frame mass difference (about 13% against the drawing's stated mass). Do not tune
   section mass to force a match; verify section properties and connection details first.

## Evidence

- The synthetic assembly builds with the four-angle frame, four support-bracket walls, cylindrical housings, eight
  tapered head panels, gussets, shaft and synthetic bought-in envelope; its model reports no interferences.
- The local reference build omits the excluded motor, keeps inferred envelope values explicitly assumed, and reports
  no model interferences.
- The generated drawings are marked `DRAFT - NOT FOR FABRICATION`; model and drawing checks are required before the
  prototype is considered complete.

## Not yet

- Resolve the support-frame corner overlaps, fabricated joints, and exact support-bracket interfaces.
- Replace assumed housing, head, gusset and hub geometry with verified component dimensions and proper plate/ring
  construction. Model the multi-part shaft, bearings, drive arrangement and heating element as their supply scope
  requires.
- Place the subsystem relative to the hot roof and discharge-system layout; check shaft alignment and
  hammer/anvil impact clearance.
- Reconcile the support-frame mass difference from verified section data, without value fitting.

## Consequences

- The output is now a recognizable 3D assembly envelope instead of a frame-only fragment, but it is not complete or
  suitable for manufacture. The reference build excludes the gear motor; the synthetic placeholder is visual and
  illustrative only.
- The data model exercises a reusable surface-mounted purchased-product envelope. It contributes its catalogue mass
  only when included as a component; reference supply exclusions remain explicit.
