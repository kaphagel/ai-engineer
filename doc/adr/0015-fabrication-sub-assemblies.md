# ADR-0015: Fabrication sub-assemblies

- **Status:** Accepted
- **Date:** 2026-11-29
- **Related:** v4 §9.1, §10.1, Appendix B (F-1, F-2, F-5); ADR-0005 (plan, `group` operation), ADR-0007, ADR-0008, ADR-0016 (D-11, D-13)

## Context

The reference general arrangement drawing lists the hopper by fabrication sub-assembly (top panels, wall panels, lower part, bracing, covers, conveyor, bought-in items), each with its own drawing. Our overview drawing listed every single piece in one flat parts list. The drawing set (ADR-0016, D-13) and a usable parts list (D-11) need the sub-assemblies as data. ADR-0005 had reserved a `group` operation for this; ADR-0007 gave every element an `assembly` name but nothing used it.

## Decision

1. **A part's sub-assembly comes from its owner.** Every element and component has `assembly`:
   - a name: all its parts form, or join, the sub-assembly of that name
   - `{zone}`: each part joins the sub-assembly of the plate it stands on, and a plate standing on itself (a shell panel) starts one. In the hopper this makes every panel, with the beams, stiffeners, supports, brackets and welded nozzle parts on it, one sub-assembly.

   An element's optional `assembly_description` describes the sub-assemblies it starts when they do not stand on a plate of the same name (for example "Bracing frame"). Bought-in items are always delivered loose.
2. **Plan schema 4** has a list of sub-assemblies (ID, persistent UUIDv5 from the record UUID and `assembly:<id>`, description) and an `assembly` per part. The plan refuses a part naming an unknown sub-assembly, an empty sub-assembly, and a bought-in item inside one.
3. **The worker groups identical sub-assemblies** (same part marks and quantities) into one item of the overview parts list, with a quantity and its own drawing number `<drawing number>-A<n>`. Parts in no sub-assembly are listed loose by mark. The hand of mirrored sub-assemblies is not compared yet. The report lists every sub-assembly's own parts until the sub-assemblies have their own drawings (ADR-0016 D-13).
4. **Checks:** `bom.assemblies` recomputes the grouping from the plan and the BOM marks, independently of the worker's grouping (sub-assemblies listed, their parts, quantities, loose parts); `bom.assemblies_mass` compares item masses and the overview total with the BOM; `native.assembly_drawing_numbers` checks that every sub-assembly drawing number is on the drawing page (in the native file, because the PDF holds the parts list text as outlines; ADR-0001 finding 17).

## Consequences

- The `group` operation of ADR-0005 is not needed: grouping is a property of the parts, not an operation.
- Generator `esp.hopper` 0.12.0, builder `iaiep.ekm-build` 0.4.0, worker template `weldment` 0.5.0; regression plans updated (only the new `assembly` fields; geometry unchanged).
- Sub-assembly drawings, the parts list layout of ADR-0016 (D-11) and mirrored hands follow with the drawing set.

## Amendment (planned 29 Nov 2026, evening; built 30 Nov 2026)

Sub-assemblies must nest (ADR-0016 D-15): the reference hopper's lower part is a sub-assembly made of bottom panel sub-assemblies, each with its own drawing. Planned: a sub-assembly may name its parent sub-assembly; the overview parts list shows the top level, each sub-assembly's parts list its direct children; UUIDs and grouping of identical sub-assemblies as today.

**Built (30 Nov):** a record or pattern declares nested sub-assemblies (`[[assemblies]]`: `id`, `description`, `contains` = patterns matched against the other sub-assembly IDs); the builder refuses a declaration that matches nothing and a sub-assembly in two parents. Plan schema 5 gives every sub-assembly a `parent` (refused: unknown parent, nesting in itself, a sub-assembly with neither parts nor children). Identical sub-assemblies are those with the same direct parts and, recursively, the same nested sub-assemblies. The general arrangement lists the top-level items, every sub-assembly drawing its direct children (ADR-0016 D-15). The hopper pattern `esp.hopper-trough` 0.3.0 nests the bottom tier's panels in the "Hopper lower part", as in the reference delivery. Check `bom.assemblies` recomputes the nested grouping; `bom.assemblies_mass` compares the general arrangement's total with the BOM.
