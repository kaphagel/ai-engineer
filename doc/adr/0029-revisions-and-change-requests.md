# ADR-0029: Revisions and change requests (workbench slice 2)

- **Status:** Accepted (product owner, 10 Dec 2026); implemented; extended to systems of records by ADR-0030; the store is authoritative since ADR-0032
- **Date:** 2026-12-10
- **Related:** v4 §7.2, §10.2, §10.3, §11.2, AD-08, AD-12; ADR-0012 (EKM store), ADR-0014 (organisation, human approval), ADR-0028 (workbench design, decision 7, slice 2); workbench design §10, §14, §16
- **Code:** `src/iaiep/revisions.py`, `src/iaiep/cad/change.py` (`iaiep-change`); tests `domains/esp/tests/test_bracket_changes.py`, `tests/integration/test_hopper_pipeline.py`

## Context

ADR-0028 adopted the workbench design's change control: nobody edits an approved design; a change is a typed request
made against the revision it expects, tried on a working copy, checked and then approved or discarded. v4 requires
revisions distinct from identity (§10.2), human approval at defined gates (§11.2, AD-12) and changes managed as
engineering events (§7.2). Until now a record was a file that anyone could edit and rebuild.

The EKM store is PostgreSQL (ADR-0012), but its schema belongs to Phase 2 and does not exist yet.

## Decision

1. **Revision.** An approved state of one record: a number (1, 2, …), its parent, the record's source data as
   canonical JSON with its SHA-256, the design fingerprint (SHA-256 of the operation plan, ADR-0028), the change it
   came from, who approved it and when, its checks and, when built, the CAD result (exit code, failed and
   inconclusive checks, output file hashes, FreeCAD version, geometry signature). Revision 1 is the **baseline**,
   checked and approved like a change.
2. **Change request.** `schema_version`, `id` (UUID), `record` (the record's UUID), `expected_revision`,
   `description`, `rationale`, `proposed_by` (a member, person or agent), `operations` and `preserve`. The first
   operation is `set_parameter`: the parameter must exist and must not be derived (change its inputs instead); a
   parameter with a unit needs a unit, converted to the parameter's unit; the value's type must match (number, list of
   numbers, text, yes/no). The changed parameter becomes `specified` with the change request and rationale as source.
   `preserve` names parameters (given or derived) that must not change; each gives a check. Further operations
   (workbench §10.2) are added when a part needs them.
3. **Transaction.** `propose`: refuse if `expected_revision` is not the current revision (no stale or merged
   changes); apply the operations to a working copy; derive, plan and check it (rule constraints, designations,
   acceptance rule sets, preserved values) and, unless `--no-cad`, build it with the FreeCAD worker; write a report of
   changed parameters (given and derived), changed parts (by UUID, with fields and mass) and changed verdicts.
   `approve`: refuse unless the approver is a **person holding `approval.grant`** in the organisation (ADR-0014), the
   base revision is still current, the working copy is unchanged since it was checked, no error check failed and the
   CAD build succeeded; then commit the next revision. Inconclusive checks do not block approval; they are in the
   report the approver reads and in the revision. `reject`: discard the working copy. A failed or rejected change
   never touches the current revision.
4. **Storage until Phase 2: files.** `STORE/<record uuid>/revisions/NNNN/` (record and revision, written once,
   read-only), `changes/<id>/` (open working copies), `approved/<id>/` (the working copies that became revisions),
   `log.jsonl` (audit: baseline, proposed, approved, rejected, refused). Every read verifies the record's hash, so a
   file changed after approval is detected. A revision number is created with an exclusive directory creation, so two
   approvals cannot both become the same revision. The store moves to the PostgreSQL EKM store (ADR-0012) in Phase 2;
   the models (`Revision`, `ChangeRequest`, `Proposal`) are its schema.
5. **Evidence and revisions.** Checks and acceptance verdicts are stored with the revision and its design fingerprint;
   a waiver's `design_revision` is that fingerprint (ADR-0028). Simulation evidence (slice 3) will carry it too.
6. **Scope.** Single records. System records (ADR-0020) are refused; their subsystem records are changed one by one. *Amended by ADR-0030:* a system record is revised together with its parts, and a change that breaks an interface cannot be approved.

## Consequences

- `iaiep-change baseline|propose|approve|reject|history|checkout` on the bracket: an agent may propose but not
  approve; 8 → 10 mm gives revision 2 with the 181.8 mm flat pattern, revision 1 stays and rebuilds to its stored
  fingerprint; a request against revision 1 is then refused; holes of 14 mm fail TEST-GEO GEO-02 and cannot be
  approved.
- Open: a drawing's revision index does not yet follow the record's revision; impact analysis beyond one record
  (v4 §7.2) needs the EKM store; approval by electronic signature and the organisation in PostgreSQL rather than the
  file are Phase 2; changes that touch elements or components (not only parameters) need more operations.
