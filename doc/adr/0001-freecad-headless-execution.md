# ADR-0001: FreeCAD 1.1.4 headless execution for model and drawing generation

- **Status:** Accepted (spike result; amended 2026-11-19 with Phase 1 worker findings 9–12; 2026-11-23 notes 13–16 from an external reference)
- **Date:** 2026-11-18
- **Related:** spec §12.6, §12.7, §12.8, §1.2 (F-6), D-02, D-25, X-01
- **Evidence:** [spikes/freecad-headless](../../spikes/freecad-headless/)

## Context

The specification requires CAD workers that generate models and drawings without user interaction (§12.6), and identified TechDraw PDF export as a known risk. This spike tested FreeCAD 1.1.4 (official Linux AppImage, Python 3.11.14) in a Debian container with a synthetic hopper.

## Results

| Capability | Mode | Result |
|:---|:---|:---|
| Parametric model (spreadsheet → sketches → ruled loft → plate thickness) | `freecadcmd` | Works |
| Regeneration after parameter change | `freecadcmd` | Works (height 3500 → 4000 mm) |
| Geometry check (valley angle) | `freecadcmd` | Works (50.23°, matches hand calculation) |
| TechDraw page, ISO 5457 A3 template, ISO 7200 title block fields, first-angle projection | `freecadcmd` | Works |
| Projection views and isometric view (hidden-line removal) | `freecadcmd` | Works |
| Dimension placed on a computed view edge | `freecadcmd` | Works (6000.0 mm exact) |
| Save native `.FCStd` | `freecadcmd` | Works |
| STEP AP242 export | `freecadcmd` | Works, with `Part.setStaticValue("write.step.schema", "AP242DIS")` |
| DXF page export | `freecadcmd` | Works for views and dimensions; **the template and title block are not included** |
| SVG and PDF page export | `freecadcmd` | **Not available**: only in `TechDrawGui` |
| SVG and PDF page export | `freecad` GUI binary with `QT_QPA_PLATFORM=offscreen` | Works, **if** the page is shown and the background view computation is awaited (see below) |
| SVG and PDF page export | GUI under Xvfb | Hung; not investigated further because offscreen works |
| Repeatability (two runs, same inputs) | — | Geometry signature and DXF identical; STEP identical except the header timestamp |

## Findings that affect the design

1. **Silent wrong output.** Exporting the PDF immediately after opening the document reported success but produced a page with views missing or misplaced. Views are computed in background threads and must be awaited through the Qt event loop. **An export that reports success is not proof of a correct drawing.** The automated drawing checks of §12.7 are therefore essential, and must include checking that every view has geometry and lies inside the frame.
2. **Container user.** FreeCAD crashes at start-up if the process user has no `/etc/passwd` entry. The worker image must define a non-root user.
3. **Plate thickness on a ruled loft.** `Part::Thickness` fails with the `Intersection` join and works with `Arc`, but `Arc` produces rounded inner corners that do not represent welded plates. The Phase 1 hopper template should model the hopper as **individual plates**. This matches fabrication, gives exact flat patterns directly, and avoids the thickness operation.
4. **Bounding boxes.** `Shape.BoundBox` is not tight on curved faces (6808 mm reported for a 6000 mm part). Geometry checks must use `Shape.optimalBoundingBox()` or exact measurements.
5. **Layout.** At 1:50 the side view extends outside the frame. View placement and scale selection must be computed from view sizes, and checked (§12.7).
6. **Template defaults.** Unfilled title-block fields show template placeholder text ("ST2", "RD"). Company templates must have every field set explicitly, and a drawing check must reject placeholder text.
7. **Fonts.** The SVG output depends on FreeCAD's drawing font (osifont); viewers without it render text wider, so the drawing number overflows its field. The PDF embeds the font and renders correctly. PDF is the issue format (§12.7); SVG is for previews only.
8. **DXF scope.** The DXF page export contains geometry and dimensions but no frame or title block. DXF is therefore suitable for geometry exchange and flat patterns, not as an issued drawing.

Findings from the Phase 1 worker (19 Nov 2026):

9. **GUI deadlock in offscreen mode.** The PDF export hung intermittently, and on some models every time. A native stack trace showed the GUI main thread deadlocked on itself: FreeCAD shows a notification pop-up, the offscreen Qt platform logs "This plugin does not support raise()", and FreeCAD routes that log message back into its notification area while holding the area's lock. Disabling the notification area (`NotificationAreaEnabled` and `NonIntrusiveNotificationsEnabled` set to false in the user preferences) removes it: 60 of 60 export runs passed on three models, against 0 of 6 with the notification area enabled. Earlier workarounds (pumping the event loop differently) only changed how often it happened.
10. **Threaded views with the GUI.** Without the GUI, TechDraw computes hidden lines synchronously. With the GUI, each view runs in its own background thread and a document recompute starts all views at once. Python code must not pump the event loop (`Gui.updateGui()`) while waiting; the worker uses Qt timers in the real event loop and computes views one at a time. Face finding (only needed for hatching) is switched off.
11. **Units.** FreeCAD's default unit schema shows lengths over 10 m in metres ("11.09"). The worker sets the `MmMin` schema, including the per-document unit system that FreeCAD 1.x applies when the GUI opens a file, and formats dimensions as whole millimetres.
12. **Native file for users.** A model saved only by `freecadcmd` has no GUI document; one re-saved from the GUI phase had all solids hidden and the default camera (a 4 mm field of view), so it opened as an "empty" 3D view. The worker now shows the solids, sets a fitted isometric camera, closes the drawing tab and saves from the GUI phase; the platform checks the saved file (`native.plates_visible`, `native.camera_fitted`).

