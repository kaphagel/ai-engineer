# ADR-0020: System records: an ESP record that drives its subsystems and checks their interfaces

- **Status:** Accepted (product owner, 4 Dec 2026: build a minimal ESP-level record now, as files); first interface built
- **Date:** 2026-12-04
- **Related:** v4 §5.2 (EKM relationships), §6.1 (SysML v2 parts and interfaces), §7.2 (change and impact), §10.1, Appendix C.4, C.7 (ESP general arrangement after subsystems are connected); gap G-4; ADR-0007, ADR-0008, ADR-0012, ADR-0016, ADR-0019
- **Code:** `src/iaiep/cad/system.py` (`iaiep-system`), `Subsystem` and `Interface` in `src/iaiep/ekm/model.py`, rule package `esp.arrangement`, example `domains/esp/examples/esp_synthetic.toml`

## Context

Every subsystem record (hopper, casing walls, inlet screen) was sized on its own. The synthetic hopper's top was 8000 x 3800 mm while the synthetic casing above it was 9000 x 5000 mm, and nothing noticed. The relationship kind `interfaces_with` existed but was unused (G-4). To generate deliverables for a whole ESP, the sizes the subsystems share must come from one place, and the places where subsystems meet must be checked. The product owner decided on 4 Dec to build a minimal version now, as files, and move it to the Phase 2 EKM store later.

## Decision

1. **A system record is an EKM record** (same schema, identity, designations, parameters, design basis and rule packages) with two more lists:
   - `subsystems`: an ID, the subsystem record's file (relative to the system record) and `drives`: values the system sets in the subsystem, as a value or an `=expression` on the system's values.
   - `interfaces`: an ID, the subsystems it connects (`between`), a description, `constraints` (expressions; a subsystem's value is written with its ID as prefix, `hopper.top_length_outside_mm`, the system's own values without one), a source and an approval flag (default not approved).
2. **Driving values top-down.** A driven value replaces the subsystem record's own value of the same name. The replacement is never silent: the value gets status `derived` with the rule `system <id>: drives <subsystem>.<name> = <expression>` and its inputs, and the system report lists the record's own value it replaced. Inside a system, the system is the authority for the values it drives; a subsystem record meant only for a system may leave them out.
3. **Interfaces are checked bottom-up**, on the subsystems' final values after their own rules and design basis, so an interface also catches a subsystem that does not follow the system (for example a value that is not driven, or a subsystem rule that changes it). An unapproved interface that holds is reported as `pass_unapproved_criterion` (since ADR-0028: `pass` with `criterion_approved = false`), a broken one fails. The interfaces become `interfaces_with` relationships of the system record.
4. **`iaiep-system SYSTEM --out DIR [--build]`** resolves the system and writes, per subsystem, the record with the driven values (`records/<id>.json`, buildable by `iaiep-build`), and `system.json` / `system.md` (system values with provenance, driven values with what they replaced, the interface checks, the system's rule constraints and any subsystem rule that fails, the designation check). With `--build` it builds every subsystem with `iaiep-build` into `<id>/`. `iaiep-build` refuses a system record.
5. **Classification:** a subsystem may not be classified above its system (Appendix C.1); such a system is refused.
6. **First use:** the synthetic ESP (`esp_synthetic.toml`, one chamber, one field, one hopper) holds the field length and width, the casing height and plate thickness. The rule package `esp.arrangement` (draft) derives the hopper's outer top from the field size and the casing plates; the casing walls get the field size directly. The interface `hopper-casing` checks that the hopper's outer top edge lies on the casing's outer wall faces, within `interface_tolerance_mm` (design basis, platform level, 1 mm assumed).

**Evidence (4 Dec):** `iaiep-system esp_synthetic.toml --build` resolves 3 system checks (0 failed) and builds both
subsystems in FreeCAD in about 3.5 minutes: the hopper is identical to its own build (geometry signature `3e2bf42c…`,
134 checks), the casing at the ESP's size 7990 x 3790 mm gives 57 checks (signature `380d0410…`); all 0 failed.

## Not yet (next steps on this mechanism)

- **Placement and an ESP general arrangement** (Appendix C.7): each subsystem's origin and orientation in the ESP frame, derived from the interfaces, then one model of the ESP assembled from the subsystem models and a GA drawing of it.
- **Repeated subsystems:** an ESP has a hopper per field and chamber; subsystems with `each`, with identities derived from the system's UUID.
- **Designations:** subsystem designations under the system's (`-EP1-HP1`); today each subsystem keeps its own absolute designation.
- **From the TSD:** the ESP code gives field lengths and widths; a system record from the TSD importer (Phase 3).
- **Impact analysis** (v4 §7.2) across the system: which subsystems, drawings and checks a change of a system value reaches.
- **MCP:** system records are not yet served by the MCP server.
- The concept maps onto SysML v2 (a system part with subsystem parts, interfaces as connections with constraints) and AP242 (an assembly of the subsystem products); without licensed standards this stays a concept-level mapping (ADR-0013).

## Consequences

- The sizes the subsystems share have one source per system; a change of the field size resizes the hopper and the casing together, and the interface proves they still meet.
- Subsystem records stay buildable on their own; inside a system the system's values win, visibly.
- The interface constraints are as good as their data: the hopper-to-casing rule and tolerance are synthetic assumptions until the engineering owner states the company detail (E-02, E-03).
