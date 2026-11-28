# ADR-0008: Adopt the v4.0 system description as the only governing document

- **Status:** Accepted
- **Date:** 2026-11-28
- **Related:** [IAIEP_System_Description_v4.0.md](../IAIEP_System_Description_v4.0.md) (all sections, Appendices B and C), ADR-0006, ADR-0007
- **Code:** `src/iaiep/ekm/` (was `src/iaiep/edm/`), `src/iaiep/designation.py`, `src/iaiep/cad/plan.py` (plan schema 3), `workers/freecad/iaiep_worker/` (weldment 0.4.0), `domains/esp/src/iaiep_esp/hopper/ekm.py`, `domains/esp/src/iaiep_esp/data/designation-policies/esp-draft.toml`

## Context

The product owner wrote a new system description (v4.0). It makes the platform a standards-based virtual engineering organisation: SysML v2 for requirements and system architecture, IEC 81346 for identification and structuring, ISO 10303-242 (AP242) for product definition, an Engineering Organisation Model (EOM) for the company and an Engineering Knowledge Model (EKM) that connects everything through persistent UUIDs. Its phase plan starts with architecture validation (Phase 0) and the organisation (Phase 1); the ESP pilot is Phase 3 and CAD is Phase 4.

The repository followed the comprehensive specification v3.0. Its Phase 1 feasibility prototype had produced the ESP hopper pipeline (EDM, rules as data, component library, general CAD capabilities, FreeCAD worker), the requirement-analysis skill runner and the TSD importer.

The product owner decided (28 Nov): no mix of the two documents and no backwards compatibility; v4 governs. The existing code is refactored now to the v4 concepts (EKM naming, persistent UUIDs, reference designations) and then frozen until Phases 3–4. The measurable go/no-go criteria are kept as v4 phase acceptance criteria. Work restarts with v4 Phase 0.

## Decision

