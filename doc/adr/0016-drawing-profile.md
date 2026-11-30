# ADR-0016: IAIEP drawing profile for the concept prototype

- **Status:** Accepted for the concept prototype (product owner, 29 Nov 2026); values that depend on E-03 stay assumed
- **Date:** 2026-11-29
- **Related:** v4 §6.4, §9.1, Appendix B (F-1, F-2, F-5, F-6), Appendix C.3, C.6 (E-03, E-05), Appendix C.7; ADR-0001, ADR-0005, ADR-0011, ADR-0013, ADR-0015

## Context

v4 sets formats (Appendix C.3) and acceptance criteria for drawings (F-1, F-5, F-6) but no drawing standard. The ISO drawing profile of spec v3.0 lapsed with ADR-0008. The company's CATIA template, numbering and revision scheme are not available, and IAIEP is a concept prototype: it needs its own drawing standard, based on standards most European steel fabricators already use.

The company reference delivery (confidential, `doc/drawings/`, read locally) shows the expected content of a hopper general arrangement drawing: two A1 sheets (ISO 5457) in first-angle projection, four elevations, a top view and an isometric view, about 25 lettered sections and details at 1:5 to 1:50, weld symbols in the ISO 2553 style (fillet welds by throat thickness, double-sided, intermittent, site welds, `TYP` and notes in the tail), general requirements (weld quality level, general tolerances), and a parts list by sub-assembly in which every item points to its own drawing. A profile built on the same standards makes generated drawings comparable with it item by item (F-1).

## Decision

IAIEP drawings follow this profile. "Use" means the conventions of the standard as the basis of IAIEP's own drawing standard; no text, tables or figures of a standard are copied into the repository, and no drawing claims conformance (ADR-0013 conditions; the standards are not licensed to the project). Editions are in the standards register (ADR-0011).

