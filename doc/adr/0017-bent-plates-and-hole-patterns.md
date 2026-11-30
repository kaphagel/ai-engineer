# ADR-0017: Bent plates and hole patterns

- **Status:** Accepted for the concept prototype (product owner, 30 Nov 2026); the bend rule is an open assumption
- **Date:** 2026-11-30
- **Related:** v4 §9.1, Appendix B (F-1, F-2), Appendix C.3; ADR-0005 (plan of general operations), ADR-0007 (capabilities, no equipment code), ADR-0015, ADR-0016 (D-13 flat patterns); E-02

## Context

The next subsystem after the hopper is the inlet gas distribution screen (Sub1008-1 of the reference delivery, confidential). It is mostly sheet metal: long channels bent from thin plate with rows of large round holes, small bent clips, hooks bent back by 180°, baffles and flaps. The plan could only describe flat plates (a planar outline swept along its thickness), and openings were one prism cut each. A screen plate has more than a hundred holes; one boolean per hole is too slow, and the flat pattern of a bent part cannot be read off a single planar face. The open hopper item "protective cover as one bent plate" (PROJECT_STATUS, level indicator) needs the same thing.

The product owner chose a narrow first slice (30 Nov): one screen plate end to end, checked against the reference part drawing, before the screen as a whole; parts from other deliveries shown later as referenced envelopes; an assumed K-factor, documented as open.

## Decision

1. **Plan schema 6: `bent_plate`.** A plate bent along straight lines is a *walk* on one of its faces in a section plane (origin, x and y axes): straight legs (tangent-to-tangent lengths) and signed bends between them (positive: towards the thickness), one inner radius and thickness, swept along a direction by a length. A walk handles any bend angle up to 180° (hooks) and mixed bend directions; corners measured to virtual sharps are converted by the capability. The worker builds the exact section from lines and arcs.
2. **Holes on the flat pattern.** A bent plate carries round holes at (u along the length, v across the developed width). They must lie inside one straight leg (validated). The worker cuts them all in one boolean; the flat pattern and the 3D cut use the same coordinates.
3. **Flat pattern by K-factor.** Developed width = sum of the legs + per bend |angle| x (inner radius + K x thickness). The DXF has the developed rectangle (layer CUT), one CIRCLE per hole (CUT) and one LINE per bend centre line (BEND), and its label says the K-factor is assumed.
4. **Capability `bent_plate`** (`iaiep.cad.build`): one part per element, from data: legs as tangent lengths or to the sharp corners of the walked face (`legs_measured = "mould"`), placement by origin or by `anchor` (a leg's centre at a point), hole grids per leg (offsets across the leg from its centre, positions along the length, each a value, a list or runs `{start, pitch, count}`). No screen code.
5. **Checks** (independent: the platform's `iaiep.cad.sheet` and the worker's `iaiep_worker.sheet` are separate implementations): the solid's volume, holes included, and bounding box against the platform's closed-form section; BOM counts and masses; each bent plate's DXF has every hole and bend line and the developed size the platform calculates itself.

### Open: the bend rule (E-02)

K = 0.33 is a rule of thumb for steel bent with an inner radius about equal to the thickness. It is **not** a company rule. It is an `assumed` parameter in every record that bends plates, so `design.assumed_values` reports it as not established, and every drawing note and DXF label says so. It must be replaced by the company's bend rule (a bend table, or K per material, thickness and radius) before any flat pattern is used for cutting. Until then the DRAFT marking (Appendix C.6) stays.

## Progress

**30 Nov 2026: first slice built.** Worker template `weldment` 0.10.0, builder 0.10.0. Synthetic screen plate (`domains/esp/examples/screen_plate_synthetic.toml`: a channel with 142 holes and two 180° hooks): 54 checks, 0 failed. The confidential reference record of the company's C screen plate: 54 checks, 0 failed. Its length and hole pattern match the part drawing exactly; the developed width and the plate mass are about 1 % below it. That gap is larger than any K-factor can explain. It closes if the web dimension on the drawing is an inside dimension, which is a question for the engineering owner, together with the bend rule and the hook blank length.

Not yet: slots and other hole shapes (suspension plates), arrays of parts without a shell host (plates side by side, baffles in a grid, flaps), parts from other deliveries as referenced envelopes, true-shape views of bent parts, dimensions on part drawings, and the hopper protective cover as one bent plate.

## Consequences

- Sheet-metal parts become data on a general capability, like the hopper's panels; the screen, the hopper cover and later subsystems reuse it.
- Every flat pattern of a bent part depends on the open bend rule; changing K changes developed widths, DXFs and masses, and is traceable through the parameter's provenance.
- Plan schema 6 is required by the worker; older plans are refused (no backwards compatibility, ADR-0008).
