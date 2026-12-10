# ADR-0034: Declared joints: which part is welded, bolted or resting on which

- **Status:** Accepted (product owner, 10 Dec 2026); implemented for the hopper pattern and the capabilities' own joints
- **Date:** 2026-12-10
- **Related:** v4 Appendix B (F-1, F-2, F-5), C.4 (selected values carry their reason), C.8; ADR-0007 (equipment as data), ADR-0015 (sub-assemblies), ADR-0028 (verdicts, approval), ADR-0029 (change requests), ADR-0033 (one body)
- **Reviewed by:** the chief-engineer agent (plan, 10 Dec): go with changes; its ten objections are answered below
- **Code:** `src/iaiep/cad/joints.py`; `JointSpec`, `EkmRecord.joints`/`joints_complete`, `Pattern.joints` (`src/iaiep/ekm/model.py`); capability joints in `cad/members.py` (`spans`) and `cad/placement.py`; `Built.joints`; worker template weldment 0.16.0 (`measure`); hopper pattern 0.7.0; tests `domains/esp/tests/test_esp_system.py` (joints), `tests/integration/test_hopper_pipeline.py`; markup template [joint-markup-template.md](../joint-markup-template.md)

## Context

ADR-0033 checks that a design is one body, but counts two parts within 1 mm as joined. A part that only rests
against another, or touches the wrong panel, passes. Nothing said which joints the design has.

## Decision

1. **Joints are declared, part by part.** A pattern (or a record, which may add one or replace one by its ID, never
   drop one silently) has a `[[joints]]` table: `between` two elements or components (the same one allowed),
   optional part `roles`, `kind` (`weld`, `bolt`, `bears_on`: rests by gravity, not rigid; `contact`: deliberate,
   not a joint), `host = "zone"` (the partner is the part's own panel, not any part it touches), `required`
   (false: contacts between the two sides are this joint, but not every part must touch) and a `source`. Every part
   of the first side must be joined: one touching pair cannot pass the whole joint (objection 1).
2. **Joints the capability makes are emitted by it.** Inside one element or component the pairing is construction:
   a truss tube and its end plates, a strut's end plate and the panel(s) at the wall, a nozzle's pipe, flange,
   instrument and rod, a shield's legs, a door's frame. The capabilities record them (`Built.joints`), each with the
   partners it may meet (a strut plate spanning a tier joint: either panel).
3. **Checks** (`model.connected` is unchanged, objection 2): `model.joint.<id>` per joint (from the plan only a
   missing joint is certain; a pass needs the CAD worker's measurement); `model.joined` (only declared joints join
   parts; one check per separate body); `model.undeclared_contacts` (a warning: a joint to declare, or a modelling
   error). A design whose joints are not complete (`joints_complete`) gets `model.joined` **inconclusive**, so no
   pattern passes silently (objection 8).
4. **The worker measures declared pairs in full** (`measure`), not only until they are joined through others; with
   complete joints, every candidate pair, so undeclared contacts are complete (objection 3). Hopper: 13.7 s instead
   of 11 s.
5. **Governance (product owner):** a declared joint whose parts do not touch is an **error**. The engineering owner
   approves joint lists (`approved`; until then a pass is "passed against an unapproved criterion"); agents may
   propose joint changes with a source, which a person reviews as a pattern change; change requests cannot edit
   joints (objection 4). No tool writes declarations from the contact list.
6. **Only `weld`, not `site_weld`:** shop or site follows from the sub-assemblies (ADR-0015, product owner
   confirmed), so it cannot disagree with them (objection 6). `bears_on` is not rigid; later structural models
   must not treat it as a weld (objection 7).
7. **Ground truth before more patterns (objection 9):** the engineering owner marks up the reference hopper's joints
   (template [joint-markup-template.md](../joint-markup-template.md), filled in locally only); the declarations are
   scored against it. Other patterns get joints when their subsystem is next worked on.

## Findings (hopper, synthetic)

- 17 pattern joints and 26 joint checks (the capabilities' included); in the CAD model all pass and all 198 parts are
  joined by declared joints. A stiffener moved onto the panel above still touches the hopper but fails its own-host
  joint; a missing truss end plate fails the joints it was part of (tests).
- Reference hopper (local): every declared joint passes and its 261 parts are joined by declared joints; 89 contacts
  are undeclared, the input for the markup.
- **33 contacts are undeclared** (synthetic): strut end plates against tier beams and stiffeners, and one stiffener pair. Whether
  these are welded is for the markup, not for a guess.
- The four corner support stubs do not meet a top beam (at least 22 mm); they join through their brackets. The
  stub joint is therefore not required; the markup should say how the corner stubs are really joined.
- A `joints_complete` key placed after the element tables in TOML silently became an element argument; it now sits
  at the top of the pattern, and a test checks the flag takes effect.

## Not yet

- Joints between subsystems (on interfaces) need the element-to-part map in the arrangement (objection 10).
- Weld sizes, bolts and weld symbols on drawings (ISO 2553); `bears_on` direction checks; other patterns.
- Scoring against the owner's markup (recall and precision) once it exists.