1. **Governing document.** `doc/IAIEP_System_Description_v4.0.md` (converted from the product owner's docx; the docx and spec v3.0 are in `doc/archive/`) is the only governing document. Its version labels say 4.0 (the docx said 3.0 in places). Two appendices were added on adoption:
   - Appendix B: phase acceptance criteria F-1 to F-7 and GE-01 to GE-08 with their phases (F-3 in Phase 3, the rest in Phase 4) and a go/no-go checkpoint after Phase 4.
   - Appendix C: the decisions the code relies on that v4 does not contradict, with their old IDs: D-15 data classification and confidential data, D-16 model routing, D-04 exchange formats, parameter status, S-01 skill packages, E-01 to E-05 plus the new E-06 (IEC 81346 designation policy).

   Everything else in v3.0 lapses: its phase plan, walking skeleton, technology register (PostgreSQL, NATS, SeaweedFS and the like), messaging design, drawing standard profile and open questions. They are re-decided by ADR in the v4 phase that needs them. ADR-0001 to ADR-0007 remain valid records of what was built and why; their spec section numbers refer to the archived v3.0.

2. **Phase 0 – architecture validation** starts now, as time-boxed spikes in `spikes/`, each closed by an ADR:

   | Spike | Question | Evidence |
   |:---|:---|:---|
   | P0-1 SysML v2 environment | Which SysML v2 modelling environment and API (for example the SysML v2 pilot implementation, SysON, a Systems Modeling API server) can hold the requirements and system structure, be read and written from Python and be validated automatically? | The synthetic hopper requirements (requirement-analysis output) and the ESP system breakdown expressed in SysML v2 textual notation, validated by the tool, read back through the API; effort and gaps recorded |
   | P0-2 IEC 81346 designation policy | Which editions and parts, classification tables and aspect conventions apply, and how do they relate to the designation systems the company and its customers use (RDS-PP, KKS or own)? | E-06 answered by the engineering owner; a reviewed policy replaces the draft policy file |
   | P0-3 AP242 toolchain | What does FreeCAD 1.1.4 write (schema identifier, today `AP242DIS`; assembly structure; names; can the persistent UUID travel with the part), what is lost, and does CATIA import it? | AP242 files of the synthetic hopper checked with an independent reader and imported into CATIA (a first look at F-2) |
   | P0-4 EKM technology | Where do EKM records, the UUID registry, revisions and relationships live, and how is impact analysis (§7.2) queried (relational with JSON, graph, RDF)? | The hopper EKM record and its derived relationships loaded into the candidate stores; a change-impact query compared |
   | P0-5 Standards edition register | Which editions of SysML v2, IEC 81346 and ISO 10303-242 are used, and which are licensed? | `doc/standards-register.md` |

   Phase 0 ends when every spike has its ADR. Phase 1 (EOM) follows.

3. **Existing code** is refactored once to the v4 concepts and frozen as input for Phases 3–4 (hopper pipeline, worker, rules, library) and Phase 3 (requirement analysis, TSD importer). Frozen means: kept green in CI, no new features until its phase.

4. **EDM becomes EKM.** The Engineering Design Model is the first form of the EKM (§5.2): `iaiep.edm` → `iaiep.ekm`, `Edm` → `EkmRecord`, schema version 2. An EKM record holds one engineered object (for example one hopper): its identity and designations, parameters with status and provenance (Appendix C.4), elements built by general capabilities, placed library components and relationships. Storage and the links to SysML v2 and AP242 follow from P0-1, P0-3 and P0-4.

5. **Persistent identity (§10.1, AD-08).**
   - Every EKM record, library item and hopper input set has a `uuid`, written once (UUID version 4) and never derived from a name.
   - An element or component may carry its own `uuid`; this preserves its identity when it is renamed. Without one, its UUID is derived as UUIDv5 of the record UUID and `element:<id>` or `component:<id>`, so the identity is stable for as long as the name is, and re-runs give the same identities (F-6, GE-07).
   - A generated part's UUID is UUIDv5 of its owner's UUID (element or component) and `part:<name>`; for a component's parts the name is taken without the component ID it starts with, so an explicit component `uuid` keeps its parts' identities through a rename.
   - The sizing file of a project gives the UUID of the hopper it sizes; the base case's UUID is not reused.
   - Plan schema 3 requires a unique `uuid` on every part. The worker stores it on the FreeCAD object (property `IaiepUuid`) and lists the part UUIDs on every BOM item.

6. **Reference designations (§6.2, AD-05)** are attributes of objects, not identities.
   - Aspects and prefixes: function `=`, product `-`, location `+`, type `%`. A designation is one or more levels, each the prefix followed by a code of letters and a number (for example `-HP1-SH1`).
   - An EKM record has absolute designations per aspect. Elements and components have designations relative to the record; their full designation is the record's designation of the same aspect followed by their own. A generated part carries the full product designation of its owner (`reference_designation` in the plan), and the worker stores it (property `IaiepReferenceDesignation`) and lists it on the BOM.
   - Codes are checked against a **designation policy** named by the record (`designation_policy`). The ESP policy `esp.designation-draft` holds IAIEP placeholder codes; it is **not** an IEC 81346-2 classification and makes no compliance claim. It is replaced when E-06 is decided (P0-2).

## Consequences

- One document governs; code comments and skills refer to v4 sections, Appendix B/C IDs and ADRs only.
- The hopper and casing outputs are unchanged in geometry, BOM quantities and drawings; they now carry identities and designations. The regression plans still match.
- No backwards compatibility: EDM files (schema 1), input sets without `uuid` (case schema 1) and plans of schema 2 are refused.
- Derived element UUIDs change when an element is renamed; give the element an explicit `uuid` to keep its identity across a rename.
- The draft designation codes may change completely after E-06; designations are therefore not yet printed on drawings.
- The F-3 evidence (requirement analysis on the synthetic case) and the hopper evidence (82 checks) remain valid as early evidence for Phases 3 and 4; they are not a go/no-go result.
