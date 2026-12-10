# ADR-0032: One source of truth for the ESP: the revision store, named values and the design model

- **Status:** Accepted (product owner, 10 Dec 2026); implemented
- **Date:** 2026-12-10
- **Related:** v4 §5.2, §5.3, §10.1–10.4, Appendix C.1, C.2, C.4; ADR-0012 (EKM store, Phase 2), ADR-0019 (design basis), ADR-0020 (system records), ADR-0029–ADR-0031 (revisions, connected changes)
- **Amends:** ADR-0029 decision 4 (the store becomes authoritative), ADR-0020 (a system's subsystem files in the store are `<subsystem>.json`)
- **Reviewed by:** the chief-engineer agent (plan, 10 Dec): go with changes; its six objections are answered below
- **Code:** `src/iaiep/authority.py`, `src/iaiep/export.py`, `src/iaiep/revisions.py` (`bundle`, system assessment), `src/iaiep/cad/checks.py` (`hidden_values`), `src/iaiep/ekm/model.py` (`Pattern.parameters`), `iaiep-build`/`iaiep-system --store`, `iaiep-change checkout|export`; tests `domains/esp/tests/test_authority.py`, `test_design_model.py`, `test_esp_system.py`, `tests/unit/test_cad_checks.py`

## Context

The product owner wants an ESP that other agents can check and suggest changes to, with one source of truth for the
whole structure, and the system solid before more features. Three things stood in the way: a design existed both as
the repository file and as revisions in the store, with nothing keeping them equal; design values were hidden as
numbers in element arguments, placements and expressions, where no change request, trace or company value could
reach them; and an agent had to compose patterns, design basis, rules and drives itself to know what the design is.

## Decision

1. **The revision store is authoritative.** Default `store/` (git-ignored), or `--store` / `IAIEP_STORE`. Until the
   Phase 2 EKM store (ADR-0012) replaces it, it is backed up like `data/reference/`. Repository records are **seeds**:
   they start a design; after its baseline, approved changes live only in the store (one way).
   - `iaiep-build` and `iaiep-system` build an input only if it is not under revision control (a seed or a new
     design), or if it is a form the store vouches for: the current revision; a part of a system as stored or as the
     system resolves it (with the values the system drives into it); an open change's working copy. Anything else is
     refused before the CAD worker, with what to do instead. One function decides (`iaiep.authority.check`).
   - Without a store the tools say so on every run; tests always use an empty store of their own.
   - `iaiep-change checkout` writes a record to a file, a system to a directory (`system.json` and
     `<subsystem>.json`, the names a baseline gives them) that builds as it is.
2. **Every design value has a name.** A number may stand in element arguments only for construction bookkeeping
   (frame axes, direction, normal, wall edge, bent-plate leg) or as zero for a reference position (origin, anchor
   point, centred row, no inner radius); inside expressions only 0, 1, 2, 0.5 and list indices. Everything else is a
   record parameter, or, in a pattern, a **pattern parameter** (new: defaults a record may override), marked assumed
   when it is a construction allowance whose company value is open. Densities use `material_density_kg_m3`; a K-factor
   comes from the bend table (ADR-0019). The check `design.hidden_values` fails a record that hides one.
   - Moved: 45 hidden numbers in the synthetic records and 6 patterns, now 31 named values and `material_density_kg_m3` (bend angles, guide notch, door and level-indicator
     positions, offsets, stiffener minimum lengths, interruption margins, end clearances, keep-out inset, cut-out
     allowance, frame extensions, the roof opening factor, four densities, a K-factor), and the confidential
     reference records locally. Gate: the geometry of all 34 example, system and reference records is unchanged
     (plan fingerprints), and the reference hopper still builds to `355e7a2c…`.
3. **The design model for agents.** `iaiep-change export UUID` writes one generated, read-only JSON file of the
   resolved design at a revision (default: the current one): every value with unit, status, source and its
   `change_target` (or, for a derived or driven value, `change_instead`: the values a person sets behind it); every
   part with UUID, designation, material, mass and bounding box; geometry facts; interfaces with each constraint's
   verdict; every check with verdict, `criterion_approved`, severity and `not_run`; the CAD result or `not_run`; the
   revision number and hashes; and a summary that says what is not evidence. A system is assessed as `iaiep-build`
   assesses each part before the CAD worker (all rule checks, designations, catalogue selections, named values, the
   structural check, acceptance) plus its interfaces. Agents propose change requests against `change_target` with the
   export's revision; an export of an older revision is refused by `expected_revision` (ADR-0029).
4. **Confidentiality.** The export is written under the store and carries the data classification. A design that is
   not public is exported only with `--confidential`. Whether an agent may send an export to a cloud model is the
   model-routing policy's decision (Appendix C.1, C.2; the company has not yet approved a provider for confidential
   data), not the export's.
5. **Not now:** the rapping drive and the inlet screen stay outside the synthetic ESP until their interfaces are
   known (ADR-0027 keeps them open; the inlet chamber question is open). The synthetic ESP has 7 subsystems; it is
   not the entire ESP (discharge system, insulators, penthouse are missing).

## Answers to the review

| Objection | Answer |
|:---|:---|
| A build guard on "UUID has revisions" refuses the platform's own builds and misses parts | The guard vouches for the resolved forms and open working copies, and finds parts through their systems |
| An authoritative, unversioned store can be lost or committed | `store/` is git-ignored, the backup duty is stated, a missing store is reported on every run |
| The export must not let unproven results look passed | Verdict, approval, severity, not-run and the CAD state are carried; the summary says what is not evidence; the export builds on the system report and assessment, not a new representation |
| Hidden values: severity, expressions, placement | A test and a failing check; constants inside expressions and placements are found; part geometry is in record or pattern parameters, only conventions in the design basis |
| Do not invent interfaces | Rapping drive and inlet screen wait |
| No real-data evidence | The reference hopper was baselined, checked out and rebuilt to the same geometry signature; a copy off by 1 mm is refused |

## Consequences

- An agent reads one file to know the whole ESP (742 parts, 86 checks at revision 1) and changes it only through a
  change request a person approves.
- After a baseline, the seed in the repository no longer builds; build a checkout.
- Open: the file store has no locking against two writers beyond exclusive revision directories; the export is
  about 0.5 MB for the synthetic ESP; the drawing revision index still does not follow the revision (ADR-0029).
