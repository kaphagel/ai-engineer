# ADR-0023: Inlet and outlet nozzles, open casing ends, and records built in a local frame

- **Status:** Accepted (product owner, 4 Dec 2026: "follow the reference drawings"); slices A, B and C built (6 Dec 2026); the plates connecting the nozzles to the ESP columns wait for the support structure
- **Date:** 2026-12-04
- **Related:** v4 §9.1, Appendix C.7; ADR-0007 (capabilities, rules as data), ADR-0019 (design basis), ADR-0020 (system records), ADR-0021 (stiffener check), ADR-0022 (arrangement); reference deliveries Sub1014-1 (inlet nozzle), Sub1014-2 (outlet nozzle), Sub1002-5 (casing details), confidential
- **Code:** `src/iaiep/cad/transform.py`, `EkmRecord.build_frame`, `Component.when`, shell wall `when`, `face_pattern` `clip_to_plate` and `plates`, `edge_members` `orientation` (`leg_up`), section kind `flat_bar`; slices B and C: list comprehensions in rule expressions, `src/iaiep/cad/folded.py` (folded plates, plan op `folded_plate`, plan schema 8, worker template 0.13.0), capabilities `level_members`, `corner_members` and `round_to_rectangle`, shell walls that vanish and reflex-corner mitres (`mitre_with`), `split_suffixes`, reserved mark prefixes; patterns and rule packages `esp.outlet-nozzle`, `esp.inlet-nozzle`

## Context

The ESP of ADR-0022 had a hopper and closed casing walls. A real ESP has an inlet nozzle (inlet chamber) that brings the flue gas from the inlet duct to the full casing cross-section, and an outlet nozzle that collects it again; the casing's ends are open to them. The product owner asked to add both, following the reference delivery's design, with the same level of detail as the hopper: panels, stiffeners, flanges, flat patterns, drawings, interfaces and checks; the ducts beyond the nozzle flanges are not part of the ESP.

The reference (read locally, confidential):

- **Outlet nozzle:** a truncated pyramid of stiffened 5 mm plate panels from the ESP frame's outlet opening to a smaller, centred rectangular outlet flange with an angle frame; the walls are split into two panels along the gas flow; angle stiffeners along the slopes, ending at the hips; plates connecting it to the ESP columns.
- **Inlet nozzle:** gas from above through a round flange and a round-to-rectangle transition made of two developed plates (with gussets, an angle-ring flange and splitter vanes), a box seat and a sloped roof, then a tall chamber whose side walls are vertical and whose outer wall slopes down in several plates to the bottom of the casing opening; open towards the casing; stiffened panels, an inspection door.
- **Casing ends:** open; the nozzles are welded to the ESP frame there.

## Decision

Build the nozzles as data on general capabilities, in three slices.

