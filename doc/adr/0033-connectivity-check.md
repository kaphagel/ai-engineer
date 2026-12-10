# ADR-0033: The built design is one body: the connectivity check and the joints it made us model

- **Status:** Accepted (product owner, 10 Dec 2026: "model all four joint elements now"); implemented
- **Date:** 2026-12-10
- **Related:** v4 §7 (verification), Appendix B (F-1, F-6), Appendix C.8; ADR-0007 (equipment as data), ADR-0019 (design basis), ADR-0020/0022 (systems, arrangement), ADR-0028 (verdicts), ADR-0031 (cause tracing), ADR-0032 (one source of truth)
- **Code:** `src/iaiep/cad/connectivity.py`; `cad/facts.py` (`structure_gap_mm`), `cad/dependencies.py` (trace of `model.connected.*`), `cad/cli.py`, `cad/system.py` (`arrangement.model.connected.*`), `revisions.py` (assessment, impact), worker template weldment 0.15.0 (`_connectivity`); capability `joint_strips` (`cad/members.py`), truss end plates in `spans`; tests `tests/unit/test_connectivity.py`, `domains/esp/tests/test_esp_system.py`, `test_esp_changes.py`

## Context

An engineering manager's remark, "Truss-1-upper is not connected to the hopper wall", could not be answered: no check
anywhere asked whether a part is joined to anything. The worker reported overlaps at connections (copes are not
modelled) but never a part that touches nothing. A bounding-box comparison was inconclusive on sloped walls.

## Decision

1. **Check: the parts form one body.** Parts within the joint tolerance count as joined (design basis
   `joint_gap_max_mm`, platform default 1 mm, assumed, so a pass is "passed against an unapproved criterion").
2. **Two steps, one-sided where it must be.**
   - *Plan (no CAD, milliseconds).* Each part's convex hull from its corner points before cuts (a tube circumscribed by
     a 16-gon, a bent plate's legs and bend centres widened by the thickness and radius, a folded plate's faces and
     mitre tips) contains its solid, so the distance between two hulls (GJK) is a **lower bound** of the real gap. A
     body that is apart by hulls is certainly apart: the plan can fail the check, never pass it (`not_run` otherwise).
   - *CAD worker (exact).* The plan sends the pairs it cannot rule out; the worker measures `distToShape` between their
     solids (a solid inside another counts as touching), skipping pairs already joined through others. Only this can
     pass the check. A separate body's gap is the measured distance where the worker measured it, else the hull bound.
3. **Where the verdict is given.** A single record may legitimately be several bodies joined through another subsystem
   (roof sections on the casing walls, curtains on the portals), so there a separate body is `inconclusive` and names
   the system check. The system's arrangement holds everything that could join it: `arrangement.model.connected.*`
   **fails** for a separate body (`iaiep-system`, and in the assessment of every system change request).
4. **One check per separate body** (`model.connected.<its first part>`), so a change that detaches one more part is a
   new failing check that the impact analysis lists; the trace follows the fact `<part>.structure_gap_mm` by local
   sensitivity (ADR-0031) to the record values that move it. A gap to another subsystem is not traced yet (said so).
5. **Model the joints, do not excuse them.** The product owner chose to model the missing joint elements rather than
   declare unmodelled joints. Each follows the reference drawings:
   - **Hopper truss ends** (`spans`, new truss values `end_plate_thickness_mm`, `end_plate_below_mm`): a connection
     plate in the truss plane from the inner wall face to the web's end, from the shell's top to below the lower
     member; the tubes are slotted over it (the reference GA's detail: site welds, slotted tubes). The plate is a part
     of the wall panel it is welded to (`end_plate_role`), as the reference's top side panel drawing lists it.
   - **Primary-structure diagonals** (rule `gussets`, values `structure_gusset_thickness_mm` 12, `structure_gusset_lap_mm`):
     a gusset at each diagonal end across the brace gap (reference portals: diagonals bolted to gussets).
   - **Outlet nozzle panel joints** (new general capability `joint_strips`): a strip on the outer face over every
     joint of two coplanar panels, lapping both (reference note: gaps covered with plate, seal-welded). The
     hopper's tier beams bridge a widening wall; on a narrowing one the upper panel misses them.
   - **Outer collecting rows** (rules `support-face`, `outer-tube-supports`, `outer-brackets`): a seat plate under each
     outer beam end tube against the nearest portal column's inner face, on the tube's side of the portal (reference
     bracket: seat and two side plates; the side plates are not modelled). The column's face and half width are
     collecting values checked by the `structure-collecting` interface, so a new column section cannot leave the
     brackets hanging silently.
   - **Hinges seated** (rule `hanger-level`, value `collecting_hanger_pipe_radius_mm`, interface-checked): a hook
     bears on its pipe and the beam tube on its hook (gravity), instead of hanging centred with clearance all round.
   - **Level indicator rod**: from the instrument on the flange through the pipe into the vessel (it began at the
     wall's inner face and touched nothing).

## Findings

- The plan step found 20 bodies in the synthetic ESP (742 parts, 0.5 s); after the joints, one body (782 parts).
- The exact step found what the hulls could not: the level indicator rods 31 mm from their pipe, the inner curtains'
  hinges 2.8 mm off their pipes all round, and, through the existing interference check, that the first bracket design
  cut into the girder webs and overlapped at the middle portal. The plan check is necessary, not sufficient.
- A change that keeps every interface equation true but takes the suspension pipes off the girder stiffeners (offset
  150 mm, stiffeners reach 100 mm) was accepted as "closed" before; now its suggestion stays open, the curtains listed
  as joined to nothing and traced to the offset (`test_a_change_that_keeps_the_interfaces_but_detaches_parts_is_not_closed`).
- Hopper build: about 11 s with the exact step; one body of 198 parts.

## Limits (work, not footnotes)

- **Touching is not a joint.** Two parts within 1 mm count as joined whether or not they are welded or bolted: the
  check catches parts that float, not joints that are missing on parts that happen to touch. Declared joints (which
  part is welded or bolted to which, with weld or bolt data) would close this; a data-model change for review.
- Folded-plate hulls are not tested against the real solid (tubes and bent plates are).
- A gap between subsystems is not traced to values yet; the single-record trace is local sensitivity (ADR-0031).
- The joints are simplified: the brackets' side plates, the slots in the truss tubes and the gussets' bolt holes are
  not modelled; masses change accordingly (the reference comparisons will show it).
