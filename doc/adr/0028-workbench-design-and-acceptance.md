# ADR-0028: Workbench design for CAD and simulation; check verdicts and acceptance rule sets

- **Status:** Accepted (product owner, 10 Dec 2026); slices 1 and 2 implemented (slice 2: ADR-0029)
- **Date:** 2026-12-10
- **Related:** v4 §5.3, §9.1, §9.2, §10.1–10.4, §11.1–11.3, Appendix B, Appendix C.8; ADR-0007, ADR-0008, ADR-0011, ADR-0012, ADR-0013, ADR-0017, ADR-0019, ADR-0021; [mechanical_ai_engineering_platform_spec.md](../mechanical_ai_engineering_platform_spec.md) (the workbench design, v0.1); [workbench-overview.md](../workbench-overview.md)
- **Amends:** ADR-0004, ADR-0020 and ADR-0021 (the verdict `pass_unapproved_criterion` is replaced, decision 3)
- **Code:** `src/iaiep/checks.py`, `src/iaiep/acceptance.py`, `src/iaiep/cad/facts.py`, `src/iaiep/data/acceptance/`, `src/iaiep/ekm/model.py` (`AcceptanceSpec`), `iaiep-build --acceptance`; example `domains/esp/examples/bracket_synthetic.toml`

## Context

The product owner brought a second specification, the *Mechanical Engineering AI Workbench* (v0.1). It describes a
single-user engineering assistant: a canonical CAD representation (CAD-IR), a CAD Change API with working copies and
revisions, stable semantic geometry references, FreeCAD, CalculiX and OpenFOAM workers, approval gates and a Go,
React, PostgreSQL, Qdrant and MinIO stack, with its own roadmap and a bracket as first demonstration.

ADR-0008 makes v4 the only governing document, without mixing. The workbench design is strong exactly where v4 is
thin (how a CAD change is made, revised, checked and approved; how a simulation result is accepted) and conflicts
with v4 and earlier ADRs elsewhere (its stack, its phase plan, CAD-IR as an authority beside the EKM, a demo that is
not ESP). A reviewer also proposed acceptance rules as data (`test_standards.json`); the review settled their
semantics before any code.

## Decision

1. **Standing.** The workbench design is a design input for the CAD and simulation part of IAIEP (v4 §9.1, §9.2,
   Phase 4 brought forward). It ranks below v4 and the ADRs. Adopted:

   | Workbench clause | As adopted |
   |:---|:---|
   | §10 change requests and transactions (typed operation, expected revision, working copy, validation, approval, new revision; a stale proposal is refused) | Slice 2 |
   | §15–16 immutable revisions and artifact lineage (SHA-256, tool versions, inputs) | Slice 2, with the EKM store of ADR-0012 |
   | §8.10 stable semantic geometry references; an ambiguous one stops dependent work | Later slice |
   | §9 parameter-linked drawing dimensions and stale-drawing detection | Later slice |
   | §11.3, §12, §21.3–21.4 geometry checks; simulations accepted only by case-specific numerical and physical checks against benchmarks, never by exit code | Slices 1 and 3 |
   | §13.2, §14 task states and approval gates | Already ADR-0014 |

   Not adopted: the technology stack and deployment (§5–6, §17–18; technology is decided by ADR in the phase that
   needs it, ADR-0008), the roadmap and acceptance criteria (§22–24; v4 §14 and Appendix B govern), the bracket as
   the pilot (the hopper and ESP stay the pilot; the bracket is only a test part, decision 6), and the appended
   "standards portfolio" (standards are adopted only through the standards register, ADR-0011, and licensing,
   ADR-0013).

2. **One model.** CAD-IR is not a second schema. Its concepts map onto the EKM record and the operation plan; where
   the workbench is better, the EKM is extended:

   | CAD-IR (workbench §8) | IAIEP |
   |:---|:---|
   | `id`, project, name | record `uuid`, `id`, designations (ADR-0008) |
   | `parameters` (value, unit, source, expression) | `Parameter`: value, unit, status, source, rule, inputs (Appendix C.4) |
   | `features` (sketch, pad, pocket …) | elements built by general capabilities (ADR-0007); feature-based capabilities for machined parts when a part needs them |
   | `components` | library components |
   | `relationships` | `Relationship` and derived relationships |
   | `drawings_refs` | drawing layout and drawing register (ADR-0016) |
   | `revision`, `validation`, `provenance` | provenance per value; checks in the report; **revisions: slice 2** |
   | `geometry_refs` | **later slice** |
   | rule inputs from geometry | geometry facts of the plan (decision 4) |

3. **Check verdicts.** Every check result has one of `pass`, `fail`, `inconclusive`, `not_applicable` and `not_run`.
   Whether its criterion is approved is a separate field (`criterion_approved`: true, false, or none for checks
   without a criterion to approve, such as "the model matches the plan"); a pass against an unapproved criterion is
   reported as such and is never a plain pass. A check has a severity: a failed `warning` never fails the design but
   is always listed. Changes to existing checks: a wall without a project load and a wall with stiffeners outside the
   method's validity are `inconclusive` (were `pass_unapproved_criterion`, ADR-0021); no stiffeners is
   `not_applicable`; the platform-wide "NOT SIZED" note is `not_run`; unapproved interfaces, rules, assumed values and
   the draft designation policy pass with `criterion_approved = false` (ADR-0004, ADR-0020). `iaiep-build` exits 1
   only when an error-severity check fails; inconclusive checks are printed and counted.