1. **Records built in a local frame.** `EkmRecord.build_frame` (x and y axes, origin, in the record's frame) lets the elements be built as if the shell's axis were vertical; at the end of the build every part, cut and keep-out region is turned into the record's frame (`iaiep.cad.transform.Rigid`, also used by the arrangement). The shells stay in the local frame. The outlet nozzle is built like a pyramidal hopper with z along the gas flow and turned so the gas flows in +x.
2. **General additions found on the way:**
   - section kind `flat_bar`;
   - `face_pattern` layouts with `clip_to_plate` (a stiffener beside a narrower top edge ends where it leaves a tapering plate through its side edge, as on the reference);
   - `edge_members` `orientation`, with `leg_up` for an angle flange frame on a sloping edge (one leg in the edge plane outwards, one standing at the inner edge, clear of the plate below, as the reference's frame);
   - an angle `web_up` outline;
   - `when` on a shell wall (an open side) and on a component (placed only when true);
   - `face_pattern` ignores layouts of a wall kind the shell does not have (an open side).
3. **Open casing ends.** The casing record's end walls and its end-wall door carry `when = casing_closed_ends`; the standalone example keeps them closed, the ESP drives `casing_closed_ends = false`.
4. **Slice A, outlet nozzle:**
   - rule package and pattern `esp.outlet-nozzle` (levels, sections, panel split; shell with top, bottom and side walls; angle frame at the flange; flat-bar stiffeners along the slopes);
   - stiffener layouts and the frame profile as ESP design-basis defaults (assumed);
   - synthetic record `outlet_nozzle_synthetic.toml`;
   - in the synthetic ESP: a subsystem driven by the casing's inside end, placed on the casing's outlet end, with the interface `casing-outlet` (opening = casing inside end, casing end open);
   - placeholder designation codes ON, IN, TR, FR.
5. **Slice B, inlet chamber** (built):
   - rule package and pattern `esp.inlet-nozzle`: the record gives the outer-wall profile (depth from the casing's end plane and height, bottom first; its top point is the box seat's outer wall), the straight width, the box seat and the opening; the rules compute the chamber's sections (casing end open, flares, straight sides, outer wall), the roof's sections from the box's inner wall to the top of the opening, the box seat and the stiffener levels (every bend and equal steps between, not wider than the spacing);
   - the straight sides start where the outer wall passes the flare start, in general inside a plate: the rules add that height as a section level (`interp`), and the shell lets a wall vanish below it;
   - three shells: chamber, roof (meeting the box: `mitre_with`) and box seat; stiffener rings on every chamber wall (`level_members`, heavier `bend_profiles` on the outer wall's bends possible), interrupted at the door; ribs on the roof (`face_pattern`); posts in the corners between straight sides and flares (`corner_members`); the door on a flare;
   - in the synthetic ESP: subsystem `inlet` on the casing's inlet end, interface `inlet-casing`, the inlet depth on the GA.
6. **Slice C, transition** (built): the general capability `round_to_rectangle` makes a transition from a rectangle (the box seat's top) to a circle in two halves split at the middle of two opposite sides, developed by triangulation (a fan of triangles at each corner, one triangle per side). Each half is a **folded plate**, a new plan part: planar facets of the inner face folded along shared edges (away from the thickness only); the platform unfolds it exactly into its flat pattern with fold lines (DXF layer BEND), the worker builds every facet thickened along its normal and a mitred wedge along every fold, fused into one solid. The platform checks its volume independently (thickened facets plus wedges; 0.2 % tolerance, the wedges overlap near a fan's apex) and its DXF (unfolded size, one fold line per fold). The transition is trimmed flush at the flange plane and stands on the box seat, whose top plates are trimmed at the base plane; a flat ring flange in two halves with its bolt holes (none on a seam) and a stiffener on each corner's fan complete it. Splitter vanes and the small gussets are not modelled.
7. **Outlet follow-ups** (built): hip members along the four hips (`corner_members`, split at the panel joint).
8. **Found on the way:** the worker gives its own items the mark prefixes P, F, K and A; a profile with one of them shared marks with them in the ESP parts list (the outlet frame used F; the arrangement's mass check failed). The plan now refuses these prefixes for profiles and tubes; the nozzle frames use E.

## Evidence

- Synthetic outlet nozzle: 68 parts (8 panels, 56 stiffeners, 4 frame angles), FreeCAD 59 checks, 0 failed; sub-assemblies as in the reference (identical top and bottom panels, mirrored side panels).
- Confidential reference outlet nozzle from its drawings (local record, not committed): 59 checks, 0 failed, about 17 % lighter than the issued arrangement; not yet modelled: the hip angles, the plates connecting the nozzle to the ESP columns and some flat bars.
- Synthetic ESP: the casing inside the ESP has side walls only and no end door; the outlet nozzle on its open end; interfaces hold, the GA lists the outlet nozzle with its drawing number.
- The standalone hopper, casing, screens and the reference designs are unchanged.
- Slices B and C, synthetic inlet nozzle: 91 checks, 0 failed (chamber, roof, box seat, transition of two folded plates with a 24-hole flange, rings, roof ribs, corner posts, door). Synthetic outlet nozzle with hips: 64 checks, 0 failed. Synthetic ESP with both nozzles: every subsystem and the arrangement without failures (see `doc/PROJECT_STATUS.md`).
- Confidential reference inlet nozzle (local record, not committed): 91 checks, 0 failed; about a third lighter than the issued arrangement, mostly the plates connecting it to the ESP columns (about a quarter of the issued mass), then the transition's gussets and vanes and the heaviest joint sections. The reference transition's flat pattern is larger than a development of the drawing's overall sizes gives; its plates are not in the delivered 3D model, so the cause is open (an offset circle, or another height).
- Confidential reference outlet nozzle with hip angles: about 15 % lighter than issued, mostly the plates connecting it to the columns.

## Not yet

- Plates connecting the nozzles to the ESP columns (inlet: the connecting plates between the rings and the columns; outlet: gussets and plates at the casing end): they belong to the interface with the support structure, which is not modelled yet.
- The transition's splitter vanes and gussets; the heaviest joint sections of the reference chamber (wide-flange beams).

## Consequences

- An equipment part whose natural axis is not vertical is data on the same capabilities.
- A subsystem may differ inside a system (open ends) by values the system drives, not by a second record.