## Notes from an external reference (2026-11-23)

[ghbalf/freecad-ai](https://github.com/ghbalf/freecad-ai) (LGPL-2.1, alpha) is an interactive FreeCAD workbench in which a model drives about 57 typed CAD tools. It was reviewed for reuse; no code was copied. It models single PartDesign parts in the GUI, which does not fit our headless weldment worker, but it records FreeCAD 1.x behaviour and tool-design practice that we need later:

13. **`Part::Cut` re-parents PartDesign Bodies.** A `Part::Cut`/`Fuse`/`Common` claims its operands as tree children, burying a Body's sketches and features. If an editable PartDesign model is used, booleans between Bodies must be `PartDesign::Boolean` inside the base Body (their issue #17).
14. **Transactions without the GUI.** `abortTransaction` does nothing in documents created outside the GUI (`UndoMode` 0). A failed operation must remove its partial objects explicitly.
15. **State after every recompute.** After each operation, check that no object is in an `Invalid` or `Error` state instead of only checking the final shape. Recompute errors otherwise show up later as wrong geometry.
16. **Parameters as VarSet + expressions.** An `App::VarSet` holds typed, unit-aware parameters; `setExpression` binds feature properties to them, so the native file stays editable in FreeCAD. Tested for our worker in [spikes/freecad-varset](../../spikes/freecad-varset/) (ADR-0005): works with built-in objects only; scripted features fail silently without their module.

For the CAD MCP service (spec §12.3, Phase 6), their tool design is a useful reference: every tool returns one result shape (success, output, error, data); an unknown object name returns the closest existing names; inspection tools (`describe_model`, `list_faces`) let the model check a result instead of assuming it. Their execution of model-written Python and their self-rewriting skills are not compatible with spec §12.3 and §6.8 and are not adopted.

Finding from the sub-assembly parts list (29 Nov 2026, ADR-0015):

17. **Text of SVG symbols in the PDF.** TechDraw exports the text of an SVG symbol (the worker's parts list and notes panel) as outlines, not as text, so a PDF text check cannot read it. Checks of that text read the drawing page in the native file instead, where the symbol is stored as an escaped SVG property value (`native.drawing_pages`, formerly `native.assembly_drawing_numbers`).
18. **Title block text in the PDF; field width.** The title block of the ISO 5457 "advanced" templates is also exported as outlines, so a drawing's own number is checked in the native file (the template's `EditableTexts`, `native.drawing_pages`). Its drawing number field holds about 22 characters at the template's text size; longer text runs into the next field without any error (check `title_block.fits`). Several pages in one document work: each page is exported from the GUI phase in turn (show, settle, export, hide), after all views of all pages were computed one at a time.
19. **Sections and details headless (spike `spikes/drawing-set`, FreeCAD 1.1.4).** `DrawViewSection` and `DrawViewDetail` compute in `freecadcmd`; cut faces are hatched; the cutting line with its letters and the detail circle are drawn on the base view, also when the section or detail is on another page. A section needs `XDirection` set explicitly (else "failed to create section CS" when it is parallel to the normal). TechDraw centres a section on the projection of the uncut model, so its visible geometry can be off-centre: the worker measures the computed view and moves it (`centre_view`). The detail circles drawn on a section enlarge it: the worker sizes sections including them. A detail's `AnchorPoint` is in the base view's coordinates relative to the projection of its geometric centre (as for dimension points). No view label or scale is exported to the PDF: the worker adds them as annotations (text in the PDF, checked by `pdf.views`). `TechDrawGui` exports one page per PDF only (`exportPageAsPdf`; no multi-page export): the platform merges the sheets of a drawing with pypdf (`iaiep.cad.worker.merge_sheets`).
20. **The GUI export phase recomputes the views far more slowly than headless (FreeCAD 1.1.4, 30 Nov 2026).** A screen field of 6 bent plates with 852 holes: the GA's views took about 19 s in `freecadcmd` (front 0.7 s, isometric 11.7 s), but 870 s in the GUI export phase (front 175 s, isometric 315 s, a detail 66 s, a page change 168 s). A single front view alone in the GUI took 23 s, with polling every 0.5 s or every 10 s alike. So the slowdown comes from the threaded computation plus the dependents of a base view (sections, details, dimensions), which compute in parallel when it finishes. It does not come from polling. `CoarseView` (polygonal hidden-line removal) is slower still (front 92 s, isometric 243 s headless). Consequences: each view has its own deadline in the export phase, the phase limits are settings (`IAIEP_FREECAD_BUILD_TIMEOUT_S`, `..._EXPORT_TIMEOUT_S`, `..._VIEW_TIMEOUT_S`, overall `IAIEP_FREECAD_TIMEOUT_S`), and the missing PDFs of a phase that ran out of time are reported by the checks (`drawing.register`, `pdf.readable`). Open: avoid recomputing the views in the GUI (for example, reuse the headless geometry), or compute the base views first and their dependents one at a time. Explained and resolved by finding 21.
21. **Opening a document recomputes every view (FreeCAD 1.1.4, 5 Dec 2026).** TechDraw does not save view geometry: `DrawPage::onDocumentRestored` calls `updateAllViews()` on every page with `KeepUpdated`, so opening the file computes all views, in parallel background threads with the GUI and synchronously in `freecadcmd`. The export phase used to call `recompute()` on each view after that, so every view was computed twice, the second time one at a time while the first pass still occupied the CPU; that was the slowdown of finding 20. HLR is the same algorithm with or without the GUI (`DrawViewPart::buildGeometryObject` only runs it in a thread). Now the headless phase records a signature of each view (visible and hidden edge counts, total visible edge length; `result.json` `view_signatures`), and the export phase waits for the views computed on opening and recomputes, one at a time, only views that do not match their signature; a page is exported only when all its views match. Measured: synthetic hopper (50 views, 12 sheets) 172 s → 112 s, synthetic screen field 308 s → 183 s, with all 50 hopper views matching on opening and every PDF page pixel-identical to the previous export. The same restore pass is what users wait for when they open a generated FCStd: about 20 s of frozen GUI for the hopper on 28 cores with face finding off, 44 s with FreeCAD's default (face finding on), longer on smaller machines. Pages with `KeepUpdated` off open in 1 s but show no views until recomputed. The detail views are the most expensive views headless (4 hopper details about 27 s): a detail intersects its base view's whole shape, not its own `Source`.
22. **The GUI's drawing scene, not the views' geometry, dominates big drawings (FreeCAD 1.1.4, 7 Dec 2026).** Synthetic collecting plates (108 bent plates, 8 views with up to 5,700 edges): the headless phase (model, checks, all views) took 38 s, the GUI export phase about 380 s. During the wait for the views computed on opening, one core was busy with the GUI thread (810 s of CPU) while the threads computing the views' geometry used 0.3 s; a stack sample showed `TechDrawGui::QGIView::customChildrenBoundingRect` sorting the view's child items (`QGraphicsItem::childItems`), which grows faster than linearly with the edges per view. Hiding the bends' tangent edges (`SmoothVisible`, 20 % fewer edges) did not help; hiding the solids made it slower. Very likely a FreeCAD (TechDraw GUI) performance defect, not confirmed with a minimal case and not found in FreeCAD's issue tracker; it is also what users wait for when they open a big generated drawing. Consequence (product owner, 7 Dec 2026): **drawings are off by default** while the 3D model is the focus: `iaiep-build` and `iaiep-system --build` make the model, STEP, flat patterns, BOM and all model checks without the drawing pages (job `"drawings": false`, template 0.14.0); `--drawings` makes them. Without drawings the drawing, PDF and register checks are reported as `not_run`, never as passed. The GUI phase still runs, but opens no page: it only saves the native file again with the solids shown and a fitted camera (about 3 s). A first version skipped the GUI phase, and the headless file opened "empty" in FreeCAD, as in finding 12 (product owner, 7 Dec 2026); `native.parts_visible` and `native.camera_fitted` now run on every build. Measured: collecting plates 7 min → 5 s, synthetic ESP 9.5 min → 49 s. Open: confirm with a minimal case (one view of N boxes); then lighter drawings for repeated parts or a page export that does not use the GUI.

## Decision

- The CAD worker runs FreeCAD 1.1.4 from the official AppImage, extracted into a container image with a non-root user. The AppImage is verified by its published SHA-256 checksum.
- The worker runs a job in two phases (`workers/freecad/`): `freecadcmd` builds the model, measurements, flat patterns, drawing page, drawing checks, STEP and FCStd (synchronous, no GUI); then the GUI binary with `QT_QPA_PLATFORM=offscreen` only opens the saved model and exports the PDF (findings 9 and 10). Xvfb is not needed.
- The worker image writes FreeCAD's user preferences at build time (notification area off, face finding off, mm units), and the build fails if they are missing.
- STEP is written as AP242 through `Part.setStaticValue`.
- Issued drawings are PDF. DXF is used for geometry and flat patterns.
- The hopper template models individual plates (finding 3).
- Drawing checks in Phase 1 include at least: every view has visible edges, every view lies inside the drawing frame, no template placeholder text remains, and the title block fields match the artifact metadata.

## Not yet tested

- The SheetMetal add-on (D-25); not needed if plates are modelled individually.
- Drawings of assemblies with parts lists and balloons.
- Run time and memory use for larger models.
