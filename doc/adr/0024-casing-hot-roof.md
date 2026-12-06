# ADR-0024: Casing hot roof

- **Status:** Accepted (product owner, 6 Dec 2026: "hot roof only"); slice A built
- **Date:** 2026-12-06
- **Related:** v4 §9.1, Appendix C.7; ADR-0007 (capabilities, rules as data), ADR-0019 (design basis), ADR-0020 (system records), ADR-0022 (arrangement), ADR-0023 (nozzles); reference delivery Sub1002-2 (hot roof), confidential; later: Sub1042-2 (outer roof), Sub1063 (penthouse), Sub1002-3 (insulator housings), Sub1023-1 (roof door)
- **Code:** capability `openings`; H sections standing on a plate and channels with their web on a plate (`members.section_outline`, "leg_on_plate"); pattern and rule package `esp.casing-roof`

## Context

The ESP of ADR-0023 had a hopper, casing walls and both nozzles, but no roof. The product owner chose the hot roof as the next subsystem (the outer roof and the penthouse above it later). The reference hot roof, read from its PDFs and, for the first time, its DWG files (converted with LibreDWG; the main views are at true scale, so positions are measured rather than read off images):

- a flat roof of 5 mm plate panels on the casing walls, in three strips across (two side strips and a middle strip) and two sections along the gas flow, split near a column line;
- each panel carries beams along its long edges (two sections, one per edge on the side strips, one beam on the middle strip) and channels across;
- the side strips carry the high-voltage suspension points (support frames with an opening, under the insulator housings), the middle strip the roof inspection doors;
- the roof bears on the casing walls; its column cover plates belong to the interface with the support structure.

## Decision

1. **Pattern and rules `esp.casing-roof`** on existing general capabilities, repeated with `each` over lists the rules compute: the panels (`flat_plate`, named by strip and section), the edge beams and the cross channels (`member`), the support plates (`flat_plate`) and the doors (library components). The record gives the section lengths along the flow, the strip widths and names, the edge sections per strip, the suspension points and the door points; gaps, beam inset, cross pitch and section, clearances and the support plate and opening sizes are ESP design-basis defaults (all assumed).
2. **Cross channels keep clear** of the suspensions and doors on their strip (a clearance along the flow each), so no channel crosses a support plate or a door.
3. **New general capability `openings`:** a round or rectangular opening cut through named parts built earlier, along an axis (here through a panel and the support plate on it).
4. **Section outlines:** an H section can stand on a plate with a flange (centred), a channel can lie with its web on a plate.
5. **In the ESP:** subsystem `roof` on the casing walls' top; the ESP drives the section lengths and strip widths (the split at a column line is an ESP decision); interface `casing-roof`: the roof covers the casing's outer size.
6. **Placeholder designation codes** RF (casing roof) and PN (roof panel).

## Evidence

- Synthetic hot roof: 6 panels, 10 edge beams, cross channels, 4 suspension openings with support plates, 2 doors; 63 checks, 0 failed.
- Confidential reference hot roof (local record, measured from the DWGs): 67 checks, 0 failed; about 18 % lighter than the issued panels, mostly the support frames (a fabricated frame with a larger plate and channels, modelled as one support plate).
- Synthetic ESP with the roof: hopper, casing, both nozzles and the roof built and placed; 117 system checks, 0 failed (about 8.5 minutes).

## Not yet

- The support frame as a fabricated sub-assembly (frame plate, channels, insulation); the insulator housings on it (Sub1002-3).
- The roof door as its own library item (the wall door stands in).
- Column cover plates and flat bars (interface with the support structure); the outer roof and the penthouse.

## Consequences

- A subsystem made of repeated plates and members needs no new capability: rules with list comprehensions compute the lists, `each` builds them.
- The suspension points come from the discharge system's layout once that subsystem exists; until then the record gives them.
