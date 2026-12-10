# ADR-0031: Robust connected changes: "used in", cause tracing and suggestions

- **Status:** Accepted (product owner, 10 Dec 2026); implemented
- **Date:** 2026-12-10
- **Related:** v4 §7.2, §10.1, §10.2, §11.2; ADR-0013 (no copied standard tables), ADR-0019 (design basis), ADR-0020 (system records), ADR-0028 (acceptance), ADR-0029 (revisions), ADR-0030 (connected changes)
- **Code:** `src/iaiep/revisions.py` (`systems_of`, parts of a revision, `connected_impact`, suggested requests), `src/iaiep/cad/dependencies.py`, `src/iaiep/suggest.py`, `src/iaiep/impact.py` (directed links, `PartCheck`), `src/iaiep/ekm/model.py` (`Selection`), `src/iaiep/cad/checks.py` (`selection_checks`), `src/iaiep/data/design-basis/synthetic-fasteners.toml`; tests `domains/esp/tests/test_connected_changes.py`, `domains/esp/tests/test_esp_changes.py`

## Context

ADR-0030 left three limitations: a record changed on its own was not checked against the systems it belongs to; a
part's own failing rule was reported without the values that could fix it; and the system could say *which* parts
must change but not *to what*. The product owner asked to remove them and to make sure the mechanism holds for more
complex equipment than the bracket assembly. Testing on the synthetic ESP (7 subsystems, 742 parts, system drives,
rule derivations, 10 interfaces) exposed two more faults in ADR-0030's analysis: rule derivations were followed
backwards (from an output to the rule's other inputs), and derived values were listed as "may be affected" although
the rules recompute them.

## Decision

1. **"Used in".** Every revision of a system lists its parts (subsystem ID → record UUID). The store answers "which
   system is this record part of" from the systems' current revisions, so there is no separate index to drift.
   - A part of a system is baselined and changed only through the system; a request to the record alone is refused
     with the system and subsystem to use. So the interfaces are always checked.
   - A record is part of one system. A design used in several places needs its own identity per place (or a library
     item, ADR-0007).
   - A record that has its own approved revisions joins a system only as its current approved revision; from then on
     its history continues in the system.
2. **Cause tracing.** For a part's failing error check the values that could fix it are traced
   (`iaiep.cad.dependencies`), generally:
   - a rule constraint: its inputs; a catalogue selection: its values; an acceptance rule: its bound inputs;
   - a derived value is replaced by its inputs, transitively, down to the values a person sets (a value the system
     drives leads to the system value);
   - a geometry fact by **local sensitivity**: each given numeric value is nudged by 1e-4 (relative), the plan
     rebuilt and the facts compared. No capability needs annotating, so this holds for any part the builders make. It
     is local: a value that does not move the fact near the current design (the larger of two distances of which the
     smaller counts) is not reported.
   The traced values join the impact analysis as values that must change, so the chain continues from them.
3. **Directed links.** Interfaces connect values both ways; a rule derivation or a system drive only from its inputs
   to its output. "May be affected" lists only values a person sets; derived values are passed through.
4. **Catalogues.** A record may declare that some of its values are one row of a design-basis table
   (`[[selections]] table, columns`). A check (`design.selection.<table>`) fails when they are not a row, with the
   table's status as the approval of the criterion. The repository has only a **synthetic** fastener catalogue
   (`iaiep.synthetic-fasteners`, invented values, ADR-0013); a company catalogue replaces it as a design-basis file
   (ADR-0019).
5. **Suggestions** (`iaiep.suggest`) for an incomplete change set, offered and never applied:
   - candidates: another catalogue row (all its values together), the other side of an `a == b` constraint, or the
     nearest value of a single number (0.5 mm, 0.5 deg, 1 for counts, else 1 %). Interfaces are cheap to test, so
     their values are scanned step by step (up to 2000 each way, which also finds narrow windows such as "equal
     within a tolerance"); a part's own check rebuilds the system per test, so its values are searched by doubling
     and bisection, which assumes a threshold;
   - candidates are screened cheaply (an interface on its values; a rule or catalogue check by resolving without
     geometry) and the survivors compared on the whole system: fewest failing error checks, then smallest relative
     change;
   - one fix per round; a value once decided (by the engineer or a previous round) is not changed again, so the search
     cannot undo itself; the engineer's values are never changed; lists other than `a == b` and simulation results
     are left open and named;
   - a proposal that is not complete gets a `suggested-request.toml` (the engineer's operations plus the suggested
     ones, each with its reason) to review and propose; `iaiep-change impact … --suggest` shows the same.

6. **Accepted suggestions stay marked** (product owner, 10 Dec). The suggestion is a heuristic (fixed steps, the
   smallest change wins), so its values must never look like engineering decisions. In `suggested-request.toml` every
   suggested operation carries `suggested = "<reason>"`. When proposed and approved, such a value is stored as
   `selected` with the rationale "suggested by the system (heuristic, ADR-0031): <reason>; accepted in change request
   <id> by <member>", while the engineer's own values stay `specified` (Appendix C.4). The proposal report lists the
   suggested values in their own section, "review each". An engineer who decides a value personally removes the
   `suggested` line. Not yet done (on purpose): showing alternatives per broken item, and company preferred-value
   tables instead of fixed steps.

## Consequences

- Bracket assembly: from the engineer's two decisions (13 mm holes at 28 and 72 mm) the suggestion completes the M12
  joint: screws M12 × 40 (a catalogue row, not a thinner plate), nuts, washers, the plate's holes and positions.
- Synthetic ESP: widening it by 200 mm breaks the roof's frames-on-panels rule; the trace leads to the roof values a
  person sets and the suggestion (a narrower frame plate) completes it in about 4 s; moving the structure's suspension
  pipes is followed across the structure-collecting interface to the collecting hangers; a driven value is refused at
  the part and a part is refused outside its system.
- Open: the suggestion's choice is a heuristic, not an optimum, and its steps are not company rounding rules (a
  design-basis rounding table would replace them); lists (for example hole positions) are not searched; local
  sensitivity misses a value that only matters after a larger change; a geometry fact measured on the CAD solid
  (ADR-0028 slice 5) would be traced the same way.