4. **Acceptance rule sets.** IAIEP's machine-readable form of the acceptance rules of a standard, a company rule or a
   test: one TOML file per `id@version`, validated on loading. Not to be confused with the rule packages that derive
   values (ADR-0007) or the design basis, the values a design is made with (ADR-0019).
   - **Rules:** an ID, title, **clause reference** (where the rule is in its source, without its text), severity,
     `applies_when`, `preconditions` and one check of an input against a `value` with its **unit**, or a `factor`
     times another input of the same quantity (`of`).
   - **Inputs and bindings:** every input declares the sources it may come from (`geometry`, `record`,
     `simulation`). The record pins the rule sets and binds each input to one source (a geometry fact `Part.fact`, a
     record parameter, a named simulation result); it never holds a value. A missing binding, a source the rule set
     does not allow (for example a typed-in value for a geometry input) or evidence that belongs to another design
     state (out of date) makes the rule `inconclusive`. Until revisions exist the design state is the SHA-256 of the
     operation plan.
   - **Geometry facts** are derived from the operation plan the worker builds (`iaiep.cad.facts`), never typed in. The
     worker's checks confirm the built solid matches the plan. Measuring on the FreeCAD solid is a later slice.
   - **Order per rule:** `applies_when` (false: `not_applicable`; unknown, including a missing component type:
     `inconclusive`), inputs, preconditions (unknown or not met: `inconclusive`), the check.
   - **Tolerance and units:** each rule set gives a unit and a tolerance per quantity; the platform caps the tolerance
     (length 0.001 mm, dimensionless 1e-6) so that it covers numerical noise (a CAD value of 17.9999999 mm against
     18 mm, a computed limit of 6.300000000000001 mm) and cannot loosen a limit. Values are converted to the
     quantity's unit; a limit without a convertible unit is refused. `>=` and `<=` include the limit.
   - **Versions:** `id@version` pins a version; `id` alone takes the one current version. A superseded version runs
     only when pinned, and the overall result says so. Results cite `TEST-GEO@2.0/GEO-02`.
   - **Overall result** (`acceptance`): `fail` if an error rule fails; `inconclusive` if an error rule is not
     established or **no rule applies** (never a pass); otherwise `pass`; failed warnings and fictional rule sets are
     always named.
   - **Waivers** are records now and a workflow later: rule (`set@version/rule`), design revision, who approved, why
     and expiry. A matching, unexpired waiver is shown next to the failed verdict and **never changes it**.
   - **Test cases** ship with a rule set (`cases.toml`) and run in the test suite.

5. **Licensing and confidentiality.** A rule set derived from a licensed standard is made only after the licence is
   confirmed (ADR-0013). It is kept outside the repository **and outside the AI assistant's workspace**, and given to
   `iaiep-build --acceptance DIR`; the assistant sees verdicts and clause references, not rule text, and such rule
   sets are never sent to a cloud model. Git-ignoring a file is not enough. The repository holds only rule sets
   marked `synthetic` (fictional test data), never for design decisions or compliance claims.

6. **Test part.** A synthetic L-bracket (one bent plate, 80 x 120 mm outside, 100 mm wide, 8 mm, four holes D11),
   built by the general `bent_plate` capability without new geometry code and checked against the fictional
   TEST-GEO@2.0 and TEST-STR@1.0. It sits in the ESP domain package's examples until a general mechanical domain is
   needed. Its flat pattern, volume and verdicts are tested against hand calculations.

7. **Slices.**

   | Slice | Content | State |
   |:---|:---|:---|
   | 1 | Verdicts, acceptance rule sets, geometry facts, bracket, `iaiep-build` wiring | Done |
   | 2 | Revision store and change requests: `set_parameter` with the expected revision, a working copy, checks, approve or discard; facts and simulation results tied to the revision | Done (ADR-0029) |
   | 3 | CalculiX worker: cantilever benchmark against the hand formula; simulation evidence for TEST-STR | Next |
   | 4 | Acceptance rule sets on the ESP parts | Planned |
   | 5 | Geometry facts measured on the FreeCAD solid; semantic geometry references | Planned |

## Consequences

- The bracket builds in seconds: 29 checks, none failed; TEST-GEO passes on the built geometry, STR-01 passes from
  the record, STR-02 and STR-03 are inconclusive without a simulation, so the overall acceptance is inconclusive.
- Reports show approval and severity next to the verdict, for example `pass (warning, criterion not approved)`.
- ESP builds report some walls as `inconclusive` where they reported `pass_unapproved_criterion`; nothing that
  passed now fails.
- Open: whether an inconclusive overall acceptance should give its own exit code (today 0, with the inconclusive
  checks printed); hole facts cover round holes only (slots leave them unestablished); the design state changes with
  the builder version, which is conservative.