| # | Topic | Basis | IAIEP rule |
|:---|:---|:---|:---|
| D-1 | Sheets | ISO 5457 | A4 to A0 landscape, border, grid reference zones and centring marks; the smallest sheet on which the views fit at their scales. A drawing may have several sheets ("sheet n of m"). |
| D-2 | Title block | ISO 7200 | ISO 7200 data fields filled from the plan's drawing definition; the document status field is always "DRAFT – NOT FOR FABRICATION" (Appendix C.6). Rights notice in the ISO 16016 style. |
| D-3 | Projection | ISO 5456-2 | First-angle projection, symbol in the title block. |
| D-4 | Scales | ISO 5455 | Preferred reduction scales (1:2, 1:5, 1:10, 1:20, 1:50, 1:100, 1:200). The main scale is in the title block; every view at another scale states its own under its label. |
| D-5 | Lines, views, sections, details | ISO 128 series | Line types and widths per ISO 128; sections by lettered cutting planes ("Section A-A"), details by lettered circles ("Detail C"), labels and scales under the view; letters I, O and Q not used. |
| D-6 | Lettering | ISO 3098 | Type B, vertical (FreeCAD's ISO font). |
| D-7 | Dimensions | ISO 129-1 | Millimetres without unit; reference dimensions in parentheses; critical dimensions come from the plan's drawing definition and are checked against the model (no hand-placed values). |
| D-8 | Weld symbols | **ISO 2553 (system A)** | Fillet welds by throat thickness `a`; arrow and other side by the reference line; double-sided, intermittent (length and spacing), weld-all-round and site-weld symbols; process, quality and notes such as `TYP`, seal weld, gas tight or NDT in the tail. One general weld note per drawing (a default throat thickness "unless otherwise specified") is allowed; every weld that differs gets a symbol. Welds are data in the plan (joint, type, size, side, length and spacing, workshop or site), never drawn by hand. |
| D-9 | Weld quality | EN ISO 5817 | Quality level in the general requirements; **level C assumed** until E-03 is decided. Execution class (EN 1090-2) and welding quality requirements (EN ISO 3834) are E-03 and are not stated on the drawing until decided. |
| D-10 | General tolerances | EN ISO 13920 | For welded structures; **class B (lengths and angles) and F (straightness, flatness, parallelism) assumed** until E-03 is decided. ISO 2768-1 only for machined features, if any. |
| D-11 | Parts list and item references | ISO 7573, ISO 6433 | Columns: item, quantity, drawing or reference number, description, specification or material, mass. Items by fabrication sub-assembly (ADR-0015), each pointing to its own drawing; bought-in items with their library reference. Item numbers in circles with leader lines (balloons). |
| D-12 | General requirements block | (this profile) | Generated from data: read together with the parts list, general tolerances (D-10), weld quality (D-9), default weld (D-8). Values whose decision is open are shown as assumed in the report, and the drawing stays DRAFT. |
| D-13 | Drawing set | (this profile) | General arrangement drawing (elevations, top view, isometric, sections, details, parts list by sub-assembly, general requirements), one drawing per fabrication sub-assembly, and DXF flat patterns for every cut plate (Appendix C.3). Part drawings for parts that cannot be made from a flat pattern alone. |
| D-14 | Numbering and revisions | (this profile, interim) | Drawing number from the EKM record (interim form `<project>-<unit>-<sequence>`, for example `P0000-HOP-0001`; at most 22 characters with the suffix, the width of the title block field); sub-assembly drawings `<number>-A<n>`. Revision letters A, B, C … while DRAFT; numeric revisions 0, 1, 2 … only after release, which stays disabled (Appendix C.6). Replaced when a company or customer scheme applies (E-05). |
| D-15 | Model as master; drawing scope | ISO 16792, ISO 29845 | One 3D model per record is the master; every drawing is generated from it and never drawn separately. Each drawing has a **scope**: one node of the product structure (the record, a sub-assembly or a part), and shows only that node's parts. A part may appear in several drawings (general arrangement, its sub-assembly, its own drawing): that overlap is intended, the part keeps one UUID. Each parts list shows the node's **direct** children and points to their drawings. Sub-assemblies may be **nested** (a lower part containing bottom panels; ADR-0015 amendment). Items from another delivery or the library are referenced by their drawing number, not redrawn. |
| D-16 | Drawing register and document kinds | IEC 61355-1 | Every record has a generated drawing register (drawing number, revision, kind, scope node UUID) and delivery list; document kinds follow IEC 61355-1 classes. A change to a part identifies the drawings to reissue through the scope UUIDs (v4 §7.2). |
| D-17 | Levels | (this profile) | Drawings per **subsystem** (one record, one sub-delivery: general arrangement, sub-assembly and part drawings) first. An **ESP general arrangement** follows when an ESP record places several subsystem records connected by interfaces (gap G-4, Phase 2): its model assembles the subsystem models and its drawing is a view of that model, with the subsystems as referenced items. |

Rules for all items:
1. Every drawing element comes from the plan's drawing definition, which is generated from the EKM record, rules and pattern data; corrections are made there, never by editing the drawing (F-1).
2. Each item has an automatic check where it can be checked from the PDF, DXF or native model (as today for title block, status marking, dimensions and parts-list numbers).
3. A rule changes only by ADR; this ADR and Appendix C.7 are updated together.

## State on adoption

Built: D-1 (one sheet, ISO 5457 FreeCAD template, sheet chosen automatically), D-2, D-3, D-4 (one scale per drawing), D-6, D-7 (critical dimensions from data, checked), D-11 partly (overview parts list by sub-assembly with sub-assembly drawing numbers, uncommitted ADR-0015 work; no balloons), D-13 partly (overview drawing and DXF flat patterns), D-14 numbering.

Missing, in Phase 4 (ADR-0005 step 4, ADR-0007), brought forward by the product owner on 29 Nov: one PDF per drawing scope from the same model, nested sub-assemblies and the drawing register (D-15, D-16); several sheets; sections and details with their own scales (D-4, D-5); weld data in the plan and weld symbols (D-8); general requirements block (D-9, D-10, D-12); balloons (D-11); sub-assembly and part drawings (D-13); the geometry those views must show (conveyor, corner plates, fabrication details); the ESP level (D-17, after G-4).

## Amendment (29 Nov 2026, evening): drawing scope, register and levels

The reference hopper delivery has one general arrangement, sub-assembly drawings (some nested: a lower part made of bottom panels, each with its own drawing), part drawings and a delivery list; the inspection door is drawn in its own delivery and only referenced. In 3D-first CAD (CATIA, NX, Tekla and others) such a set is generated from one model. D-15 to D-17 record that, on ISO 16792 (digital product definition: the model is the master), ISO 29845 (document types) and IEC 61355-1 (document kinds for plants and equipment).

## Progress

**30 Nov 2026: sections, details and several sheets (plan step 2.1; D-1, D-4, D-5).** The pattern may define
section and detail views with their own scales. Sections are lettered first, details follow, and I, O and Q are
skipped. The worker packs additional views onto further ISO 5457 sheets, labels every section/detail and scale,
adds the sheet count to the title block, and exports and checks one PDF per sheet before the platform merges it into
one PDF per drawing scope. The synthetic hopper uses two A2 sheets for the general arrangement and the casing
example and reference hopper must be rerun to check the new sheet layout. Sub-assembly views still need dimensions,
true panel views and an improved sheet/scale choice.

**30 Nov 2026: one model, many drawings (plan step 2.0; D-15, D-16).** The worker draws one page per scope from the same model and exports each as its own PDF (`<drawing number>.pdf`): the general arrangement of the record and one assembly drawing per sub-assembly item (identical sub-assemblies share one drawing, "REQUIRED n OFF"). Each parts list shows the scope's direct children, nested sub-assemblies with their drawing numbers (ADR-0015 amendment). `iaiep-build` writes the drawing register and delivery list (`register.json`, `register.md`: drawing number, revision, kind, scope node UUIDs, the UUIDs of the parts on the drawing, file and hash; delivery list of the general arrangement's items; sub-drawing list of the nested ones). IEC 61355-1 class codes are not assigned (placeholder, E-05). New checks: `drawing.register` (one general arrangement, every sub-assembly in exactly one drawing, numbers unique, PDFs present), `drawing.parts_lists` (direct children, recomputed from the plan), `native.drawing_pages` (each page's own number and its parts list numbers), `title_block.fits`, one `drawing.A<n>` check per sub-assembly drawing; `pdf.status_marking` on every PDF. Interim numbers shortened to `<project>-<unit>-<sequence>` so that `-A<n>` fits the title block (D-14). Synthetic hopper: 11 drawings, 105 checks, 0 failed.

Not yet: dimensions on sub-assembly drawings, views normal to a panel (true shape), part drawings (D-13, step 2.4), and a sheet and scale choice that avoids large empty sheets (step 2.1).

## Consequences

- F-1 and F-5 are reviewed against this profile and the reference drawing; differences from the reference that the profile allows (company tolerance document, company title block) are not findings.
- Weld symbols need a new plan concept (weld joints) and the worker's TechDraw weld symbol support; both are general, not hopper code (ADR-0007).
- E-03 decides D-9 and D-10; until then they are assumed values with a source, as for other open engineering decisions (Appendix C.4).
- If a customer or the company later prescribes a drawing standard (E-05), it replaces the affected items by ADR.
