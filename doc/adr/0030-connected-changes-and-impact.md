# ADR-0030: Connected changes and impact analysis

- **Status:** Accepted (product owner, 10 Dec 2026); implemented for system records of one domain; open points resolved and the analysis corrected by ADR-0031
- **Date:** 2026-12-10
- **Related:** v4 §7.2 (change and impact analysis), §10.2 (baselines of several objects), §11.2; ADR-0020 (system records, interfaces), ADR-0028 (acceptance), ADR-0029 (revisions and change requests)
- **Code:** `src/iaiep/impact.py`, `src/iaiep/revisions.py` (bundles, `connected_impact`), `src/iaiep/cad/system.py` (`resolve_system_data`, `interface_env`), `iaiep-change impact`; examples `domains/esp/examples/bracket_assembly_synthetic.toml` with `wall_plate_`, `screws_`, `nuts_` and `washers_synthetic.toml`; tests `domains/esp/tests/test_connected_changes.py`

## Context

In real designs a change to one part forces changes to the parts connected to it, often along a chain: larger holes
in a bracket need larger screws, which need other nuts, washers and holes in the plate it is bolted to; the taller nut
then needs a longer screw. v4 §7.2 asks the platform to find the affected items and propose them, without declaring
everything downstream invalid; the engineer decides. ADR-0029 revised single records only, so a bracket change could be
approved while its screws no longer fitted.

The connections already exist as data: a system record (ADR-0020) names its parts and the interfaces between them,
each a set of constraints on the parts' values.

## Decision

1. **Connections are the system record's.** Parts are linked through interface constraints, the values the system
   drives into them, and the rules that derive one value of a part from others. No equipment knowledge: a joint, a
   flange or a hopper-to-casing seam are all interfaces.
2. **Impact analysis** compares the system before and after a change and reports:
   - **broken** interfaces (held before, fail now), each with the values that could restore it ("change at least one
     of");
   - **parts that must change**: the parts owning those values. A system rule among them (for example a clearance) is
     offered apart: changing the rule is a deliberate decision, not a fix;
   - **failing in the parts themselves**: the parts' own error checks (rules, acceptance) the change makes fail, since
     fixing them can change further parts (for example larger holes too near the edge must move, and the plate's
     holes must follow);
   - **may be affected**: part values connected further along the chain, breadth first through the links, with the
     path. The chain runs through part values only; a system rule ties many parts together and would mark them all.
     These are for review, not declared invalid.
3. **One change for the whole chain.** A system record is revised together with its parts: the revision data is a
   bundle of the system record and its subsystem records, and a change request names a part's value as
   `<subsystem>.<name>`. A change that breaks an interface, or makes a part's own check fail, cannot be approved; the
   engineer extends the same request with the follow-on changes the report names, step by step, until every
   interface holds. Approval commits one revision of all parts together, so the parts can never be approved in
   states that do not fit.
4. **What-if without a store:** `iaiep-change impact SYSTEM.toml --set PART.NAME=VALUE[UNIT] ...` prints the same
   analysis; exit code 0 when nothing is broken.
5. **CAD:** every part of a system that has geometry is built with the values the system drives into it; parts that
   are values only (here the screws, nuts and washers) are not built.
6. **Test case:** the synthetic bracket bolted to a support plate with screws, nuts and washers, five parts and six
   interfaces with invented joint rules. Going from M10 to M12 takes six steps: holes; screws; nuts, washers and plate
   holes; screw length; hole positions (the bracket's edge-distance rule); the plate's hole positions. Each
   intermediate step is refused with the parts to change; the sixth is approved as revision 2 of all five parts.

## Consequences

- An engineer, or an agent proposing, is told which connected parts must change and why, before anything is approved.
- All parts of a system use the system's domain content in a change request (one domain per system for now).
- Open: a record changed on its own is not checked against the systems it belongs to (change it through its
  system; an index of "used in" needs the EKM store, Phase 2); the analysis does not yet see links inside geometry
  (which parameters a geometry fact depends on), so a part's failing acceptance rule is reported, but its cause is left
  to the engineer; suggesting values (for example the M12 nut height from a catalogue) needs a component library of
  fasteners.
