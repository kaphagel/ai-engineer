# ADR-0023: Inlet and outlet nozzles, open casing ends, and records built in a local frame

- **Status:** Accepted (product owner, 4 Dec 2026: "follow the reference drawings"); slice A (outlet nozzle) built, slices B and C (inlet nozzle) next
- **Date:** 2026-12-04
- **Related:** v4 §9.1, Appendix C.7; ADR-0007 (capabilities, rules as data), ADR-0019 (design basis), ADR-0020 (system records), ADR-0021 (stiffener check), ADR-0022 (arrangement); reference deliveries Sub1014-1 (inlet nozzle), Sub1014-2 (outlet nozzle), Sub1002-5 (casing details), confidential
- **Code:** `src/iaiep/cad/transform.py`, `EkmRecord.build_frame`, `Component.when`, shell wall `when`, `face_pattern` `clip_to_plate`, `edge_members` `orientation` (`leg_up`), section kind `flat_bar`; pattern and rule package `esp.outlet-nozzle`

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
5. **Slice B, inlet chamber** (next): the chamber body as horizontal sections along the reference's outer-wall profile, open to the casing, with the box seat and roof, horizontal stiffeners and the door; interface `inlet-casing`.
6. **Slice C, transition** (next): a general round-to-rectangle sheet-metal transition with its developed flat pattern (triangulation), the angle-ring flange and the splitter vanes.

## Evidence (slice A)

- Synthetic outlet nozzle: 68 parts (8 panels, 56 stiffeners, 4 frame angles), FreeCAD 59 checks, 0 failed; sub-assemblies as in the reference (identical top and bottom panels, mirrored side panels).
- Confidential reference outlet nozzle from its drawings (local record, not committed): 59 checks, 0 failed, about 17 % lighter than the issued arrangement; not yet modelled: the hip angles, the plates connecting the nozzle to the ESP columns and some flat bars.
- Synthetic ESP: the casing inside the ESP has side walls only and no end door; the outlet nozzle on its open end; interfaces hold, the GA lists the outlet nozzle with its drawing number.
- The standalone hopper, casing, screens and the reference designs are unchanged.

## Consequences

- An equipment part whose natural axis is not vertical is data on the same capabilities.
- A subsystem may differ inside a system (open ends) by values the system drives, not by a second record.
