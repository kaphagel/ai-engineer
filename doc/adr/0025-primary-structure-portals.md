# ADR-0025: Primary structure: portals inside the casing at the column lines

- **Status:** Accepted (product owner, 7 Dec 2026: "lets continue with sub 1002-4", slice A; column lines from the fields); slice A built
- **Date:** 2026-12-07
- **Related:** v4 §9.1, Appendix C.7; ADR-0007 (capabilities, rules as data), ADR-0019 (design basis), ADR-0020 (system records), ADR-0022 (arrangement), ADR-0023 (nozzles), ADR-0024 (hot roof); reference delivery Sub1002-4 (primary structure), Sub1002-1 (casing walls), Sub1019 (collecting suspension, carried by the roof girders), confidential
- **Code:** pattern and rule package `esp.primary-structure`; `section(name, field)` in rule expressions (`iaiep.rules.expressions.HOST_FUNCTIONS`, `EkmRecord.functions`); ESP rules `casing-inside-length` and `column-lines`; worker template 0.13.1 (flat plates grouped by thickness and material too)

## Context

The collecting plates hang from suspension beams on the roof girders of the primary structure, and the nozzles' and the roof's open connection details wait for its columns (ADR-0023, ADR-0024 "Not yet"). The reference primary structure, read from its PDFs and measured from its DWG files:

- a **portal at every column line**: at the casing's inside ends and every field boundary (three fields, four portals);
- the portals stand **inside the casing**: H-section columns whose outer flanges lie on the side walls' inner faces (the wall plates are welded to them; the walls' horizontal stiffeners run on outside);
- a **roof girder** under the roof between the columns: a web plate, a flat-bar top flange, a channel underneath, vertical flat-bar stiffeners; the hot roof lies on the girders and the casing walls;
- **bracing**: pipe stays at two levels and a V of two pipe diagonals in each of three bays, bolted through gussets; foot plates at the hopper break line, where the support structure (Sub1058) continues below;
- the end portals also carry gable panels (the end walls above the nozzle openings).

## Decision

1. **Pattern and rules `esp.primary-structure`** on existing capabilities (`member`, `flat_plate`), repeated with `each` over lists the rules compute: per portal the columns, foot plates (the columns' footprint), girder web, flanges and stiffeners on both sides of the web, stays at the inner bracing levels, a V of diagonals in every bay. Each portal is one sub-assembly; identical portals are one item with one drawing.
2. **The rules lay the portals out from the record's column lines**, the casing's inside width and height and design-basis values (all assumed): column, stay and diagonal sections, largest bay height, brace gap, girder depth, web, flanges and stiffeners, foot plate thickness. Bays: the fewest equal bays not higher than the largest. Diagonals keep the brace gap from the columns, the stays, the girder and each other (constraint: the gap covers the stay's and the diagonal's radii).
3. **The end portals stand inside the casing's ends** by half a portal's width, so the nozzles keep the end planes (ADR-0023). The reference's end columns are centred on the end lines; the nozzle connection to them is the open interface.
4. **Rules may read catalogue sections:** `section(name, field)` is a host function the record gives its rules as well as its element arguments, so the layout follows whatever sections the design basis names (clear width between columns, portal width).
5. **In the ESP:** the fields are a list (`field_lengths_mm`); the ESP's rules derive the casing's inside length and the column lines from them (product owner: positions computed from the fields). Subsystem `structure` on the casing's bottom level, driven with the column lines and the casing's inside width and height; interface `casing-structure`: the portals fill the casing's inside width and height, the column lines span its inside length.
6. **Found on the way:** the worker gave plates with the same flat pattern but another thickness one mark (the reference girder's top and bottom flanges); the BOM mass check failed, rightly. Flat plates are now grouped by thickness and material as well (template 0.13.1), as bent and folded plates already were.
7. **Placeholder designation codes** PS (primary structure), PO (portal), CO (column), GI (girder).

## Evidence

- Synthetic primary structure (three portals, two fields of an invented ESP): 57 checks, 0 failed; one portal drawing for the three portals.
- Synthetic ESP with the structure: hopper, casing, both nozzles, hot roof and portals built and placed; 130 system checks, 0 failed (no part of any subsystem overlaps another).
- Confidential reference primary structure (positions, levels and girder measured from the DWGs, sections from the parts lists): 57 checks, 0 failed; about 16 % lighter than issued: the mid portals about 10 % (gussets, bolts, the girder's channel modelled as a plate, the stays' end plates, the columns' ends above the roof), the end portals without their gable panels.

## Not yet

- Slice B: the gable panels of the end portals.
- Slice C: the connections that waited for the columns (the nozzles' connecting plates, the roof's column cover plates) and the bearing of a later collecting suspension on the girders.
- Gussets, bolted joints and the columns' ends above the roof; the support structure below the break line (Sub1058).

## Consequences

- The ESP's field layout now drives a subsystem's positions; a hopper per field and the collecting system can use the same column lines.
- Every rule package may depend on section sizes; a record changing a section moves the layout with it.
