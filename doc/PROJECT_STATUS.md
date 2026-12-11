# IAIEP – Project status and handoff

**Last updated:** 2026-12-11, **the reference hopper's brackets and top-edge levels corrected from its DWG** ([ADR-0036](adr/0036-corner-brackets-and-top-levels.md)): corner brackets as measured plate outlines (top end panel −37 % → +0.6 %), the side bracket built around the truss plate through the wall (+2.0 %, plate count as the parts list), cap plates flush with the top beams. Before that, 10 Dec: the **one-body check** ([ADR-0033](adr/0033-connectivity-check.md)), **declared joints** ([ADR-0034](adr/0034-declared-joints.md)), the **authoring standard** with JSON Schemas and argument checking ([ADR-0035](adr/0035-authoring-standard.md)), `scripts/build-esp.sh`; and the workbench, revisions, connected changes and one source of truth (ADR-0028 to ADR-0032). Older updates: the session sections below, newest last, and the "Where we left off" sections further down.
**Current phase:** v4 Phase 1 – Organisational foundation (built, ADR-0014); **CAD drawing set brought forward from Phase 4** (product owner, 29 Nov); Phase 0 complete (ADR-0009 to ADR-0013)
**State:** The governing document is [IAIEP_System_Description_v4.0.md](IAIEP_System_Description_v4.0.md); spec v3.0 and the source docx are in `archive/`. The requirement-analysis runner and TSD importer stay frozen until Phase 3; the CAD pipeline is active. The default unit/domain/worker suite passes 305 tests; all 7 FreeCAD integration tests pass. Everything is committed and pushed (`1f68a9f`); only the product owner's MCP configuration files (`.mcp.json`, `.vscode/mcp.json`) are left uncommitted on purpose.

To resume, open this repository in VS Code (Dev Container) and tell the coding agent:

> Read `doc/PROJECT_STATUS.md` ("Resume here"), `doc/IAIEP_System_Description_v4.0.md`, `doc/authoring-standard.md` and the ADRs 0028 to 0036 in `doc/adr/`, then continue with "Next work" below.

## Resume here (2026-12-11)

One-page summary; the session sections below have the details.

### Where things stand

- **Phases:** Phase 0 complete (ADR-0009 to ADR-0013); Phase 1, the virtual organisation, built (ADR-0014); CAD work brought forward from Phase 4.
- **Subsystems as data on general capabilities** (no equipment code, ADR-0007):
  - hopper (Sub1003-1): shell, beams, stiffeners, supports, bracing, doors, level indicators, full drawing set;
  - casing walls: rows, beams, stiffeners, doors; ends open inside an ESP (`casing_closed_ends`);
  - inlet screen (Sub1008-1, ADR-0017): bent plates, holes and slots, baffles, flaps, guide bar;
  - outlet nozzle (Sub1014-2, ADR-0023): truncated pyramid of stiffened panels with a flange frame and hip angles, built in a local frame along the gas flow;
  - inlet nozzle (Sub1014-1, ADR-0023): chamber with a profiled outer wall, flares, roof and box seat, stiffener rings, corner posts, door; round-to-rectangle transition of two developed (folded) plates with a bolted ring flange;
  - **casing hot roof** (Sub1002-2, ADR-0024): plate panels in strips and sections, edge beams, cross channels, welded suspension support frames (channels, cover plate, support plate, lugs) over cut-outs, roof doors hanging through their openings;
  - **primary structure** (Sub1002-4, ADR-0025): a braced portal inside the casing at every column line (columns against the side walls, roof girder under the roof, stays, V diagonals); the column lines come from the ESP's fields;
  - **collecting plates** (Sub1019, ADR-0026): rows of profiled (bent) plates at the duct spacing in every field between the portals.
  - **discharge rapping drive** (ADR-0027, assembly-envelope prototype): four generic angle members, support bracket, base flange, cylindrical housing envelopes, tapered head panels, shaft and support gussets. The local reference build omits the excluded motor; bearings, internal drive details, heating element and impact interface remain open.
- **Drawings off by default** (product owner, 7 Dec; ADR-0001 finding 22): FreeCAD's GUI takes minutes for drawings of many repeated parts (a TechDraw GUI scaling limit, very likely a FreeCAD defect). Builds make the model, STEP, flat patterns, BOM and all model checks in seconds; `--drawings` makes the drawings; their checks are `not_run` otherwise. The GUI phase still re-saves the native file with the solids shown and a fitted camera (without it the `.FCStd` opened empty; fixed in `9757fbf`).
- **Design basis** (ADR-0019): company standards as layered data (platform, ESP domain, company, project); 42 ESP values and the platform defaults, all assumed until the company gives its own. `iaiep-build --design-basis DIR` adds company files.
- **ESP system record** (ADR-0020, ADR-0022): `domains/esp/examples/esp_synthetic.toml` drives the hopper, casing, both nozzles, the hot roof, the primary structure and the collecting plates (fields give the column lines), checks the interfaces `hopper-casing`, `inlet-casing`, `casing-roof`, `casing-structure`, `structure-collecting` and `casing-outlet`, places the subsystems and builds one model and the ESP general arrangement (P0000-ESP-0001):
  `scripts/build-esp.sh` (about 2 min without drawings, 125 system checks, 0 failed; `--drawings` adds the drawings and many minutes, `--standalone` the inlet screen and the rapping drive; if the ESP is baselined in the revision store, the script builds the store's revision).
- **Drawing export** (ADR-0001 finding 21): the export reuses the views FreeCAD computes when it opens the model, checked against signatures from the headless phase; about 40 % faster, PDFs unchanged.
- **Structural check** (ADR-0021): wall stiffeners against the project load (`design_pressure_kpa`, `design_vacuum_kpa`) with the calculation service `iaiep.stiffener-bending@0.1.0`; NOT CHECKED without a load. Plates, dust load, buckling and sizing are open.
- **Experimental MCP server** (ADR-0018): read-only and what-if on public records; what-ifs may change design-basis values.
- **One body** (ADR-0033): every build and every system change is checked for parts joined to nothing; the synthetic ESP (782 parts) and the reference hopper are one body in the CAD model.
- **Declared joints** (ADR-0034): the hopper declares which part is welded, bolted or resting on which (17 pattern joints, plus the capabilities' own); all pass in the CAD model; 33 contacts await the engineering owner's markup. Other patterns: `model.joined` inconclusive until declared.
- **Authoring standard** (ADR-0035): [authoring-standard.md](authoring-standard.md); capabilities declare their arguments (refused at any depth if unknown), JSON Schemas in `schemas/` for editor validation (`.taplo.toml`, *Even Better TOML*); regenerate with `uv run python -m iaiep.schemas`.
- **Reference hopper against its drawings** (local, ADR-0036): brackets and top-edge levels corrected from the DWG; the welded top panels within about +0.2 % (end) and +1.1 % (side). Nine questions for the engineering owner in [joint-markup-template.md](joint-markup-template.md); until answered, one check fails on purpose (corner cap plates) and one corner plate is unplaced.

### Before you start again

1. **Check the tree before syncing.** Everything up to `1f68a9f` is pushed; confirm `git status --short` (only the two MCP configuration files should show) and compare `main` with `origin/main`. Reference files remain ignored and must not be added. No design is baselined in the revision store yet (`store/` does not exist); once one is, back it up like `data/reference/`.
2. **Confidential data** lives only on this machine, git-ignored: `doc/drawings/`, `doc/spec/`, `data/reference/` (records of the reference hopper, screen plate C, suspension plate B, outlet and inlet nozzles, casing hot roof, primary structure, collecting plates and **discharge rapping drive**; company library items; analysis notes) and `data/evaluation/`. Back them up separately. Never copy real values (dimensions, masses, drawing numbers) into committed files; state comparisons as percentages.
3. **Reading reference drawings** (local only, outputs in `/tmp`, never committed): PDFs with `uv run --with pymupdf`
   (render, page text, parts lists); **DWG files too** (product owner, 6 Dec), converted to DXF with LibreDWG and read
   with ezdxf. The main views are at true scale in mm, so positions, hole centres and outlines are measured instead of
   read off images, and dimensions are typed entities. LibreDWG is not packaged for Debian 12; build it once into
   `~/.local` (about 5 minutes; again after a container rebuild):

   ```bash
   curl -sfL https://github.com/LibreDWG/libredwg/releases/download/0.15/libredwg-0.15.tar.xz | tar xJ -C /tmp
   (cd /tmp/libredwg-0.15 && ./configure --prefix=$HOME/.local --disable-bindings --disable-docs && make -j16 && make install)
   LD_LIBRARY_PATH=$HOME/.local/lib ~/.local/bin/dwg2dxf -y -o /tmp/x.dxf "drawing.dwg"   # then ezdxf.readfile
   ```

   It is an external tool, not a project dependency; its warnings about the DWG summary section are harmless.
4. **Viewing models in Blender** (spike, product owner 7 Dec; viewer only, FreeCAD stays the source): the assistant
   drives Blender on the Windows host through the MCP server `mcp-for-blender`; how to connect it (bind address, firewall,
   the assistant's global MCP configuration, the WSL host address) and to export a model as glTF:
   [spikes/blender/README.md](../spikes/blender/README.md).
5. **Check the environment:**

   ```bash
   export UV_LINK_MODE=copy
   uv sync --locked && uv run ruff check && uv run ruff format --check && uv run mypy && uv run pytest
   docker build --build-arg UID=$(id -u) -t iaiep-freecad-worker:dev workers/freecad   # worker template weldment 0.16.0
   uv run pytest -m integration          # about 12 minutes
   scripts/build-esp.sh --standalone     # the whole ESP (or the store's revision) and the standalone subsystems
   uv run iaiep-build data/reference/esp-project/hopper_record.toml --library data/reference/library \
       --reference data/reference/esp-project/hopper_reference.toml --out out/hopper-reference
   ```

   Expected baseline: 305 default unit/domain/worker tests and 7 FreeCAD integration tests; ESP 125 system checks, 0 failed, `arrangement.model.connected` pass (782 parts, about 1.7 min); reference hopper 95 checks without drawings, 1 failed until the owner answers (ADR-0036: `model.keep_out_free` on the corner cap plates) and the unplaced corner plate inconclusive; every declared joint passes.

### Completed: collecting system slice 2 (commit `88d6d0f`)

Implemented 7 Dec; commits `88d6d0f` and `d595388`. Built and checked on synthetic and local reference data:

- **Implemented:**
  - rules `esp.collecting-plates` 0.2.0: plate spans, hanger lines, beam and hanger levels, beams, outer beams, hinges, outer beam tubes, guides, and four constraints;
  - pattern elements `beams`, `outer_beams`, `beam_tubes`, `outer_tubes`, `hinges` (bent flat bar with two hooks), `guide_bars` and `guide_tubes`;
  - in the primary structure (rules and pattern 0.2.0): `suspension_pipes` along the roof girders;
  - design-basis defaults `collecting_*` (suspension and guides) and `structure_suspension_pipe_*`; the girder stiffener spacing default changed from 900 to 700 so the pipes run through stiffeners;
  - placeholder codes CB (suspension beam) and CH (hinge); the guides reuse GB;
  - synthetic sections in `collecting_plates_synthetic.toml` and `primary_structure_synthetic.toml`;
  - four more constraints in the `structure-collecting` interface of `esp_synthetic.toml`: end inset, hanger offset, hanger level, and hook radius larger than the pipe.
- **Verified:**
  - synthetic collecting system: 34 checks, 0 failed; hinge hooks align with beam-tube and suspension-pipe centres;
  - synthetic ESP: 117 system checks, 0 failed; no unclassified interference;
  - local DWG-derived collecting reference: 34 checks, 0 failed; corrected primary-structure reference: 33 checks, 0 failed;
  - 208 unit/domain/worker tests; Ruff, formatting and strict mypy pass;
  - slice-2 mass comparison is recorded as percentages in ADR-0026 and the ignored local measurement note. Beam masses and the hanger level remain unconfirmed;
  - arrangement overlaps were inspected. Hinge/beam joints and collecting supports at girder stiffeners are treated as connection overlaps; detailed cut-outs and welds remain open.
- Integration tests passed; the tracked diff was reviewed for confidential dimensions, masses and drawing numbers. The local records and measurement note are git-ignored.

### Session 2026-12-09: discharge rapping drive assembly envelope

The product owner selected the discharge rapping drive roof assembly to explore before resuming the collecting-system plan. See [ADR-0027](adr/0027-discharge-rapping-drive.md).

- **Built:** expanded `esp.rapping-drive` from the frame-only fragment to a data-driven 3D assembly envelope using generic member, flat-plate and shell capabilities. A reusable generic surface-mounted library item represents the synthetic-only gear-motor envelope.
- **Scope boundary:** the reference build omits the gear motor and heating element excluded from supply. Internal drive details, bearings, exact housing joints, roof placement and hammer/anvil impact clearance remain open; the model is not for fabrication.
- **Checks:** synthetic assembly 67 checks, 0 failed; local reference assembly 64 checks, 0 failed. Both generated drawing sets pass their view, PDF, and registration checks. The simplified geometry reports unclassified connection overlaps (not interferences); the joints still need detail. The support-frame nominal-section mass estimate remains about 13% above the component drawing's stated mass; section properties and corner details need review, not value fitting.
- **Worker finding:** drawing extents previously omitted profiles and bought-in envelopes when flat plates existed; fixed generically and recorded as ADR-0001 finding 23.
- **Validation:** 209 default tests passed; all 4 FreeCAD integration tests passed (the new rapping-drive drawing regression test was run separately). Ruff, formatting and strict mypy passed. The FreeCAD worker image was rebuilt.
- **Output:** the local native model, STEP and six PDFs are in ignored `out/rapping-drive-reference/`; the synthetic record and surface-mounted motor placeholder use invented values only.
- **Confidentiality:** the reference record remains under git-ignored `data/reference/`; only invented values appear in the tracked synthetic example.

### Collecting-system plan (paused on 2026-12-09)

When resuming the collecting system, continue from these still-open items:

1. If the engineering owner is available, review the suspension-beam mass comparison and collecting-hinge/suspension-pipe level. Otherwise keep both explicitly unconfirmed; do not tune values or geometry to force a match.
2. Compare the inspected girder-stiffener connection overlaps with the true-scale DWG; record locally whether each is intentional contact/welding or needs a supported cut-out, hole, or position change.
3. Inventory the remaining reference components and evidence, then select a bounded slice (stabilizers or bearing frame are candidates). Keep measured values in ignored local records.
4. Add a focused synthetic test, run the relevant ESP build and tests, then update ADR-0026 and this handoff. Run integration tests when warranted.

### Session 2026-12-10: workbench design adopted, slice 1 (ADR-0028)

- The product owner's *Mechanical Engineering AI Workbench* spec (v0.1, `doc/mechanical_ai_engineering_platform_spec.md`) is a design input under v4: change requests, revisions, semantic references, stale-drawing detection and simulation acceptance adopted; its stack, roadmap and CAD-IR as a separate schema not. CAD-IR maps onto the EKM record (ADR-0028 decision 2). Plain-language pages: [system-overview.md](system-overview.md) (reworked after a review: status colours, a meaning check of critical inputs, glossary) and [workbench-overview.md](workbench-overview.md).
- `CheckStatus` is now `pass`, `fail`, `inconclusive`, `not_applicable`, `not_run`; `pass_unapproved_criterion` is gone (`criterion_approved` field), and checks have a severity. ESP walls without a load or with stiffeners outside the method's validity are now `inconclusive`.
- Acceptance rule sets (`src/iaiep/acceptance.py`, fictional `TEST-GEO@1.0/2.0`, `TEST-STR@1.0` and their 9 cases in `src/iaiep/data/acceptance/`); geometry facts from the plan (`src/iaiep/cad/facts.py`); `iaiep-build --acceptance DIR` for rule sets kept outside the repository and the assistant's workspace.
- Test part `domains/esp/examples/bracket_synthetic.toml`: flat pattern, volume and verdicts tested against hand calculations; the FreeCAD solid matches the plan, DXF 100 x 184.7 mm with 4 holes.

- **Slice 2 (ADR-0029):** `src/iaiep/revisions.py` and `iaiep-change` (baseline, propose, approve, reject, history, checkout). File store until the Phase 2 EKM store; approval needs a human member with `approval.grant` in `config/organisation.toml` (the demo `engineering_owner`). On the bracket, 8 → 10 mm becomes revision 2 (flat pattern 181.8 mm, mass 1.15 → 1.42 kg); holes of 14 mm fail GEO-02 and cannot be approved.

- **Connected changes (ADR-0030):** `src/iaiep/impact.py`; system records revised as bundles with their parts; `iaiep-change impact SYSTEM --set part.value=…` for what-ifs. Test assembly `bracket_assembly_synthetic.toml` (bracket, wall plate, screws, nuts, washers; six interfaces). Its three open points are resolved by ADR-0031 ("used in", cause tracing, suggestions with a synthetic fastener catalogue); accepted suggestions are stored as `selected` with their reason, never `specified` (ADR-0031 decision 6); still open: suggestions are a heuristic with fixed steps, no alternatives shown (a company rounding table would replace them), lists are not searched, fasteners have no geometry, one domain per system.

### Session 2026-12-10: reference hopper dry run (go/no-go method, one case)

Evidence is local (`data/evaluation/hopper-dry-run-2026-12-10/`, never committed); here only percentages.

- **F-6 repeatability: met on this case.** Two builds with drawings gave identical records, plans, part identities,
  geometry signature, BOM, verdicts and byte-identical PDFs; FCStd/STEP differ only in timestamps and FreeCAD's
  internal IDs, which F-6 ignores. Consequence for ADR-0029: CAD file hashes are not reproducible; judge a rebuild by
  the geometry signature and the PDFs.
- **F-7:** no AI on this route; about 3 min compute per build with drawings.
- **F-4:** manual baseline recorded before seeing results (local); the platform route was not measured (skipped).
- **F-1:** prepared, not reviewed. Template [f1-drawing-review-checklist.md](f1-drawing-review-checklist.md); a local
  copy pre-filled with the automatic findings. Reviewer to be chosen.
- **Findings:** (1) the reference comparison reported the bracing as missing since the frames were numbered (exact
  name match) — fixed (`on_panel`, with a test); bracing now within about 1 mm / 1 %. (2) Top-panel bracket plates:
  1–2 plates fewer than the reference and −37 % mass on the end panel (that welded panel −13.5 %). (3) Drawing
  coverage: 6 of 11 reference drawing kinds, 11 of 24 drawings; part drawings of column plates, plates, protective
  covers, level stud and conveyor are not made. (4) The comparison never fails a check, which hid finding 1.

- **Revision store (ADR-0032):** `store/` is now the authoritative design and is git-ignored: **back it up** like `data/reference/`. After `iaiep-change baseline`, build from `iaiep-change checkout`; the repository seed is refused. The confidential reference records were migrated locally (named values); no repository change.

### Session 2026-12-10: the one-body check and the joints it found (ADR-0033)

- Started from an engineering manager's remark, "Truss-1-upper is not connected to the hopper wall". No check could
  answer it. Now `model.connected` / `arrangement.model.connected.*`: convex-hull gaps from the plan (certain, a lower
  bound, so the plan alone can only fail) and exact distances in the worker (the only route to a pass).
- It found 20 separate bodies in the synthetic ESP. The product owner chose to model the joints, following the
  reference drawings: truss end plates (from a GA detail), gussets on the portal diagonals, cover strips on the outlet
  nozzle's panel joints (new capability `joint_strips`), seat brackets under the outer collecting rows' tubes
  (interface-checked column values), hinges seated on their pipes, and the level probe's rod hung from the instrument.
- A change that keeps every interface equation true but moves the suspension pipes off the girder stiffeners is no
  longer "closed" (test). Two scenario tests now use 90 mm instead of 150 mm for that reason.
- **Truss end plates settled against the reference (local):** the top side panel drawing lists them as its own
  plates (welded in the workshop). They are now parts of the wall panel they are welded to (`spans`
  `end_plate_role`, hopper pattern 0.6.0), with the reference thickness and height in the local record. Top side
  panel bracket plates now match the reference in count (mass +2.5 %); bracing plates match in count (+4 %).
  Their size from our rule was within about 1 % of the reference without fitting.

### Session 2026-12-10: declared joints (ADR-0034)

- Chief-engineer review: go with changes (ten objections, all taken). Product owner: a missing declared joint is an
  error; the engineering owner approves joint lists and marks up the reference hopper's joints; agents may propose
  joint changes with a source; shop or site welding follows from the sub-assemblies.
- `[[joints]]` in patterns and records (part by part, own host, optional joints), joints emitted by the capabilities
  (`spans`, placements), checks `model.joint.*`, `model.joined`, `model.undeclared_contacts` (warning); worker
  template weldment 0.16.0 measures declared pairs in full. Hopper pattern 0.7.0: all joints pass in the CAD model,
  198 parts joined by declared joints; 33 contacts undeclared (questions in the markup template).

### Session 2026-12-10: authoring standard (ADR-0035)

- Capabilities declare their arguments; the build refuses unknown ones with the nearest name (the `joints_complete`
  slip can no longer happen silently). JSON Schemas for the seven authored file kinds in `schemas/`, editor
  validation via `.taplo.toml`, all 48 committed files valid. Guide: [authoring-standard.md](authoring-standard.md).

### Session 2026-12-11: corner brackets and top-edge levels (ADR-0036)

- Corner brackets measured in the top end panel's DWG and built as plate outlines in the column's frame (new general
  form of `wall_brackets`): top end panel bracket plates −37 % → +0.6 %.
- Levels corrected from the drawings: cap plates flush with the top beams, beams' web underside at the hopper top with
  the top gap below it (the old "+25" was a workaround). Reference: `model.keep_out_free` now fails on the corner cap
  plates (a few mm, also in the reference geometry): question 7 of the joint markup template.
- Side bracket rebuilt from its DWG: the truss plate passes through the wall and is the bracket's central plate
  (`spans` through-wall mode); back plates either side of the column, seat plates along the wall. Plate count as the
  parts list, panel +2.0 %, welded side panel +1.1 %; `bom.fittings_mass` passes again.

### Session 2026-12-11: ideas discussed, not built yet

- **Testing the AI functions with the coding assistant through MCP.** The experimental MCP server exists (ADR-0018,
  `iaiep-mcp`; the product owner's `.mcp.json` connects it to the assistant) with five read-only tools on public
  records: `iaiep_list_content`, `iaiep_validate_record`, `iaiep_plan_summary`, `iaiep_compare_variant` (what-if) and
  `iaiep_explain_value`. A first test call was interrupted, so the route is untested this session. To test the agent
  workflow, add tools for the design-model export (ADR-0032), impact with suggestions and *proposing* a change
  request (ADR-0029). Caveats: (1) the assistant tests the **interface and the workflow**, not the platform's own
  agents and their model (`LLMSettings`; Phase 1 showed local models break on small instruction changes), so each
  route still needs its own evaluation (F-3); (2) **approval is never an MCP tool**: only a person with
  `approval.grant` approves (ADR-0029); (3) the MCP server serves **public records only**: confidential designs go to
  a cloud model only under the model-routing policy (v4 C.1, C.2; action #8 open).
- **Seeing changes while editing.** We do not produce DWG: drawings are PDF, flat patterns DXF, the model STEP and
  FCStd. A DWG viewer would only help for the local reference drawings. Proposal: a watch script that rebuilds a
  record's model and checks when it is saved (hopper about 14 s, ESP about 2 min), plus a 3D viewer (STEP or glTF)
  and a PDF viewer extension recommended in the workspace; drawings stay minutes behind (ADR-0001 finding 22). Better
  still for review: a visual diff of two revisions (parts added, removed, moved). The viewer shows the shape; the
  report (`system.md`) stays the result: a part can look right and fail a check.

### Next work (in order)

Finishing the hopper first (product owner, 11 Dec: the pilot is judged on a complete, correct hopper, not breadth):

1. **Engineering owner's joint markup** ([joint-markup-template.md](joint-markup-template.md), filled in locally under `data/evaluation/`, nine questions): then score the hopper's declared joints (recall and precision), resolve the undeclared contacts, the corner cap plates (the one failing reference check), the unplaced corner plate and the small bracket plates still on the old layouts (ADR-0036 "Not yet").
2. **Missing hopper part drawings** (dry run finding 3: 11 of 24 drawings, 6 of 11 kinds; column plates, plates, protective covers, level stud, conveyor).
3. **F-1 drawing review by a person** with the pre-filled checklist ([f1-drawing-review-checklist.md](f1-drawing-review-checklist.md)); make the reference comparison able to fail (dry run finding 4).

Tooling discussed on 11 Dec (above), when the product owner wants it:

4. **AI functions through MCP:** test the existing tools with the assistant on the synthetic ESP; then add export, impact/suggest and propose (never approve) and run an agent scenario end to end.
5. **Live viewing:** a watch script and recommended viewer extensions (3D, PDF); later a visual diff of two revisions.

Then, as before:

6. **Workbench slice 3** (ADR-0028 decision 7): a CalculiX worker; a cantilever benchmark against the hand formula first, then simulation evidence (tied to the revision's design fingerprint) for TEST-STR on the bracket. Questions for it: mesh generation route (FreeCAD FEM with Gmsh or Netgen, or Gmsh directly), the load case and supports of the bracket (synthetic), and the benchmark tolerances.
7. **Discharge rapping drive:** continue from ADR-0027 by replacing assumed envelopes with verified component geometry, modelling bearings and the drive arrangement, and checking placement relative to the hot roof and hammer/anvil. Resolve the support-frame corner joints; keep uncertain interfaces explicitly open.
8. **Collecting system (paused):** resume the plan above when the rapping-drive slice is sufficiently scoped. Remaining slices include stabilizers, bearing frame, hinge guides, shock bars and washers, rapping, and cross-gas guides.
9. **Next subsystems on the roof** (ADR-0024 "Not yet"): the insulator housings on the support frames (Sub1002-3), the outer roof (Sub1042-2) and the penthouse (Sub1063); the frames nested in their panels.
10. **Drawings** (ADR-0001 finding 22), when the 3D model is done: confirm the FreeCAD defect with a minimal case, then lighter drawings for repeated parts or a page export without the GUI.
11. **Primary structure** (ADR-0025 "Not yet"): slice B, the end portals' gable panels; slice C, the connections that waited for the columns (below) and the bearing of a later collecting suspension (Sub1019) on the roof girders.
12. **Support structure interface:** the plates connecting both nozzles to the ESP columns (about a quarter of the reference inlet nozzle's mass, most of the outlet's 15 % gap) and the roof's column cover plates need the columns (primary structure Sub1002-4 / support structure Sub1058).
13. **Nozzle remainders** (ADR-0023 "Not yet"): the transition's splitter vanes and gussets, the heaviest joint sections of the reference chamber; why the reference transition's flat pattern is larger than its overall sizes give.
14. **ESP:** repeated subsystems (a hopper per field), item marks on the GA (the casing shows as A12, ADR-0022), no duplicate flat patterns in the arrangement, nested designations, the overall height including the inlet transition on the GA.
15. **Structure:** dust load on hopper walls, a plate method, sizing (ADR-0021 "Not yet").
16. Earlier open items: the detail views remain the slowest part of a drawing (ADR-0001 finding 21); the next design-basis rows (thickness and spacing tables, library size families, G-2); the MCP try-out and the engineering-manager decision.

### Decisions and inputs waiting for people

**Product owner:**

0. (11 Dec) Who does the joint markup and the F-1 review (the engineering owner?); whether to go ahead with AI testing through MCP (next work 4) and live viewing (next work 5); the support structure (Sub1058) was chosen and then deferred in favour of finishing the hopper: its drawing set (about 95 drawings and a delivery list) is local and unread.
1. The MCP try-out in VS Code: should this interface become the base of the engineering manager?
2. **Engineering manager:** fork VS Code, or extensions on stock VS Code plus a backend service (recommendation of 1 Dec below)?
3. The relationship model may map onto SysML v2 and AP242 (notes of 1 Dec below): yes or no.
4. Still open from earlier: the valid reference revision of the hopper; the level instrument's datasheet values; the actions in section 3 ("Product owner actions").
5. Whether an inconclusive overall acceptance should give `iaiep-build` its own exit code (today 0, the inconclusive checks printed; ADR-0028 "Open").
6. For the inlet nozzle: whether the company's typical projects take the gas in from above (as the reference) or also from the side; whether the inlet gas distribution screens are placed in the inlet chamber now or later.

**Engineering owner (E-02, E-03):** not involved at this stage (product owner, 4 Dec). Every answer has a place in the **design basis** (ADR-0019) and is given later as a company design-basis file, without code or record changes; until then the defaults apply, all assumed and reported:

1. Design load cases, the design code and safety factors (ADR-0021 uses partial factor 1.0 and effective width 30 t, assumed).
2. Company rules for plate thickness, stiffener spacing and profiles.
3. **The bend rule** (`bend_k_factors`; K = 0.33 assumed, marked on every bent flat pattern; no flat pattern may be cut before a company table replaces it).
4. Whether the screen plate's web dimension is inside or outside, and the hook blank length (ADR-0017).
5. The hopper-to-casing and nozzle-to-casing connection details and the interface tolerance (1 mm assumed).

**Company data:** standard inspection door sizes, level instrument datasheets, which items are company standards (G-2).

### Discussed on 1 Dec, not yet in an ADR

- **Graphical editor for records, rules and library:** feasible. It needs explicit relationships (G-4), relative placements and a fast 3D preview first. Suggested stages:
  1. a read-only explorer in VS Code;
  2. forms with validation;
  3. variants and the approval flow.
- **Standards for relationship files:** none covers the whole of our format. Keep TOML for writing, and generate the standard formats from it:
  - SysML v2 for structure, interfaces and ESP variants;
  - AP242 for assemblies and relative placement;
  - IEC 61360 / ECLASS property IDs on library items;
  - AutomationML only if a plant tool needs it.

  Without licensed standards this stays a concept-level mapping.
- **Engineering manager on VS Code:** the assistant recommended against forking Microsoft's VS Code:
  - it releases every month, and keeping a fork current is a permanent job;
  - the Marketplace and some extensions are licensed only for Microsoft's VS Code;
  - Copilot's status in forks is uncertain;
  - VS Code is single-user, while project data needs a backend.

  Instead: an IAIEP extension pack on stock VS Code, with the Phase 1 database and services as the backend, and possibly a simple web page for approvers. Proposed views:
  - project explorer, dashboard, tasks, approvals;
  - record editor with provenance, relationship view, rules and library;
  - what-if and variants, 3D preview with drawings and register;
  - check results in the Problems panel;
  - requirements with sources, provenance and audit, a classification indicator.
- **Copilot with the MCP server:** works today on stock VS Code. Confidential data needs a company-approved model route, and the server must enforce classification first.

## Where we left off (session 2026-12-07, evening): collecting plates, drawings off by default

**Product owner (7 Dec):** collecting plates next (they are in the collecting system's assembly drawing), measured
from the DWG; then, after the drawings of 108 plates took 7 minutes: "disabling the pdf rendering for now and take
care of it when we have finished the 3d part", drawings off by default.

**Collecting plates ([ADR-0026](adr/0026-collecting-plates.md)):** the plate profile (U edges, beads) and the
arrangement measured from the DWG (the plate's own drawing is not delivered); pattern and rules
`esp.collecting-plates` on the bent-plate capability; subsystem `collecting`, interface `structure-collecting`.
Synthetic 108 plates, reference 216 plates (as the parts list), each about 2 % lighter.

**Drawings off by default ([ADR-0001](adr/0001-freecad-headless-execution.md) finding 22):** the slow part was the
GUI's drawing scene (`QGIView::customChildrenBoundingRect` sorting a view's items), not the views' geometry;
`--drawings` for `iaiep-build` and `iaiep-system`; worker template 0.14.0 skips the drawing pages; the GUI phase
then only re-saves the native file with the solids shown and a fitted camera (without it the file opened "empty");
`not_run` check status. Collecting plates 7 min → 5 s, ESP 9.5 min → 49 s. Integration tests: two with drawings,
one without.

## Where we left off (session 2026-12-07, later): primary structure portals

**Product owner (7 Dec):** continue with Sub1002-4, slice A; the portal positions computed from the fields. Asked
whether the DWG files are used: yes, for every measured value (the PDFs only to identify the drawings).

**Primary structure ([ADR-0025](adr/0025-primary-structure-portals.md)):** the reference portals stand inside the
casing (columns against the side walls' inner faces, roof girder under the roof), so the casing needs no change.
Pattern and rules `esp.primary-structure`; rules may read sections (`section(name, field)`); the ESP's fields are a
list and give the casing length and the column lines; subsystem `structure`, interface `casing-structure`. Worker
template 0.13.1: plates of the same outline but another thickness got one mark (found by the BOM mass check on the
reference girder flanges). Synthetic structure 57 checks, ESP 130 system checks, 0 failed; confidential reference 57
checks, 0 failed, about 16 % lighter than issued (gussets, bolts, gable panels).

## Where we left off (session 2026-12-07): hot roof support frames

**Product owner (7 Dec):** continue according to plan (hot roof committed first, `41b1394`; its committed support-plate
default had the reference's size and was changed to an invented one before the commit).

**Support frames ([ADR-0024](adr/0024-casing-hot-roof.md) decisions 7-9):** a welded sub-assembly per suspension point
from existing capabilities: two channels standing between the edge beams, two between them, cover plate, support plate,
four lugs; the panel cut out inside the channels. Edge beams placed per strip edge (`roof_strip_edge_insets_mm`).
General additions: `section(name, field)` in element arguments, `str()` in rule expressions, channels "standing".
Synthetic roof 67 checks, ESP 119 system checks, 0 failed. Confidential reference roof (beam positions measured from
the DWGs): 71 checks, 0 failed, about 2 % lighter than issued (was 18 %).

**Roof door:** its own library item (`esp.roof-door-synthetic`; the company door in the confidential library). Its frame
hangs through the opening: the envelope's `inner_depth_mm` becomes a keep-out zone of the opening's size inside (a box
through the plate failed the interference check, rightly).

**Blender (spike, [spikes/blender/README.md](../spikes/blender/README.md)):** the assistant drives Blender on the Windows
host through `mcp-for-blender`; the ESP arrangement exported as glTF from FreeCAD and shown per subsystem. Viewer only.

## Where we left off (session 2026-12-06, late): casing hot roof slice A, DWG files readable

**Product owner (6 Dec):** hot roof only; try reading the DWG files, use them if that is better and faster (it is:
true-scale geometry and typed dimensions; "Before you start again" item 3).

**Hot roof ([ADR-0024](adr/0024-casing-hot-roof.md)):** pattern and rules `esp.casing-roof` on existing capabilities with
`each` (panels, edge beams, cross channels kept clear of suspensions and doors, support plates, doors), the new
capability `openings`, H sections standing on a plate. In the ESP on the casing walls' top, driven by the ESP, interface
`casing-roof`. Synthetic roof 63 checks, ESP 117 system checks, 0 failed; confidential reference roof (local, measured
from the DWGs) 67 checks, 0 failed, about 18 % lighter than issued (support frames simplified).

## Where we left off (session 2026-12-06): nozzles finished (slices B and C, outlet hips), faster export

**Product owner (5-6 Dec):** generation and opening of drawings were slow; continue with the inlet and outlet nozzles
until they are finished; then put all parts together in the ESP general arrangement; next the casing hot roof.

**Faster drawing export ([ADR-0001](adr/0001-freecad-headless-execution.md) finding 21):** opening a model makes
FreeCAD compute every TechDraw view; the export used to compute them all again. It now waits for those views and checks
them against signatures from the headless phase (`view_signatures`). Synthetic hopper 172 s to 112 s, screen field
308 s to 183 s, PDFs pixel-identical. Opening a generated file still computes all views (about 20 s frozen on 28 cores
for the hopper, 44 s with FreeCAD's default face finding): turning off TechDraw face detection in the user's FreeCAD
preferences helps.

**Nozzles ([ADR-0023](adr/0023-nozzles-and-local-frames.md) decisions 5-8):** inlet chamber, roof and box seat from an
outer-wall profile (rules with list comprehensions), stiffener rings (`level_members`), corner posts and outlet hips
(`corner_members`), reflex-corner mitres, and the round-to-rectangle transition as two folded plates (new plan part,
plan schema 8, worker template 0.13.0) with a bolted ring flange. Synthetic inlet nozzle 91 checks, outlet 64, ESP 110
system checks, all 0 failed. Confidential references (local): inlet about 32 % and outlet about 15 % lighter than
issued, mostly the plates connecting them to the columns. Found and fixed: profile mark prefixes clashing with the
worker's own (P, F, K, A); the plan now refuses them.

## Earlier: session 2026-12-05: inlet and outlet nozzles, slice A done

**Product owner (4 Dec):** a true ESP needs the inlet and outlet nozzles (chambers), following the reference
drawings (Sub1014-1, Sub1014-2, Sub1002-5 casing details); nozzles up to their flanges; inlet with its round-to-
rectangle transition; detail as the hopper; confidential reference records too. The casing ends are open, as in the
reference.

**Slice A built ([ADR-0023](adr/0023-nozzles-and-local-frames.md)):** records built in a local frame
(`build_frame`), so the outlet nozzle is a pyramidal "hopper" along the gas flow; general additions (`flat_bar`,
`clip_to_plate`, `edge_members` `orientation = "leg_up"`, wall and component `when`); pattern and rules
`esp.outlet-nozzle`; synthetic outlet nozzle (59 checks, 0 failed); the casing's ends open inside the ESP
(`casing_closed_ends`); the ESP with the outlet nozzle and the interface `casing-outlet`. Confidential reference
outlet nozzle (local, `data/reference/esp-project/outlet_nozzle_record.toml`): 59 checks, 0 failed, about 17 %
lighter than issued (hip angles, column connection plates and some flat bars not modelled yet). 196 tests pass.

**Next:** slice B, the inlet chamber (outer-wall profile, box seat and roof, horizontal stiffeners, door, interface
`inlet-casing`); slice C, the round-to-rectangle transition (developed flat pattern, ring flange, splitter vanes).

## Where we left off (session 2026-12-04, late night): the ESP general arrangement

**Product owner (4 Dec):** option 1 first, the ESP general arrangement.

**Built ([ADR-0022](adr/0022-subsystem-placement-and-arrangement.md)):**

- Subsystem `placement` (origin and rotation about z; expressions on system and subsystem values). The synthetic ESP
  stands the casing on the hopper top (`origin_mm = "=[0, 0, hopper.height_mm]"`).
- `iaiep.cad.arrangement`: the subsystem plans moved and merged into one plan, each subsystem a top-level
  sub-assembly with its own drawing number (`Assembly.drawing_number`), bought-in items loose; the GA from the system
  record's `drawing` and `drawing_layout` (dimensions and notes may use `hopper.<value>`), drawn without
  sub-assembly drawings (`DrawingDefinition.assembly_drawings = false`; worker template `weldment` 0.12.0).
- `iaiep-system` writes `arrangement/plan.json`; with `--build` it builds the arrangement (model, STEP, GA PDF,
  register) and adds its generic checks as `arrangement.*`. The register checks accept sub-assemblies drawn elsewhere.
- Synthetic ESP GA P0000-ESP-0001: 259 parts, no interference between hopper and casing, parts list
  P0000-HOP-0001, P0000-CAS-0001 and the bought-in items; overall 8000 x 3800 x 10 200 mm, interface level 4200 mm.
- Tests: rigid move with rotation, the merged plan, the GA definition, a sub-assembly drawn elsewhere. 193 passed.

**Next (ADR-0022 "Not yet"):** repeated subsystems (a hopper per field), no duplicate flat patterns in the
arrangement, nested designations, AP242 structure; or the structural depth (dust load, plate method, sizing).

## Where we left off (session 2026-12-04, night): step 3, calculation services and the stiffener check

**Built ([ADR-0021](adr/0021-calculation-services.md)):**

- `iaiep.calc`: calculation services (ID, version, method, validity, inputs and outputs with units, approval; inputs
  outside the validity raise `OutsideValidity`), section properties from any outline (G-1, partly), and the first
  service `iaiep.stiffener-bending@0.1.0` (stiffener with attached plate, simply supported, uniform pressure).
- Check `structure.stiffeners` in every build (`iaiep.cad.structure`): stiffeners found on their panels in the plan,
  tributary width and span measured; NOT CHECKED without a project load; fail above utilisation 1; otherwise
  `pass_unapproved_criterion` with the governing stiffener; a "Structure" section in `report.md`.
- Loads `design_pressure_kpa` / `design_vacuum_kpa` are project values (record or system), not company defaults: with
  an assumed 5 kPa the conservative method put a real reference design slightly over yield. Method values in the
  platform design basis: yield by grade (up to 16 mm), elastic modulus, partial factor 1.0 and effective width 30 t
  (assumed).
- The synthetic ESP gives 3 kPa (synthetic) and drives it into the hopper and the casing: hopper governing
  utilisation 0.41, casing 0.53, one casing stub beside a door NOT CHECKED (too short for beam theory).
- Plates between stiffeners are not checked (they need a large-deflection method); dust load, buckling and sizing
  are open (ADR-0021 "Not yet").
- Tests: `tests/unit/test_calc.py` (hand calculation, outline properties, validity) and an ESP test (load from the
  ESP, fail at 8 kPa, NOT CHECKED without a load). 190 passed.

**Next (recommended):** placement of the subsystems and an ESP general arrangement (ADR-0020 "Not yet"), or the
next structural pieces (dust load on hopper walls, a plate method, sizing). Every build now has one more check.

## Where we left off (session 2026-12-04, evening): step 2, the ESP-level record

**Built ([ADR-0020](adr/0020-system-records.md)):** system records. An EKM record with `subsystems` (record file and
the values it `drives` into it) and `interfaces` (constraints across subsystems, written as `hopper.<value>`). Driven
values replace the subsystem's own (status `derived`, the replaced value reported); interfaces are checked on the
subsystems' final values, so a subsystem that does not follow the system fails. `iaiep-system SYSTEM --out DIR
[--build]` writes the driven subsystem records (`records/<id>.json`), `system.md` / `system.json`, and builds every
subsystem. `iaiep-build` refuses system records; a subsystem classified above its system is refused.

- Synthetic ESP `domains/esp/examples/esp_synthetic.toml` (one chamber, one field, one hopper): field length and
  width, casing height and plate thickness; rule package `esp.arrangement` 0.1.0 (draft) derives the hopper's outer
  top; interface `hopper-casing` with `interface_tolerance_mm` (design basis, 1 mm assumed). The casing follows the
  field (9000 x 5000 replaced by 7990 x 3790); the hopper already fitted.
- Placeholder designation code EP (ESP) in the draft policy.
- Tests: `domains/esp/tests/test_esp_system.py` (drives and interface, resizing the ESP resizes both, a subsystem
  that does not follow fails the interface, refusals, written records build). 186 passed.
- **FreeCAD:** `iaiep-system ... --build` builds both subsystems in about 3.5 minutes; hopper identical to its own
  build (`3e2bf42c…`, 134 checks), casing at the ESP's size (`380d0410…`, 57 checks), 0 failed.

**Next on this mechanism** (ADR-0020 "Not yet"): placement of the subsystems in the ESP frame and an ESP general
arrangement; repeated subsystems (a hopper per field); nested designations; the system record from the TSD.
Then step 3: load cases with a first calculation service.

## Where we left off (session 2026-12-04, late afternoon): company standards in the design basis

**Product owner (4 Dec):** proceed with the recommended order: (1) move the company standards of the current process
into the design basis; (2) an ESP-level record with the first interface, hopper to casing (G-4); (3) load cases and a
first calculation service.

**Step 1 done** ([ADR-0019](adr/0019-design-basis.md) "Progress"): platform defaults (material, density, general
tolerances, standard notes, bend rule) and the ESP domain defaults `esp.domain-defaults` 0.1.0 (42 values, all
assumed: hopper sizing rules, allowances, structural selections, structure materials, stiffener layouts). The
synthetic records keep only design values; the sizing file takes its rules from the design basis; the casing door-sill
minimum is a design-basis value (rule `door-sill-height` 0.2.0); stiffener layouts renamed
`hopper_stiffener_layouts` (pattern 0.5.0) and `casing_stiffener_layouts`; MCP what-ifs may change design-basis
values. The local confidential reference hopper record was renamed to match (`hopper_stiffener_layouts`).

**Verified:** FreeCAD geometry signatures unchanged (synthetic hopper `3e2bf42c…` 134 checks, casing `767c159d…` 57,
reference hopper `355e7a2c…` 132; all 0 failed); screen and reference screen-plate plans identical; sized demo hopper
identical; the hopper drawing's tolerance note now reads "EN ISO 13920 B/F (ASSUMED, E-03)". 181 unit/domain/worker
tests and 3 integration tests pass; Ruff, formatting and mypy pass.

**Next: step 2,** the ESP-level record with the hopper-to-casing interface (G-4).

## Where we left off (session 2026-12-04, afternoon): design basis, the bend rule first

**Product owner (4 Dec):** the engineering department is not involved at this stage; the open engineering questions
need a general fix that the company's rules replace later. RAG or TOML? Decision ([ADR-0019](adr/0019-design-basis.md)):
a **layered design basis as data** (TOML), with calculation services for formulas; RAG only later, to find a rule in
a company manual and propose a design-basis entry for approval.

**Built:**

- `iaiep.ekm.design_basis`: design-basis files with a level (platform, domain, company, project), values and tables
  with status, unit and source; a higher level replaces a lower one; same-level duplicates, changed table columns or
  units, and unnamed project files are refused. A record receives only the values it refers to, as parameters with
  the source `design basis <id>@<version> (<level>)`, and lists the files in effect in `design_basis` (also in
  `report.json` and `report.md`).
- `Content` loads the platform defaults (`src/iaiep/data/design-basis/platform-defaults.toml`) first, then domain and
  extra directories; `Content.compose` is the one way records are composed (CLI, MCP server, sizing, tests).
  `iaiep-build --design-basis DIR` adds company or project files.
- Expression function `lookup(table, key, ...)`: first matching row; keys match by `"*"`, `[low, high]`, text
  patterns or equality.
- **Bend rule:** platform default `bend_k_factors` = K 0.33 for every bend (assumed) and `bend_rule_note`. The
  synthetic screen records and the local confidential C screen plate and B suspension plate records look up K per bent
  element; their plans are identical, and the synthetic screen field's FreeCAD geometry signature is unchanged
  (`ca395d63…`, 80 checks, 0 failed). The synthetic company file
  `domains/esp/examples/design-basis/company_synthetic.toml` shows a company bend table.
- Tests: `tests/unit/test_design_basis.py` (lookup, layers, conflicts, project files) and a screen test with the
  synthetic company table. 181 passed; Ruff, formatting and mypy pass.

**Next:** the remaining rows of ADR-0019's table, one at a time (see "Recommended next work", item 5).

## Where we left off (sessions 2026-12-03, afternoon, and 2026-12-04): Sub1008-1 third slice, done

**Done:** Sub1008-1 baffles, flaps and guide cross bar (item 3 of "Recommended next work"), builder 0.13.0
(worker template unchanged), recorded in [ADR-0017](adr/0017-bent-plates-and-hole-patterns.md) "Progress".

**Built (general, no screen code):**

- **Capability `flat_plate`** (`iaiep.cad.build._flat_plate`): a flat-pattern plate from a 2D outline in a frame
  (origin, x_axis, y_axis; thickness towards x_axis × y_axis), so trapezoids and rectangles get their own DXF.
- **Capability `member`** (`_member`): a straight member of a catalogue section (channel, angle, H, tube, round bar)
  with optional `notches` (convex outline in the section plane, width along the member, positions as for holes),
  written as prism cuts. The platform's volume of a notched member is computed independently
  (`plan_geometry._notch_volume`, `clip_convex`).
- **Round bars** in the section catalogue (`kind = "round_bar"`, thicknesses default to the radius; tube and bar need
  depth = width).
- **Expression function `grid(a, b)`** for `each` over rows and columns.
- **Rule package `esp.screen-field` 0.2.0:** baffle support geometry (a strip bent to a closed triangle: diagonal,
  baffle centre offset and rise, support top), evenly spaced `baffle_levels_mm` from `baffle_rows`, constraints
  `baffle-on-diagonal` and `baffles-on-plates`. Rule tests pass.
- **Designation policy draft:** placeholder codes BF, BS, FL, RB, GB added.
- **Synthetic screen field** (`domains/esp/examples/inlet_screen_synthetic.toml`): 4 plates with 8 baffles (2 rows) on
  16 supports, 4 flaps with a round bar and 2 hooks each, and a notched L60x60x6 guide bar. 54 parts, sub-assemblies
  `Baffle-n`, `Flap-n`, `GuideBar`. Placement was checked independently: the baffle lies exactly on the supports'
  diagonal, and the supports' foot and return lie on the web.
- **Tests:** new capability tests (`tests/unit/test_capabilities.py`), screen test
  (`test_baffles_flaps_and_the_guide_bar_are_data_on_general_capabilities`), and sweep variants for baffle rows and
  baffles off a plate. **176 passed**; mypy passes.

**FreeCAD run (worker, about 5 min):** the synthetic screen field gives **80 checks, 0 failed** (54 parts; sub-assemblies
8 baffles, 4 flaps, 4 screen plates, 1 suspension plate, 1 guide cross bar). `model.no_interference` passes on all
54 parts: the guide bar's notches clear the plates, and the flap hooks clear the bar and flaps. The integration test
`test_synthetic_screen_field_end_to_end` now asserts the new roles, the renumbered plate marks (screen plate P3,
suspension plate P5) and the delivery list.

**Verified (4 Dec):** Ruff, formatting and mypy pass; 176 unit/domain/worker tests and 3 integration tests pass.

**Reference readings (confidential, local session note only, never commit):** the company's flap, baffle and guide
part drawings were read in this session (render with pymupdf to `/tmp`). The synthetic values are invented. A
confidential reference record of these parts is not written yet. Not modelled yet:

- the guide's 4 bent flat bars;
- the slot in the reference flap hook.

**Then:** referenced envelopes for parts of other deliveries; faster drawing export (ADR-0001 finding 20). The
screen build already takes about 5 minutes.

## Where we left off (session 2026-12-03): not-sized report, stable part identities

Items 1 and 2 of "Recommended next work" are done:

1. **Structural sizing reported as not sized.** Every build has the general check `design.structural_sizing`
   (`pass_unapproved_criterion`, "NOT SIZED"): plate thicknesses, profiles, stiffeners, supports and bracing are
   inputs, and no strength-sizing rule exists (E-02, E-03). The MCP server returns the same status for validations and
   variants.
2. **Part identities survive a resize** ([ADR-0007](adr/0007-edm-rules-library-generative-hopper.md) "Progress",
   builder 0.12.0). Columns, brackets and bracing are named by grid position (`Stub-A1`, `Bracket-B2-05`,
   `Bracing-1`), not by coordinates, so their part UUIDs stay the same.
   - **Geometry:** identical in every example and regression plan. The golden plans were renamed one to one.
   - **Resize result:** a hopper 1.5 times as long now shows 27 parts added and 1 removed, instead of 125 and 99.
     These remaining changes are real: extra stiffeners, and one stiffener split by a door.
   - **Reference hopper:** 132 checks, 0 failed. Geometry (257 parts), BOM, key values and reference differences are
     unchanged; 142 parts were renamed. **New geometry-signature baseline: `355e7a2c…`** (was `47cad94a…`).

**Verified:** 170 unit/domain/worker tests and 3 integration tests pass; Ruff, formatting and mypy pass.

**Next (recommended order):**

1. Sub1008-1: baffles, flaps and the guide cross bar.
2. Referenced envelopes for parts of other deliveries.
3. Faster drawing export (ADR-0001 finding 20).

The product-owner and engineering-owner questions above are still open.

## Where we left off (session 2026-12-01, later): experimental MCP server

**Product-owner decision (1 Dec):** start an experimental MCP server now, read-only and what-if, public data only ([ADR-0018](adr/0018-experimental-mcp-server.md)).

**Built:** `iaiep-mcp` 0.1.0 (`src/iaiep/mcp_server.py`, MCP Python SDK 2.3). It runs over stdio only. Its five tools, listed below, answer from the rules and the plan builder, without FreeCAD:

- `iaiep_list_content`
- `iaiep_validate_record`
- `iaiep_explain_value`
- `iaiep_plan_summary`
- `iaiep_compare_variant`

Records are named by file name in `domains/esp/examples`. Confidential and non-record files are refused, and nothing is saved. Tests: `tests/unit/test_mcp_server.py`, plus a smoke test over stdio.

**Try-out (product owner):** open the repository in VS Code (Dev Container) and start the server "iaiep" from `.vscode/mcp.json` (MCP: List Servers). In the chat, ask for example:

- "which records are there?";
- "why is the valley angle of the synthetic hopper what it is?";
- "what changes if the synthetic hopper is 9 m long, slot 7.5 m?";
- "can the inlet screen field have 6 plates?".

The try-out decides whether this interface becomes the base of the engineering manager (ADR-0014). Not in this version: write, approval, workflow and FreeCAD tools, and confidential data; these need a new ADR (permissions per role, audit, model-route classification, background jobs).

**Next, if nothing else is decided:** report structural sizes as "not sized" (about ¼ session), then Sub1008-1 baffles, flaps and guide bar. The questions for the product owner and the engineering owner below are still open.

## Session 2026-12-01: sizing flexibility

**Analysis (product owner's question, 1 Dec):** are rules, patterns and library flexible enough for changes in size of the whole ESP, a subsystem or a component? A plan-level sweep resized the synthetic hopper, casing and screen field. Shell geometry, slopes, capacity and support layout followed. Refused or silently wrong were:

- accessories at fixed positions on named panels;
- support brackets on longer hoppers;
- a per-joint list in the casing record;
- absolute hole and slot positions in the screen.

Not covered at all: structural sizing (thickness, profiles, stiffeners are inputs, there are no strength rules), an ESP-level record linking the subsystems (G-4), and library size families (G-2).

**Built (product owner: "go with your plan"), items 7, 1, 2 and 3 of the recommendation:**

- **Sweep as a regression test:** `domains/esp/tests/test_sizing_sweep.py`, 30 variants at plan level in about 1 s. Each must build, must fail a named rule, or must be refused for a real design conflict with a clear message. No known limit is left.
- **Relative placement:** placement expressions may use `host.width_mm` and `host.height_mm`. The synthetic hopper's doors are now centred in height, so its geometry changed slightly.
  - The reference hopper's accessories moved by at most 0.047 mm (the rounding of hand-transcribed positions). Its new geometry signature, `47cad94a…`, was the baseline until 3 Dec (now `355e7a2c…`, part renaming only).
- **Column hosts:** a column stands on the plate whose top edge it is beside. Inner columns of long hoppers were on the end walls. A hopper 1.5 times as long passes all 119 FreeCAD checks.
- **Derived lists:**
  - `esp.casing-shell` 0.2.0 derives the beam extensions per row joint.
  - The new rule package `esp.screen-field` derives the suspension plate length.
  - Hole runs can fill a length (`{from, to, pitch}`).
  - The synthetic screen field's geometry is unchanged.

Recorded in [ADR-0007](adr/0007-edm-rules-library-generative-hopper.md) "Progress" (1 Dec) and [ADR-0017](adr/0017-bent-plates-and-hole-patterns.md).

### Questions for the next steps (items 4 to 6 of the recommendation)

**Product owner: ESP-level record and interfaces (G-4; estimated 3 to 6 sessions for a minimal version):**

1. Should we now build an ESP-level record (one per ESP), holding the sizes shared by the subsystems (for example field length and width from the ESP code or TSD) and passing them to the subsystem records? Or should this wait for the Phase 2 EKM store?
2. Which interfaces first: hopper top to casing bottom, inlet screen to inlet funnel, others?
3. May the relationship kinds follow SysML v2 and AP242 (interfaces, constraints, relative placement), recorded in an ADR, as a concept-level mapping without licensed standards?

**Engineering owner: load and strength rules (E-02, E-03; mechanism 1 to 2 sessions, content depends on these answers):**

1. Design load cases for hoppers and casing walls: internal pressure and vacuum, dust load and density, temperature, wind, seismic; which apply where?
2. Design code and verification method (for example EN 1993 parts, a company design manual), and the safety factors.
3. Company rules for plate thickness, stiffener spacing and profile choice (tables or formulas); today they are inputs.
4. The bend rule (bend table or K-factor), already open from ADR-0017.
5. The source of section properties (section modulus, second moment of area) for a shared catalogue (G-1).

**Company data: library size families (G-2; 1 to 2 sessions):**

1. The sizes of the standard inspection doors in use, as a table; the level instruments' datasheets.
2. Which bought-in and standard items are company standards, and which are chosen per project.

Until the engineering answers exist, structural sizes should be reported as "not sized" rather than passed (about ¼ session, not yet done).

## Session 2026-11-30, night: Sub1008-1 inlet screen, second slice

**Built ([ADR-0017](adr/0017-bent-plates-and-hole-patterns.md), plan schema 7, worker template `weldment` and builder 0.11.0):**

- **Slots:** holes may be rectangles with rounded corners. They are cut in 3D and written to the DXF as closed outlines, with arc bulges for the corners. A flat bar is a bent plate with one leg and no bends.
- **Repeated elements** (`each` on an element): one instance per list item. Names and sub-assemblies are numbered, and designations count on (-SP1, -SP2, …). Identical instances share one sub-assembly drawing.
- **Synthetic screen field** (`domains/esp/examples/inlet_screen_synthetic.toml`): 4 plates side by side, 8 hooks through the slots of a suspension plate. 62 checks, 0 failed; the hooks clear the slots.
- **Confidential B suspension plate** (`data/reference/esp-project/suspension_plate_b_record.toml`): matches its part drawing exactly.

**Found ([ADR-0001](adr/0001-freecad-headless-execution.md), finding 20):** the drawing export recomputes the views in the GUI far more slowly than headless. A field of 6 plates with 852 holes needed about 15 minutes for its PDFs. The export now has a deadline per view, and the limits are settings ([workers/freecad/README.md](../workers/freecad/README.md), "Limits"). The company's full C screen field (about 1,600 holes) has therefore not been built yet.

**Next for Sub1008-1 (in order):**

1. Baffles, flaps and the guide cross bar: a flat plate from an outline (the flap is a trapezoid), a round bar, an angle with notches; baffles in a grid and flaps along the bottom edge with `each`.
2. Parts of other deliveries on the general arrangement as referenced envelopes (rapping system, support beams).
3. The company's screen field with both screens (B and C), after reading the C suspension plate drawing; it needs higher export limits, or item 4.
4. Faster drawing export for large perforated assemblies: done for the duplicated GUI recompute (ADR-0001 finding 21: the export reuses the views computed when the model opens, about 40 % faster); the detail views remain the most expensive part.
5. Drawing layout: true-shape views of bent parts, dimensions on part drawings, the long plate's dimension text collides with the section marker, sheets larger than their content.

The bend rule and the questions for the engineering owner below are still open.

## Session 2026-11-30, evening: Sub1008-1 inlet screen, first slice

**Product-owner decisions (30 Nov, evening):** the next subsystem is Sub1008-1, the inlet gas distribution screens (reference delivery, confidential), started with a narrow first slice: one C screen plate end to end, then the whole screen; parts of other deliveries on its general arrangement (rapping system 1009-5/WP110, bolts 1030) shown later as referenced envelopes; an assumed K-factor for bent plates, **clearly documented as open**.

**Built ([ADR-0017](adr/0017-bent-plates-and-hole-patterns.md)):** plan schema 6 with plates bent along straight lines (`bent_plate`: a walk of straight legs and signed bends, inner radius, thickness, swept along a length; exact lines and arcs in FreeCAD) and round holes on their flat pattern (all cut in one boolean); the general capability `bent_plate`; DXF flat patterns with the developed rectangle, one circle per hole and one line per bend; checks of volume (holes included), box, BOM and every hole and bend line in the DXF against the platform's own calculation. Worker template `weldment` and builder 0.10.0. No screen code.

- Synthetic example `domains/esp/examples/screen_plate_synthetic.toml` (a channel with 142 holes and two hooks bent back by 180°): 54 checks, 0 failed.
- Confidential reference record `data/reference/esp-project/screen_plate_c_record.toml` (git-ignored): 54 checks, 0 failed. Length and hole pattern exact; developed width and plate mass about 1 % below the part drawing. No K-factor explains that gap; it closes if the drawing's web dimension is an inside dimension. Details in the coding agent's local session note `sub1008-analysis.md` (not committed; confidential).

**OPEN, must be solved before any flat pattern is used for cutting:** the company bend rule. K = 0.33 is an assumed rule of thumb (parameter `k_factor`, status `assumed`; reported by `design.assumed_values`, written on every drawing and DXF). Questions for the engineering owner (E-02): the company bend rule (bend table or K per material, thickness and radius); whether the screen plate's web dimension is inside or outside; the hook blank length.

**Next for Sub1008-1 at that point (slots and arrays done in the night session):**

1. Slots and other hole shapes (the suspension plates have rectangular slots with corner radii).
2. Arrays of parts without a shell host: screen plates side by side in the screen plane, baffles in a grid, flaps along the bottom edge; one record for the whole screen with its sub-assemblies.
3. Baffles, flaps, suspension plates and the guide cross bar as data (bent strips, a hinge bar, an angle with notches).
4. Parts of other deliveries on the general arrangement as referenced envelopes (like the inspection door).
5. Drawing gaps seen on the PDFs: true-shape views of bent parts, dimensions on part drawings, the dimension text of the long plate collides with the section marker, the second sheet is mostly empty.

Also open from before: the level indicator items below (the protective cover can now be one bent plate, ADR-0017), the hopper reference revision and the ESP-assembly recommendations.

## Session 2026-11-30, afternoon: step 2.1 complete, level indicator

**Outcome:** step 2.1 is complete and validated (commit `b4388a5`); the level indicator's instrument rod and its protection check were added (commit `7eb5904`); the rest of the level indicator is still open (below).

### Step 2.1: sections, details, several sheets (ADR-0016 D-1, D-4, D-5)

Built (synthetic hopper: general arrangement on 2 A2 sheets, 131 checks, 0 failed):

- **Data:** `drawing_layout.sections` (`id`, main `view`, `point` expression on the cutting plane, `normal`, optional `x_direction` and `scale`, `when`) and `drawing_layout.details` (`view` = main view or section `id`, `centre` expression, `radius_mm`, `scale`, `each`, `when`) in `iaiep.ekm.model`. Pattern `esp.hopper-trough` 0.4.0: section A-A across at mid length (1:20), B-B along the centre line (main scale), details C, D (tier joints, `each`), E (top edge), F (slot) on A-A.
- **Plan:** `SectionView`, `DetailView` in the drawing definition; letters A, B, … without I, O, Q (`iaiep.cad.plan.letters`), sections first; refused: normal not perpendicular to the main view, x direction not perpendicular to the normal, a scale that is not ISO 5455 preferred, a detail on an unknown view.
- **Worker** (template `weldment` 0.7.0): sheet 1 as before; sections and details on sheets 2…n, packed highest-then-leftmost (`layout.pack_sheets`), sections sized with the detail circles drawn on them, computed views re-centred (`drawing.centre_view`), label and scale under each ("SECTION A-A", "SCALE 1:20"), title block "sheet n/m" and status marking on every sheet. One PDF per sheet; the platform merges them per drawing (`iaiep.cad.worker.merge_sheets`).
- **Checks:** `pdf.sheets` (one page per sheet), `pdf.views` (every label with its scale), `pdf.status_marking` per page, `native.drawing_pages` covers every sheet, per-sheet title block checks; the register lists sheets and views.
- FreeCAD facts: ADR-0001 finding 19; spike `spikes/drawing-set`.

Step 2.1 completion:

1. PDF test helpers are consolidated and the Pydantic warning is removed.
2. A hopper test asserts sections A and B, details C through F, and all details on section A.
3. Worker template `weldment` and the builder are both 0.7.0.
4. The synthetic casing, synthetic hopper and confidential reference hopper build with 0 failed checks; the integration suite passes.
5. ADR-0016 and README describe the several-sheet result.

Still seen on the PDFs: sub-assembly drawings have no dimensions; views follow the hopper axes (sloped panels are foreshortened; a view normal to the panel is needed); sheet and scale choice of sub-assembly drawings leaves large empty sheets.

### Level indicator: modelled incompletely (found 30 Nov afternoon)

In section A-A the parts outside the wall (pipe, flange, instrument envelope) lie on one axis, but inside the hopper only the protective cover is drawn, 150 mm above the axis, so it looks like a broken continuation. Cause: the library items (synthetic and the confidential company item) were transcribed by hand from the company's level stud and protective cover drawings, and what those do not show was assumed (the item's `source` says so):

- the bought-in level instrument is only a cylinder outside the flange; **its rod inside the vessel (what the cover protects) is not modelled**;
- the cover position (ridge 150 mm above the axis) was assumed, not measured on the panel drawings; the cover's angle bar is not modelled; the cover is two flat legs instead of one bent plate;
- the stud is one flange disc; the reference has a weld plate, a bolted blind flange with gasket and a threaded socket for the instrument.

The pipe outside the wall, its length and the tilt agree with the reference. Details with drawing references: local session note `level-indicator-analysis.md` in the coding agent's session files (not committed; confidential).

Proposed fix (general, data only where possible): (1) the instrument as its own bought-in library item with datasheet values (connection, housing, rod length and diameter, mass), referenced by the stud item; (2) the instrument's part inside the vessel as a rod on the axis, and a general check that a protected part lies under its cover; (3) the cover position and angle bar from the panel drawings, the cover as one bent plate; (4) the stud as weld plate, blind flange, gasket, bolts and socket.

**Progress 30 Nov 2026, evening:** instrument library data now supports optional datasheet fields for housing, connection and sensing rod. The synthetic nozzle declares explicit assumed rod values and the placement capability creates a solid instrument rod into the vessel. A general `model.instrument_rod_protected` check requires every modelled rod to have a shield in the same zone. The reference library item does not invent rod datasheet values; only its existing modelled envelope remains where those values are absent. Profile BOM marks are globally unique, preventing collisions between bracing and instrument rods. Worker template and builder versions are 0.9.0 for this change.

Still to model: the reference cover ridge and angle bar, single bent plate geometry, and weld plate/blind flange/gasket/bolts/socket stud details. These remain blocked by measured/datasheet values and are not guessed.

**Decisions / input needed from the product owner:**

1. The instrument's datasheet values for the order code on the reference general arrangement (rod length and diameter, housing size, mass); they are not decoded from the order code by guessing.
2. Order of work: finish and commit step 2.1 first (recommended), then the level indicator fix.
3. Still open from earlier: the valid reference revision of the hopper (drawings used, or the later revisions in the zips of 5 Sep and 17 Oct 2025); whether to record the ESP-assembly recommendations (reference frames and interfaces in records, an assembly ADR with the casing step, an analysis-model ADR later).

## Session 2026-11-30, morning: plan steps 1 and 2.0 done

**Product-owner goal (29 Nov):** complete the drawing creation system, get the hopper drawing set correct against the reference, then apply the same system to a new subsystem with data only. This brings Phase 4 CAD work forward while Phase 1 is built; requirement analysis and TSD work stay frozen.

**Principles agreed in this session** (ADR-0007, restated so they are not lost):

- The core (`src/iaiep/`: builder, capabilities, placement, rules, checks; the FreeCAD worker; the drawing code) knows no equipment. A subsystem is data: an EKM record, rule files, a pattern, library items and a designation policy (TOML).
- A new subsystem needs code only when its geometry needs a building block (capability) or a mounting type that does not exist yet. That code is written once, in general form, and reused by every later subsystem; no code for one equipment type.
- A standard part that fits an existing mounting (`wall_opening`, `nozzle`) is added as a library item file plus a `[[components]]` entry, no code. A new kind of mounting is a one-time general change in `iaiep.ekm.library` and `iaiep.cad.placement`. Library items are fixed-size until parametric families exist (G-2).
- Drawings follow the IAIEP drawing profile ([ADR-0016](adr/0016-drawing-profile.md), v4 Appendix C.7): ISO 5457/7200/5456-2/5455/128/3098/129-1, **ISO 2553 weld symbols**, EN ISO 5817 level C and EN ISO 13920 B/F assumed (E-03), ISO 7573/6433. No company CATIA template exists for the concept prototype; the reference general arrangement drawing (confidential, `doc/drawings/Sub1003-1 …`) is the comparison for F-1.
- **3D first (ADR-0016 D-15 to D-17; ISO 16792, ISO 29845, IEC 61355-1):** one 3D model per record is the master; the general arrangement, sub-assembly and part drawings are generated views of it, each scoped to one node of the product structure. Overlap (a part in several drawings) is intended; nothing is drawn twice. Drawings per subsystem now; an ESP general arrangement later, as a view of an ESP model assembled from the subsystem models (after G-4).

**Done this session:**

- **Drawing profile ([ADR-0016](adr/0016-drawing-profile.md), v4 Appendix C.7; commit `eb7cc77`):** lists what the drawings already do and what the drawing set still needs; drawing standards added to the standards register (section 4; editions not verified online, iso.org refused requests).
- **Fabrication sub-assemblies ([ADR-0015](adr/0015-fabrication-sub-assemblies.md), ADR-0001 finding 17; commit `5a9be37`):** every hopper panel with what is welded onto it, and every bracing frame, is a sub-assembly (plan schema 4); the overview parts list groups identical sub-assemblies with drawing numbers `<number>-A<n>`; new checks `bom.assemblies`, `bom.assemblies_mass`, `native.assembly_drawing_numbers`.

### The plan

1. **Hopper restructure: done (30 Nov).** The hopper is a normal EKM record built by `iaiep-build`, like the casing; the hopper input format, its converter and `iaiep-hopper` are removed. Remaining hopper code is only verification (`iaiep_esp.hopper.checks`, registered per pattern) and sizing. Summary in ADR-0007 "Progress" (2026-11-30).
2. **Drawing set, one ADR-0016 item at a time**, each compared with the reference drawing:
   0. **Done (30 Nov), see ADR-0016 "Progress" and the ADR-0015 amendment.** One model, many drawings (D-15 to D-17): nested sub-assemblies (ADR-0015 amendment), a drawing scope per document (record, sub-assembly or part), one PDF per scope generated from the same model, parts lists showing direct children with their drawing numbers, a generated drawing register and delivery list. The ESP-level general arrangement waits for subsystem interfaces (G-4).
   1. several sheets; section and detail views with their own scales (D-1, D-4, D-5); which sections and details is data in the pattern
   2. welds as data in the plan (joint, type, throat, side, length/spacing, workshop/site) and ISO 2553 symbols in TechDraw (D-8)
   3. general requirements block, item balloons, parts-list layout (D-9 to D-12)
   4. sub-assembly drawings (`<number>-A<n>`) and part drawings where a flat pattern is not enough (D-13)
3. **Missing hopper parts** the views must show (alongside step 2): corner plates, bent protective covers, top panel details; the conveyor (own sub-assembly, probably a new general capability).
4. **F-1 review** of the hopper drawing set against the reference with a checklist (product owner or engineering owner); corrections in data only.
5. **Next subsystem: Sub1002-1 casing walls** (reference drawings available; the synthetic casing already builds without casing code). What it lacks shows which general pieces are missing. Other Sub1002 parts (hot roof, insulator compartments, primary structure) probably need new capabilities.

### Step 2.0 result (one model, many drawings, 30 Nov)

- `iaiep-build` writes one PDF per scope (`<drawing number>.pdf`): the general arrangement and one assembly drawing per sub-assembly item, plus `register.md`/`register.json` (drawing register with scope and part UUIDs, delivery list, sub-drawing list). Synthetic hopper: 11 drawings (the lower part `-A1` contains the bottom panels `-A2`, `-A3`); the reference hopper gets the same structure.
- Nesting is data: `[[assemblies]]` in the pattern (`esp.hopper-trough` 0.3.0: `LowerPart` contains `*-T1`). Plan schema 5, builder 0.6.0, worker template `weldment` 0.6.0.
- Interim drawing numbers shortened to `<project>-<unit>-<sequence>` (`P0000-HOP-0001`; product owner, 30 Nov) so that `-A<n>` fits the title block field (check `title_block.fits`); the local reference record was changed the same way.
- Seen on the PDFs, for step 2.1: sub-assembly drawings have no dimensions; views follow the hopper axes (sloped panels are foreshortened; a view normal to the panel is needed); the automatic sheet and scale choice leaves large empty sheets (for example a 2.6 m end panel on A1 at 1:10).

### Step 1 result (hopper restructure, 30 Nov)

- `iaiep-build RECORD --out DIR` loads the content of the record's domain by itself (entry point `iaiep.content`); `--library data/reference/library` adds the confidential company items, `--reference FILE` the reference comparison. A record may name a pattern (`pattern = "esp.hopper-trough"`); the domain checks for that pattern run automatically (entry point `iaiep.verification`).
- The local confidential reference record is `data/reference/esp-project/hopper_record.toml` (converted once from `hopper_case.toml`, which is kept only for history; never commit either).
- Proven identical to the old route: synthetic plan and drawing (192 parts), reference geometry signature, key values and the 38 reference differences; only 5 new constraint checks added (unapproved).
- **Not changed on purpose:** `skills/engineering/requirement-analysis/SKILL.md` line 83 still names `HopperCase` as an example of a target schema. Any text change to that skill changes local-model behaviour and needs a live evaluation (about 15 min on Ollama); change it only together with such a run.
- **Open questions for the product owner:** which reference revision is valid for the hopper (the drawings used, or the later revisions in the zips of 5 Sep and 17 Oct 2025 in the hopper folder); whether to record the ESP-assembly recommendations (reference frames and interfaces in records now, an assembly ADR with the casing step, an analysis-model ADR later).

## Earlier: session 2026-11-29 (day): Phase 1 started

**Phase 1 – organisational foundation ([ADR-0014](adr/0014-phase-1-organisational-foundation.md)).** Product-owner decisions (29 Nov): no user interface yet (debug messages; the final product will be a modified VS Code as "engineering manager"), agents use the local Ollama server, local demo users (`--as MEMBER`, no login), demo = a hopper project through the departments.

Built:

- `config/organisation.toml`: four departments, six roles, two demo people (product owner, engineering owner) and four agents (intake, design, CAD, verification). Validated on load; approval and release can never be held by an agent.
- `config/workflows/esp-hopper.toml`: intake → design → CAD → independent verification → human approval gate.
- PostgreSQL (`iaiep.db`, forward-only SQL migrations, `iaiep-db migrate`): organisation, projects, tasks, artifacts with SHA-256, task inputs, and an **append-only event log** (a trigger refuses updates and deletes).
- `iaiep.work` (core, no equipment knowledge): engine (assignment by department, permission and competency; independence of verification; human-only approval; every refusal logged; interrupted tasks failed and retryable; input files checked against their recorded hashes), services registered by entry points, and `iaiep-org` (load, members, create, run, approve/reject, retry, status, history, provenance).
- `iaiep_esp.services`: the four ESP services wrap the existing pipeline. The verification agent rebuilds the plan from the input set and re-runs the general checks on the delivered files, and checks the files against the hashes the CAD run reported.
- Tests (`tests/unit/test_work.py`, 9 tests) run against a throw-away schema; CI now has a PostgreSQL service. The dev container no longer starts NATS (a remnant of spec v3.0); its model default is `qwen3:30b-a3b-16k` with `LLM_CONTEXT_TOKENS=16384`. **Rebuild the dev container** to apply this; until then pass both variables explicitly.
- Vocabulary clean-up: the unused tool IDs `esp.hopper.resolve_rules` and `esp.hopper.calculate` (replaced in skill 0.3.0) were removed.

Results:

- **Replay demo (A2 without the model, A3, A4):** all four agent tasks done (F-3 passed, CAD 75 checks with 0 failed, verification conforms). The CAD agent and the product owner were refused at the approval gate (both logged); the engineering owner approved. Provenance shows for every file the task, agent, time, input hashes and the skill or generator version; it starts at the hashes of the project's input files.
- **Live run on Ollama (A2): passed 29 Nov** after a regression: skill 0.2.1's wording made the local model submit 1 of 23 fields (twice), although the 0.2.0 text passed. Product-owner decision: keep the v4 wording and make the runner ask the model again for fields left out (ADR-0006 amendment). With skill 0.2.2 the live project passed F-3 23/23 (all fields in the first submission) and ran through design, CAD and verification to the engineering owner's approval. Lesson: a skill text change is a behaviour change and needs a live evaluation.
- **OpenRouter (29 Nov, product owner):** model route now set only in `.env` (the dev container used to override it); OpenRouter is allowed for synthetic and public data only (route classification `public`, Appendix C.2). Same model `qwen/qwen3-30b-a3b`: **36 s instead of 15 min**, but F-3 failed with 1 invented value: it reported "sticky dust: yes" from "may become sticky" (local Qwen had flagged it ambiguous), and it quoted the prompt-injection line as a source (rejected by the runner, field flagged, 12 mm never passed). Findings: every route (provider + model) needs its own F-3 evaluation, and the runner cannot check yes/no judgements against their quotes (gap; a hedge-word rule for yes/no values is a candidate fix).
- **Hedge rule and readable conversation (29 Nov, product-owner choice "both"):** a yes/no answer quoted from a hedged statement ("may", "if", "to be confirmed" …) is now reported as ambiguous (ADR-0006 amendment). Re-run on OpenRouter `qwen/qwen3-30b-a3b` (37 s): **0 invented**, sticky dust flagged; F-3 still failed narrowly because the model applied the minutes' 5 kN/m² for platforms to the roof as well (flagged conflicting; non-critical 93 %, need 95 %). The output limit is configurable (`LLM_MAX_OUTPUT_TOKENS`); without it OpenRouter reserved credit for 65,536 tokens and refused the stronger models (402). **Model comparison (Claude Sonnet 5, GPT-5 mini) pending an OpenRouter credit top-up.** Every run now writes `conversation.md` next to `record.json` (prompt, model reasoning, answers, follow-up, checks, and per field: model claimed vs runner concluded); `uv run iaiep-conversation RECORD.json` renders older records.
- **Retry bug found and fixed:** a retried task collided with the file records of its failed attempt. Tasks now count attempts; every attempt has its own folder (`<task>/<attempt>/`), its files stay recorded with the producing version (v4 §10.2), and later tasks read only the latest attempt. Test added.

## Earlier: where we left off (session 2026-11-28)

**v4.0 adopted (ADR-0008).** The product owner replaced spec v3.0 by the v4.0 system description: no mix, no backwards compatibility. Decisions:

- `doc/IAIEP_System_Description_v4.0.md` (converted from the docx; version labels corrected from "3.0" to "4.0") is the only governing document. Added on adoption: **Appendix B** (F-1 to F-7 and GE-01 to GE-08 as phase acceptance criteria: F-3 in Phase 3, the rest in Phase 4; go/no-go checkpoint after Phase 4) and **Appendix C** (decisions the code relies on, with their old IDs: D-15, D-16, D-04, parameter status, S-01 skill packages, E-01 to E-05 and the new E-06 designation policy). Everything else in v3.0 lapsed (phase plan, walking skeleton, technology register, messaging, drawing standard profile).
- **Existing code refactored once, then frozen** (kept green, no features until its phase): `iaiep.edm` → `iaiep.ekm` (`EkmRecord`, schema 2); persistent UUIDs on records, library items, input sets (case schema 2) and sizing files, derived UUIDv5 for elements, components and generated parts (rename-stable with an explicit `uuid`); reference designations per aspect (`=` `-` `+` `%`) checked against the **draft** policy `esp.designation-draft` (placeholder codes, not IEC 81346-2); plan schema 3 (part `uuid`, `reference_designation`); worker template `weldment` 0.4.0 stores `IaiepUuid`/`IaiepReferenceDesignation` and lists `part_uuids` on the BOM; new checks `bom.identities`, `native.identities`, `design.designations`; generator `esp.hopper` 0.11.0; skill `esp.hopper-design` 0.4.0. Geometry, BOM quantities and drawings are unchanged (regression plans match).
- Code, skills and READMEs refer to v4 sections, Appendix B/C IDs and ADRs only. ADR-0001 to ADR-0007 are kept as records; their section numbers refer to the archived v3.0.
- **Clean-up audit (28 Nov, evening):** every module is referenced and every remaining v3 term was replaced. Removed the unfinished, never-wired streaming output and transcript of the requirement-analysis runner (`transcript.py`, `on_text`; the "finish or drop" item below: dropped) and the unused constant `BRACKET_FUNCTIONS`. Skill text bumps: `engineering.requirement-analysis` 0.2.1, `esp.hopper-design` 0.4.1. Deliberately kept: the spikes (records of ADR-0001, ADR-0002, ADR-0005), ADR-0001 to ADR-0007, the archived specs, the evaluation records of 23 Nov and the rule `source` texts (provenance as written), and `EkmRecord.relationships`/`derived_relationships` (v4 §5.2, §7.2; input for P0-4).

**v4 Phase 0 spikes: all done 29 Nov** (ADR-0009 to ADR-0013). Phase 0 is complete; Phase 1 (EOM) can start (ADR-0008):

1. ~~**P0-3 AP242 toolchain**~~ **done 29 Nov, [ADR-0009](adr/0009-ap242-toolchain.md)** (`spikes/ap242/`): the worker writes AP242DIS (edition-1 generation; OCCT 7.8.1 cannot write newer AP242) as a flat list of 192 part products without UUIDs, designations, materials, colours or PMI. Proven route: nested structure record → owner → part from `App::Part` groups, and identity as user-defined attributes `iaiep_uuid`/`iaiep_reference_designation` added by a deterministic pure-Python post-processor; OCCT reads the result unchanged. Implementation is Phase 4 work. **Open:** CATIA import (F-2) and whether CATIA shows the attributes; no CATIA access for now. Pythonocc in the worker image cannot create XDE documents.
2. ~~**P0-1 SysML v2 environment**~~ **done 29 Nov, [ADR-0010](adr/0010-sysml-v2-environment.md)** (`spikes/sysml-v2/`): SysML v2 text generated from the requirement-analysis result (23 requirements with sources as metadata, ESP structure, hopper UUID, `satisfy` links) validates headless with the pilot implementation 0.63.1 in Docker (about 23 s) and round-trips through the Systems Modeling API JSON (23/23 sources, UUID, links). The validator does not check units; element IDs change on every parse (identity stays in IAIEP metadata). No repository yet: the reference API server has no image; SysON 2026.11.0 runs but its REST API cannot write model content and differs from the standard for project creation. Repository choice deferred to Phase 2.
3. ~~**P0-4 EKM technology**~~ **done 29 Nov, [ADR-0012](adr/0012-ekm-storage.md)** (`spikes/ekm-store/`): the hopper as a dependency graph (306 nodes; 500 copies: 131,543 nodes) in PostgreSQL 17 (recursive CTE), Apache AGE and Jena Fuseki; all answers correct. Impact query on 500 hoppers: PostgreSQL 0.7–0.9 s, Fuseki 1.8–4.9 s, AGE about 260 s. **Decision: PostgreSQL** (objects, typed relationships, JSONB documents). Content findings for Phase 2: provenance is mostly text (1 of 67 parameters links to its requirement), element-to-element dependencies are implicit by name, impact sets are large (199 of 306 nodes) and must be grouped. Running the demo for this spike uncovered a regression (sized hopper inherited base-case accessory positions); fixed in `3b732c6` with a regression test.
4. ~~**P0-5 Standards edition register**~~ **done 29 Nov, [standards-register.md](standards-register.md), [ADR-0011](adr/0011-standards-register.md)**: SysML 2.0/KerML 1.0/API 1.0 formal (free); IEC 81346-1:2022, 81346-2:2019 (Ed. 3 at final draft), ISO 81346-10:2022 (power plants); AP242: the worker writes Ed. 1 (2014), current is Ed. 4 (2025); CAx-IF user-defined attributes 1.8 and persistent IDs 1.8. Company copies of the paid standards: unknown (product owner).
5. ~~**P0-2 IEC 81346 designation policy**~~ **done 29 Nov for the concept prototype, [ADR-0013](adr/0013-designation-policy-concept-prototype.md)**: the company uses KKS (product owner; the company parts-list template has a "Drawing / Specification / KKS" column, empty of KKS codes in the reference delivery). Internal structure follows IEC 81346 principles; KKS is recorded as an additional designation scheme of the same object (Phase 2). Proceeding without licences is fine for the concept prototype: placeholder codes, no copied standard content, no conformance claims, everything DRAFT. E-06 stays open for production use.

## Earlier work under spec v3.0 (archived)

The sections below record the work done under the archived spec v3.0. Their phase numbers and section references are v3.0's; names like EDM are now EKM.

### Where we left off (session 2026-11-27)

**Latest (evening 27 Nov): ADR-0007 accepted; migration step 1 (prototype) built, awaiting go/no-go.** Starting step 6 showed that the hopper was still a programmed solution (topology fixed in Python, rules in code, `calculation.py` a second hand-written hopper), contrary to spec §1, §12.4 and GE-04. The product owner decided: sizes from data and rules, standard products keep their size, rules per sub-assembly, the AI proposes the configuration, generic checks plus rule checks, draft rule files revised later with the engineering owner. **[ADR-0007](adr/0007-edm-rules-library-generative-hopper.md) (accepted)** records the design and the step 1 results (see its "Progress"):

- New core modules, no equipment knowledge: `iaiep.rules` (rule files, restricted expressions, engine), `iaiep.edm` (design model, patterns, component library), `iaiep.cad.shell`, `iaiep.cad.placement`, `iaiep.cad.build`, and the command `iaiep-build`. Plan schema 2, worker template `weldment` 0.2.0 (prism cuts, bought-in items, openings in DXF).
- The hopper wall panels now come from the EDM and the rule file `iaiep_esp/data/rules/hopper-shell/rules.toml` (generator `esp.hopper` 0.8.0); identical to the programmed generator on 7 variants, the sizing demo and the reference case (77 checks pass on all three pipelines; geometry, BOM and flat patterns unchanged).
- Second sub-system: casing walls with two synthetic standard doors from the same machinery, no casing code (`uv run iaiep-build domains/esp/examples/casing_wall_synthetic.toml --rules domains/esp/src/iaiep_esp/data/rules --library domains/esp/src/iaiep_esp/data/library --out out/casing-synthetic`, 17 checks pass).
- **Step 2 built (go/no-go evidence, see ADR-0007 "Progress"):** beams, stiffeners, supports, brackets and bracing come from five general capabilities (`iaiep.cad.members`) plus data (rule package `esp.hopper-structure`, pattern `hopper-trough`); the hopper plan comes entirely from the EDM. Equal to the programmed generator within 0.0011 mm on 9 cases; the reference pipeline is bit-identical; all pipelines pass 77 checks. The casing reused the beams and stiffeners with data only. Risk noted: the bracket layout vocabulary is shaped by our simplified bracket.
- **Step 3 built (28 Nov):** the independent hand-written hopper (`calculation.py`) and the programmed generator (`geometry.py`, `parts.py`, `rules.py`) are removed. Checks are general (`iaiep.cad.checks`: model against plan, BOM, DXF, PDF, native model, rule constraints also on measured values, assumed values) plus independent key values for the hopper (`key_values.py`). Keep-out region and drawing layout are data in the pattern. All three hopper pipelines are bit-identical to step 2 (72 checks, 0 failed); regression plans in `domains/esp/tests/golden/`. Skill `esp.hopper-design` 0.3.0 (draft).
- **Step 4 built (28 Nov):** inspection doors and level indicator nozzles (pipe, flange, bought-in probe, protective cover) are library items placed on the wall panels from a generic `components` list in the input set; stiffeners are interrupted at them; new general check `model.openings`; access and withdrawal zones are keep-out regions. Synthetic and reference hoppers: 82 checks pass. Reference items are confidential (`data/reference/library/`, run with `--library data/reference/library`). Open question for the engineering owner: the reference end door does not fit the lower end wall as modelled (see ADR-0007).
- **Next:** step 5 (the AI proposes the configuration and accessory positions through `esp.hopper-design`), step 6 (GE-04 cases); then the conveyor and the drawing set. Corner plates and heating are still missing.

**Paused after:** ADR-0005 migration steps 1–3 (below), after the first end-to-end demo *customer documents → requirement-analysis skill → hopper input set → drawing* (synthetic case). Not pushed. Uncommitted and not part of that commit: streaming model output and a readable transcript of the execution record (`src/iaiep/extraction/requirement_analysis.py`, `src/iaiep/extraction/transcript.py`), from an unrecorded session: finish (wire `on_text` and `transcript` into `iaiep-tsd-extract`, add tests) or drop.

### Hopper as an operation plan (done 27 Nov, ADR-0005 steps 1–3)

- Plan schema v1 `iaiep.cad.plan` (plates, profiles, tubes, half-space cuts, keep-out regions, drawing definition); generator `iaiep_esp.hopper.plan` (`build_plan`); the geometry rules moved unchanged from the worker into `iaiep_esp.hopper.geometry` and `iaiep_esp.hopper.parts`. Worker: executor `iaiep_worker/operations.py` and generic template `weldment` 0.1.0; the template `esp_hopper.py` and all hopper geometry are gone from the worker. Skill `esp.hopper-design` 0.2.0 follows.
- **Parity** with template 0.6.0 on 14 cases (synthetic, reference, sizing demo, 11 variants: shorter, longer, narrower, wider, taller, lower, pyramidal, 2 and 4 tiers, thicker plate, end wall bend inside a tier): identical geometry signatures, BOM, flat patterns, measurements and drawing checks; only the title block line and PDF size differ. The pyramidal variant (slot 400 × 400) fails the placeholder valley criterion on both paths, as a design result. The sweep scripts were temporary (`/tmp`); recreate from ADR-0005 notes if needed.
- Valley angle and capacity are no longer "measured" by the worker (they were computed from parameters); checks take them from the plan geometry and say so; wall slopes are now measured on the model's plates.

### Gaps against the reference overview drawing (reviewed 27 Nov)

The generated hopper has the structural skeleton (panels, stiffeners, tier and top beams, supports, simplified brackets, bracing). Missing, in the planned order:

1. **Step 6 accessories** as plan operations: inspection doors (bought-in, framed openings in the lower end and side panels, about two per hopper), level indicator sockets, protective covers inside over the level indicators, corner plates at the plate joints. A `cut` with a prism (openings) is the first new operation.
2. **Conveyor** under the slot (the largest single missing part), with its flange connection to the hopper lower part.
3. **Drawing set**: the reference has two A1 sheets with four elevations, top view, about 8 sections and 10 details (1:5–1:50), weld symbols, general requirements and a parts list **by sub-assembly** (top panels, mid wall panels, lower part, bracing, covers, conveyor, bought-in parts), each pointing to its own part drawing. Ours: one overview sheet with a flat list of every piece. Needs `group` operations (sub-assemblies) and the rest of ADR-0005 step 4.
4. Fabrication details (plate corner joints, top panel joints, stiffener end welds, copes): later.

### Hopper from the requirement analysis (done 27 Nov)

- `iaiep_esp.hopper.sizing` (`uv run iaiep-hopper-size EXTRACTION_DIR --sizing SIZING.toml --out DIR`) joins the skill output (`found` values only), a sizing file and a base case into `case.json` plus `sizing.md`, a table of where every value comes from. The sizing file holds the ESP sizing results customer documents do not give (top size, conveyor slot), a person's **decisions** for critical fields the extraction left ambiguous/conflicting/missing (a decision for a found field is refused), and the sizing **rules** (dust share, storage time, end wall offset and vertical part, valley angle for sticky/non-sticky dust, tier height). The rules are **assumed, not approved** (E-02, Q1–Q5 in [tsd-hopper-mapping.md](tsd-hopper-mapping.md)); their sources say so. The height is the lowest that meets the valley angle and the storage volume, found with the independent calculation. `iaiep-hopper` now also reads JSON cases.
- Demo (about 1.5 minutes; replace `--replay ...` by nothing for a live model run, about 15 minutes):

```bash
C=skills/engineering/requirement-analysis/tests/cases/tsd-synthetic-1
uv run iaiep-tsd-extract $C/case.json --out out/demo/extract \
    --replay tests/evaluation/requirement-analysis/tsd-synthetic-1/run-2026-11-23.record.json
uv run iaiep-hopper-size out/demo/extract --sizing domains/esp/examples/hopper_sizing_synthetic.toml --out out/demo/case
uv run iaiep-build out/demo/case/ekm_record.json --out out/demo/hopper
```

- Result: 7600 × 3800 × 3600 mm, 3 tiers of 1200 mm, 6 mm plate from the specification; the engineer's "sticky dust" decision raises the valley angle to 60° and the height from 3000 to 3600 mm. 77 checks, 0 failed (2 against unapproved criteria).
- Gaps shown as open issues in `sizing.md`: the steel grade is not an extraction target (the base case's S235JR is used, the synthetic specification asks for S355J2+N); no strength check (design pressure is ambiguous anyway); heating and level indicators are required but not modelled (step 6); material, profiles and stiffening come from the base case.

### Session 2026-11-23

**Paused after:** the requirement-analysis skill runner (the first skill that runs, ADR-0006). Nothing is half-done in code. All work up to `1a44080` is pushed; the TSD importer (`3d8b82b`) and the skill runner are committed locally, not pushed.

Before every commit: scan the staged diff for customer names, project names and real values (D-15). On 23 Nov two confidential TSD spreadsheets were removed from the then-unpushed commits before anything was pushed; GitHub never received them. Never use `git push --mirror` (old local agent checkpoints under `refs/agents/` still contain them).

### Requirement-analysis skill runs (done 23 Nov, ADR-0006)

Chosen over starting with `esp.hopper-design`: the hopper pipeline is already deterministic, its open rules are not approved (E-02) and its plan output waits for ADR-0005; requirement analysis is the spec's Phase 1 skill (F-3) and the TSD importer gives it a ground truth.

- `src/iaiep/skills/`: loads and validates a skill package (manifest, frontmatter/directory/`skill_id` agreement, tool and permission vocabulary, schemas) and computes the canonical package hash (§6.8.3). A unit test validates every package in `skills/`.
- `src/iaiep/extraction/requirement_analysis.py`: Phase 1 runner. Refuses before any model call when a source exceeds the route's classification (`LLM_ROUTE_CLASSIFICATION`, default `public`), cannot be read, or the prompt may not fit (`LLM_CONTEXT_TOKENS`); detects truncation afterwards. The model reports values and units exactly as written; code checks every quote on its page, checks that number and unit occur in the quote, converts units (`iaiep.units`), adds open issues and the summary, and validates the output schema. `src/iaiep/documents.py` reads PDF (text layer) and text files per page.
- `src/iaiep/extraction/evaluation.py`: F-3 scoring (correct, flagged, wrong, invented, needs_review).
- ESP: `iaiep_esp.tsd.target` (23 hopper-relevant TSD fields, **criticality is a developer draft** for the engineering owner) with `expectations_from_tsd` (TSD as ground truth), and `uv run iaiep-tsd-extract CASE.json --out DIR [--expected FILE | --tsd TSD.xlsx] [--replay RECORD]`.
- Skill 0.2.0 with the synthetic case `skills/engineering/requirement-analysis/tests/cases/tsd-synthetic-1` (positive, missing, ambiguous, conflicting, prompt injection). Live runs: `LLM_MODEL=qwen3:30b-a3b-16k LLM_CONTEXT_TOKENS=16384 uv run iaiep-tsd-extract skills/engineering/requirement-analysis/tests/cases/tsd-synthetic-1/case.json --expected skills/engineering/requirement-analysis/tests/expected/tsd-synthetic-1.json --out out/extract`.
- **Results:** run 1 (skill 0.1.0) failed F-3: the model added `kPa` to a unitless pressure (2 invented values) and cited 4 genuine quotes on the wrong page. With the unit-in-quote check, page correction and candidates from quoted statements, run 2 (skill 0.2.0, fresh) **passed F-3: 23/23 correct, 0 invented**, 17 minutes on CPU; the model repeated both mistakes and the runner caught them. The prompt injection was ignored and raised as an open issue. The run is recorded in `tests/evaluation/requirement-analysis/` and replayed in CI.
- **Ollama:** its OpenAI-compatible endpoint ignores `num_ctx` and silently truncated the prompt (2,669 of about 4,600 tokens). With the product owner's approval the tag `qwen3:30b-a3b-16k` (`num_ctx 16384`) was created on `ecsserver` (remove with `ollama rm qwen3:30b-a3b-16k`). `.env.example` documents the two new variables.
- Limits: one synthetic case only; text-layer PDFs only (no OCR, no table structure); the value check cannot tell a genuine number from the wrong sentence (the evaluation catches it).

### TSD importer and ESP-code parser (done 23 Nov)

- `domains/esp/src/iaiep_esp/tsd/`: `esp_code.py` (parser), `importer.py` (`read_tsd` → `TsdDesignBasis`), `cli.py` (`uv run iaiep-tsd TSD.xlsx --out basis.json`; exit 0 no errors, 1 errors, 2 unreadable or unsupported template). New dependency `openpyxl` (and `types-openpyxl` for mypy).
- Every value is a `Sourced` value with its cell reference and raw cell content; free text where a number is expected stays raw, is not interpreted and gives a warning.
- **Finding:** even within template v2.0, project managers insert and delete rows and columns (PDD differs between the two TSDs: shifted rows, loads in another column, project-specific case names, pressure in different units). The importer therefore locates every value by its row label (must occur exactly once) and checks column headings and unit cells; only the formula-driven sheet 'ESP Code' is read by fixed cell. Mismatches are error findings and the value is not read.
- Checks: ESP code against the fields the template expanded on sheet 'ESP Code', chambers against 'No. of Chambers', hopper type against the MD1 hopper rows (assumed mapping, warning only), code values not in the template tables.
- The template's own decoder has two faults the parser does not copy: duct-spacing letter X is read as a count separator, and the fifth field is shown in dm instead of mm.
- Both sanitized TSDs and both originals read without errors (one warning: a free-text wind load). Tests use a synthetic TSD built in the test (`domains/esp/tests/test_tsd.py`).
- [tsd-hopper-mapping.md](tsd-hopper-mapping.md): every hopper input → TSD / rule / missing, and nine concrete E-02 questions for the engineering owner.

### What was decided on 23 Nov

- **Spec v3.0 adopted** with review edits: skill naming compatible with the public Agent Skills format, deterministic skill selection for controlled work, refusal instead of reduced permissions, canonical package hash and CI immutability check, version rules, solo-approval rule, confidential evaluation cases in `data/evaluation/`, minimal skill registry moved into the Phase 2 walking skeleton, go/no-go ADR as Phase 1 exit, planned skill catalogue (§6.8.8).
- **Skill granularity:** one skill per type of task, at most one design skill per component family, parts are data, never skills. Platform skills live in `skills/<namespace>/<name>/`; coding-assistant skills in `.github/skills/`.
- **ADR-0005 accepted:** the hopper template becomes a plan generator in the ESP domain package; a generic worker executes plans of general weldment operations (`plate`, `profile`, `tube`, `cut`, `group`); the native FCStd file is a regenerated, inspectable output (spec §3.5, §12.1). Scripted FreeCAD features are not used in files given to users.
- **External projects reviewed:** ghbalf/freecad-ai (LGPL; ideas recorded in ADR-0001 notes 13–16, no code copied) and glotoff/freecad-skills (MIT; nothing useful, not adopted).

### TSD analysis (company technical specification document)

The TSD is the company's one-stop input document for a whole ESP, filled in by the project manager from customer documents before design. Two sanitized examples are in `doc/spec/` (git-ignored, internal; the originals are in `data/reference/tsd/`). Do not commit them or copy their values into committed files.

- **Structure:** one Excel template (v2.0) with 20 sheets: Project Data, ESP Code, PDD (process cases, mechanical design data, loads), MD1/MD2 (casing, hopper, inlet/outlet, screens, insulators, profile standard, accessories), DT (dust transport), Support, Surface Treatment, Insulation, ED1–ED4 (electrical), MTS (component breakdown with sub-numbers 2001…2067), S&PD, Rev, ETS, and two hidden sheets with dropdown lists and the formulas that decode the ESP code. About 118 named ranges, but they are dropdown lists, not input cells, and row positions differ between projects (see the importer finding above).
- **ESP code:** encodes the configuration in one string: chambers, ESP type, per field group the number of fields, field length (dm) and duct-spacing letter (H 300, M 400, S 500, X 600 mm), field widths (dm), field height (dm), hopper type (A1 trough, A2 pyramid, A3 chain scraper, A6 transversal trough, A7 transversal chain scraper), U-code (meaning unknown, ask), discharge-system code E<type><levels><drive> and collecting-system code C<drive><plate type><rapping position>.
- **What it gives the hopper:** hopper type, field sizes, plate thickness, profile standard, design pressure and temperature, dust density and collected dust, accessories (inspection door size, level indicators, heating), conveyor type, loads. **What it does not give:** hopper height, tiers, slot width, stiffening, valley angle: company design rules that the engineering owner must provide (E-02).
- **Weaknesses as machine input:** free text in numeric fields, decimal commas, mixed units, project-specific case names, a mix of design and procurement data.
- **Fabric filter:** out of scope (separate project).

### Next step when resuming

1. **First real F-3 case** (as soon as the product owner provides a project's pre-design customer documents together with its TSD, and the model route for confidential data is decided): put the case in `data/evaluation/<case>/case.json` with `classification: confidential`, run `iaiep-tsd-extract ... --tsd TSD.xlsx` with `LLM_ROUTE_CLASSIFICATION=confidential`, and review the `needs_review` fields. Expect PDF tables, scanned pages and multi-case process data to need work in `iaiep.documents`.
2. **More synthetic cases** for the skill (tables with units only in the heading, several process cases, a scanned page, a TSD-like data sheet) to test the runner beyond one case; each live run takes about 15 minutes.
3. **Step 6 accessories** as plan operations, then the conveyor, then the drawing set (see "Gaps against the reference overview drawing" above). ADR-0005 steps 1–3 are done.
4. **TSD follow-ups:** read sheet 'Support' and MD1 'Any special material used'; after the engineering owner's answers in [tsd-hopper-mapping.md](tsd-hopper-mapping.md), a function *design basis → hopper case*.

Later: after the hopper, an ESP envelope (GA) generator from the ESP code as the backbone for all sub-deliveries.

### Earlier hopper plan (still valid, after ADR-0005 migration)

(one commit per step, each checked against the reference delivery and the 12-variant sweep):

1. **Step 6 – accessories:** inspection door openings (bought-in standard door: place it and cut the opening), level indicator studs, protective covers, small corner plates. Reference part drawings in the hopper sub-delivery folder: protective covers, level stud, plates; the GA parts list gives quantities and masses. Read them first (render with pymupdf in `/tmp`, never commit).
2. **Conveyor:** a separate template (reference conveyor drawing in the same folder; wear plates are NM400/Hardox 400).
3. **Drawing set:** closer to the issued set (one drawing per welded panel plus the GA, sections, details, weld symbols) – the largest remaining piece, plan it as its own step.

**How to check a change** (all must pass before committing):

```bash
export UV_LINK_MODE=copy
uv sync --locked && uv run ruff check && uv run ruff format --check && uv run mypy && uv run pytest
docker build --build-arg UID=$(id -u) -t iaiep-freecad-worker:dev workers/freecad   # after any worker change
uv run pytest -m integration
uv run iaiep-build domains/esp/examples/hopper_synthetic.toml --out out/hopper-synthetic
uv run iaiep-build data/reference/esp-project/hopper_record.toml --library data/reference/library \
    --reference data/reference/esp-project/hopper_reference.toml --out out/hopper-reference
```

Both runs currently give **77 checks, 0 failed**. The 12-variant flexibility sweep (shorter, longer, narrower, wider, taller, lower, pyramidal, 2 and 4 tiers, thicker plate, end wall bending inside a tier) was run with a temporary script; recreate it if needed (vary `parameters` of the synthetic case, resolve, calculate, run the worker, evaluate).

**Working rules carried over:**

- Confidential data (D-15): the real case files in `data/reference/` and drawings in `doc/drawings/` are git-ignored. Before every commit, scan the staged diff for customer names, drawing numbers, real dimensions and real profile designations; rule values derived from the delivery stay in the confidential case file.
- Engineering values are inputs with a source; derived rules are marked "not approved" until the engineering owner approves them (E-02).
- The platform calculates every part independently of the CAD worker and checks the model, BOM, DXF and PDF against it.
- FreeCAD quirks are in ADR-0001 (never pump `Gui.updateGui()`; notification area disabled). The dev container uses Docker outside of Docker: pipe files into containers, do not bind-mount.

**Open items waiting for people:**

- Product owner: open both TSDs in `doc/spec/` in Excel once to confirm they are intact after the cleanup, and ask the engineers what the ESP code's U-code means.
- Engineering owner: confirm or change the draft criticality of the 23 extraction fields in `domains/esp/src/iaiep_esp/tsd/target.py` (F-3 needs it).
- Engineering owner: the questions in section 4 (joint allowances, height reference, profile standard, steel density, approval of the derived stiffener rules), and the nine TSD → hopper questions in [tsd-hopper-mapping.md](tsd-hopper-mapping.md).
- Product owner: the reference input documents (customer specification, meeting notes) for the AI extraction test (F-3), **together with the TSD the project manager filled in from them** (the ground truth); then decide whether Ollama runs on the laptop GPU or a secured server (the current server is open on the LAN and holds an unsuitable model). Until then, `LLM_ROUTE_CLASSIFICATION` stays `public` and only synthetic cases run.
- **Decided 2026-11-23:** [ADR-0005](adr/0005-weldment-operations-and-editable-model.md) accepted. The hopper template becomes a plan generator in the ESP domain package, and a generic worker executes plans of general weldment operations (GE-04). The native FCStd file is a regenerated, inspectable output (spec §3.5/§12.1 updated). Step 6 waits for migration steps 1–3, so accessories are not written twice.

---

## 1. Key documents

| Document | Purpose |
|:---|:---|
| [system-overview.md](system-overview.md) | Plain-language overview with Mermaid diagrams, for non-engineers. |
| [IAIEP_System_Description_v4.0.md](IAIEP_System_Description_v4.0.md) | The governing document (v4.0, adopted by ADR-0008), with Appendix B (acceptance criteria) and Appendix C (carried decisions). |
| [adr/0008-adopt-system-description-v4.md](adr/0008-adopt-system-description-v4.md) | Adoption of v4.0: Phase 0 spikes, EKM records, persistent identity, reference designations. |
| [adr/0009-ap242-toolchain.md](adr/0009-ap242-toolchain.md) | Spike P0-3: what the worker writes as AP242, nested structure and identity as user-defined attributes. |
| [adr/0010-sysml-v2-environment.md](adr/0010-sysml-v2-environment.md) | Spike P0-1: SysML v2 generated, validated headless and read back; repository deferred. |
| [adr/0011-standards-register.md](adr/0011-standards-register.md) and [standards-register.md](standards-register.md) | Spike P0-5: editions in use, current editions, access. |
| [adr/0012-ekm-storage.md](adr/0012-ekm-storage.md) | Spike P0-4: EKM in PostgreSQL; findings on provenance and relationships for Phase 2. |
| [adr/0013-designation-policy-concept-prototype.md](adr/0013-designation-policy-concept-prototype.md) | Spike P0-2: IEC 81346 principles internally, KKS as additional scheme; conditions for working without licences. |
| [adr/0014-phase-1-organisational-foundation.md](adr/0014-phase-1-organisational-foundation.md) | Phase 1 design and acceptance criteria A1–A6: organisation as data, durable tasks and events, permissions, the hopper workflow. |
| [adr/0015-fabrication-sub-assemblies.md](adr/0015-fabrication-sub-assemblies.md) | Fabrication sub-assemblies: from the owner's `assembly`, plan schema 4, grouped overview parts list and its checks. |
| [adr/0016-drawing-profile.md](adr/0016-drawing-profile.md) | IAIEP drawing profile: ISO sheet, view, dimension and weld-symbol (ISO 2553) conventions; what the drawing set still needs. |
| [adr/0017-bent-plates-and-hole-patterns.md](adr/0017-bent-plates-and-hole-patterns.md) | Bent plates, holes and slots, repeated elements; the open bend rule (K-factor). |
| [adr/0018-experimental-mcp-server.md](adr/0018-experimental-mcp-server.md) | Experimental read-only MCP server: tools, public data only, conditions for a full server. |
| [adr/0023-nozzles-and-local-frames.md](adr/0023-nozzles-and-local-frames.md) | Inlet and outlet nozzles following the reference, open casing ends, records built in a local frame. |
| [adr/0022-subsystem-placement-and-arrangement.md](adr/0022-subsystem-placement-and-arrangement.md) | Subsystem placement and the system's general arrangement: one model and GA of the ESP. |
| [adr/0021-calculation-services.md](adr/0021-calculation-services.md) | Calculation services and the first structural check: wall stiffeners against the project load. |
| [adr/0020-system-records.md](adr/0020-system-records.md) | System records: an ESP record drives its subsystems and checks their interfaces (G-4). |
| [adr/0019-design-basis.md](adr/0019-design-basis.md) | Design basis: open engineering values (bend rule, later tables, load cases) as layered data that company files replace. |
| [adr/0007-edm-rules-library-generative-hopper.md](adr/0007-edm-rules-library-generative-hopper.md) | Design model (now EKM record), rules as data, component library, general capabilities. |
| [archive/IAIEP_Comprehensive_Specification_v3.0.md](archive/IAIEP_Comprehensive_Specification_v3.0.md) | Superseded spec v3.0 (and the v4.0 source docx), kept for history only. |
| Earlier specification versions | v1.2 is in git history (removed from `doc/` on 2026-11-23); v1.1 is in `archive/`. The history sections of this status file refer to v1.2. |
| [adr/0001-freecad-headless-execution.md](adr/0001-freecad-headless-execution.md) | FreeCAD spike results and decisions. |
| [adr/0002-llm-tool-calling.md](adr/0002-llm-tool-calling.md) | AI tool-calling spike results and decisions. |
| [adr/0003-repository-conventions.md](adr/0003-repository-conventions.md) | Layout, tooling, coding, testing and schema conventions. |
| [adr/0004-hopper-template-wall-panels.md](adr/0004-hopper-template-wall-panels.md) | Hopper template from wall panels; comparison with the reference delivery. |
| [adr/0005-weldment-operations-and-editable-model.md](adr/0005-weldment-operations-and-editable-model.md) | Accepted: template → plan of general weldment operations; regenerated native model. |
| [adr/0006-phase-1-skill-runner.md](adr/0006-phase-1-skill-runner.md) | Phase 1 skill runner: the model reports, deterministic code verifies; evaluation; Ollama context. |
| [tsd-hopper-mapping.md](tsd-hopper-mapping.md) | TSD (template v2.0) → hopper inputs: what the TSD gives, what needs a rule, what is missing; E-02 questions. |
| [../workers/freecad/README.md](../workers/freecad/README.md) | FreeCAD worker: build, run, layout. |
| [../skills/](../skills/) | Draft platform skills: `engineering.requirement-analysis`, `esp.hopper-design` (spec §6.8). |
| [../.github/skills/freecad-worker/SKILL.md](../.github/skills/freecad-worker/SKILL.md) | Coding-assistant skill: FreeCAD worker rules and commands. |
| [../spikes/freecad-varset/README.md](../spikes/freecad-varset/README.md) | Editable-model spike (VarSet and expressions), evidence for ADR-0005. |
| [archive/IAIEP_Comprehensive_Specification_v1.1.md](archive/IAIEP_Comprehensive_Specification_v1.1.md) | Superseded version, kept for history only. |
| [../spikes/freecad-headless/README.md](../spikes/freecad-headless/README.md) | How to rerun the FreeCAD spike. |

## 2. What was done

### Session of 23 Nov 2026

Specification v3.0 reviewed and edited; skill catalogue and two draft skills; TSD importer and ESP-code parser (`iaiep-tsd`) with the TSD → hopper mapping; FreeCAD worker image rebuilt on this host; VarSet spike; ADR-0005 accepted; two external FreeCAD AI projects reviewed; coding-assistant skill; TSD analysed; confidential spreadsheets removed from unpushed history and sanitized TSDs cleaned. Details in "Where we left off".

### Sessions of 18–19 Nov 2026

### Specification review → v1.2

v1.1 was reviewed, and v1.2 written. Main changes (full list in the spec's revision history):

- Converted to GitHub-flavored Markdown (lists and tables were broken in v1.1).
- §1.1 constraints: one developer, internal use, single-tenant, no deadline; the company uses CATIA; cloud AI accepted; internal engineer available.
- §1.2 **prototype objectives F-1 to F-7** with measurable go/no-go criteria (drawing quality, CATIA/process usability, AI extraction accuracy with zero invented values, ≥50 % effort saving, workshop usability, repeatability, cost).
- Phases reordered: Phase 0 foundation → **Phase 1 feasibility prototype (hopper)** → Phase 2 walking skeleton → … → Phase 10 plant engineering.
- New sections: agent execution model (§6.7), template-first CAD (§12.3), CAD tool boundary for CATIA (§12.1), engineering drawings (§12.7), ISO drawing standard profile (§12.8), MVP security profile (§16).
- Rule: AI agent roles are added only when independence, measured improvement or different permissions justify them (§24.2).
- An external review was incorporated (critical vs. non-critical fields for F-3, total effort for F-4, defined repeatability for F-6, PDM, AI vs. human checking, audit tamper protection, GDPR, and more).
- §30 is now a decision register: D-01 to D-25 decided; E-01 to E-05 need the engineering owner or legal advice; X-01 to X-05 are answered by evidence.

### Key decisions (details in spec §30)

- First component: **ESP hopper**, modelled as individual welded plates (ADR-0001).
- CAD: **FreeCAD 1.1.4** (pinned), TechDraw for drawings.
- Formats: **STEP AP242** (3D), **PDF** (issued drawings), **DXF** (geometry, flat patterns). No DWG.
- Drawing standard: **ISO (EN ISO)**, first-angle projection, mm.
- Title block, numbering (`P1234-HOP-0001`: project, unit, sequence; sub-assembly drawings `P1234-HOP-0001-A1`, ADR-0016 D-14; shortened on 30 Nov to fit the title block field) and revision codes (A, B, C before release; 0, 1, 2 after): **interim**, until the company's CATIA standards are checked.
- Architecture: modular monolith (Python 3.12) plus a separate FreeCAD worker (FreeCAD bundles its own Python 3.11).
- Storage: PostgreSQL 17 with pgvector; NATS JetStream; SeaweedFS for objects from Phase 6.
- AI: provider-neutral interface (OpenAI-compatible). Primary: approved EU cloud provider. A **personal Claude key may be used for synthetic data only**.
- Until the release gate is enabled, all outputs are marked "DRAFT – NOT FOR FABRICATION".

### Development environment

- `.devcontainer/` contains Python 3.12 + uv, Node LTS, PostgreSQL 17 (`pgvector/pgvector:pg17`) and NATS with JetStream. It was built and tested, and services connect.
- Connection settings inside the container: `DATABASE_URL=postgresql://iaiep:iaiep@postgres:5432/iaiep`, `NATS_URL=nats://nats:4222` (development credentials only).
- `.gitignore` and `.env.example` were created. `.env` (secrets) is git-ignored.
- Git repository on GitHub: `https://github.com/kaphagel/ai-engineer` (private), branch `main`.
- Dev container: loads `.env` if present, sets `LLM_BASE_URL`/`LLM_MODEL` to the Ollama server, and can start other containers (Docker outside of Docker) for the FreeCAD worker.
- Host: WSL2 with Docker; laptop GPU NVIDIA RTX 3500 Ada (12 GB).

### Phase 0 spike 1: FreeCAD headless — done

See ADR-0001. In short:

- Works headless (`freecadcmd`): parametric model, regeneration, geometry check, TechDraw views and dimensions, FCStd, STEP AP242, DXF.
- PDF/SVG drawing export needs the GUI binary with `QT_QPA_PLATFORM=offscreen` (no Xvfb). It must show the page and **wait for the background view computation**, otherwise it silently produces a wrong PDF while reporting success.
- Findings for Phase 1: model the hopper as individual plates; use `optimalBoundingBox()`; automatic drawing checks are essential (views inside the frame, no placeholder text, title block matches metadata); the container needs a non-root user.
- Repeatability: geometry and DXF identical between runs; STEP identical except the header timestamp.

### Phase 0 spike 2: AI tool calling — done (local model)

See ADR-0002. In short:

- Anthropic key is in `.env` and valid, but the account has **no credit** ("credit balance is too low"). Buy prepaid credit to use it.
- Local model server: Ollama on `ecsserver` (192.168.10.41:11434), opened to the LAN. CPU only (Quadro K6000 GPUs too old).
- Model `qwen3:30b-a3b`: 3/3 runs correct; tool called, schema valid, 6.0 m converted to 6000 mm, missing plate thickness flagged and not invented, source quotes genuine. About 4.5 minutes per call.
- Calls go through the OpenAI-compatible interface (`LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`), so switching to Claude is a configuration change.

### Phase 0: project tooling — done

See ADR-0003. `pyproject.toml` with uv (`uv.lock`), Ruff (lint and format), mypy (strict) and pytest; package `src/iaiep/` with the first module `iaiep.config` (model endpoint settings from environment variables). GitHub Actions CI runs all checks on every push and pull request. The Dev Container runs `uv sync` on creation. Spec §30 stays the decision register (no separate `open-decisions.md`).

### Reference data (received 19 Nov 2026)

Company data is **confidential (D-15)** and lives only in git-ignored folders: `doc/drawings/` (as received) and `data/reference/` (input sets and reference values derived from it). Use it only with local tools and models (Ollama), never with a cloud model.

- **Main reference: a complete issued ESP delivery (2025)** in `doc/drawings/`: all sub-deliveries (casing, hopper, internals, rapping, nozzles, support structure, walkways, penthouse) with delivery lists (PDF/XLSX), CATIA-exported DWG and PDF drawings with text, and 3D exports for some. Not yet received: the folders with customer documents and meeting notes, which are needed for the AI extraction test (F-3).
- Earlier, smaller sets (fabric filter hoppers, an older pyramidal hopper DWG without dimensions) were reviewed and are superseded by the delivery above.

### Phase 1: hopper pipeline and template — steps 1 to 5 done

- **FreeCAD worker** (`workers/freecad/`, ADR-0001 amended): two phases (headless build, then GUI offscreen PDF export). A deadlock of the FreeCAD GUI in offscreen mode was found and fixed (notification area; finding 9), verified with 60 of 60 export runs.
- **Hopper generator `esp.hopper` 0.7.0** (ADR-0004; an operation plan since ADR-0005, executed by the worker template `weldment`; until 27 Nov the worker template `esp.hopper` 0.6.0): trough or pyramidal hopper from flat wall panels in tiers, with panel and top gaps, tier beams and split top beams (channels), vertical stiffeners (angles), support column stubs (H sections) with column and base plates at the support grid, simplified support brackets and the internal bracing (tubes), from a profile catalogue and bracket plate lists in the input set. Outputs: native model, STEP AP242, drawing PDF (sheet and scale chosen automatically, title block, dimensions, parts list, notes, DRAFT marking), one DXF flat pattern per distinct panel, BOM.
- **Platform**: `iaiep.cad.worker` (runs a job in the worker container), `iaiep.checks`, and the ESP domain package `domains/esp` (`iaiep_esp.hopper`: input set with a source per value, independent calculation, checks, reference comparison, command `iaiep-hopper`).
- **Rules with overrides** (ADR-0004): stiffener spacing, support grid, beam extensions and top beam splits follow rules unless given explicitly; unapproved rules are reported as such.
- **Checks** (77 on the reference case, including that no part reaches inside the hopper): worker drawing checks; model against the independent calculation (panel sizes, slopes, valley angle, capacity, interferences, beams, stiffeners, column stubs and support plates); design criterion (reported as unapproved while it is a placeholder); BOM counts and masses of plates, profiles and support plates; each DXF read back; PDF text (status marking, main dimensions); native model opens with all parts visible.
- **Reference result**: generated panel plates match the issued part drawings within 0.3–2.5 mm and their masses within 0.2 %, except the middle-tier end panel (+21.8 mm, joint allowance to be explained by the engineering owner). Beam and stiffener counts match; lengths within 2 mm apart from the same plate differences; welded wall panel net masses within −0.9 % to +0.7 %. Top panels: plates within 2 mm; beams, stubs and support plates match; with the simplified brackets the welded top panels are −1.7 % (side) and −13.5 % (end; corner brackets simplified).

Run:

```bash
docker build --build-arg UID=$(id -u) -t iaiep-freecad-worker:dev workers/freecad
uv run iaiep-build domains/esp/examples/hopper_synthetic.toml --out out/hopper-synthetic
uv run iaiep-build data/reference/esp-project/hopper_record.toml --library data/reference/library \
    --reference data/reference/esp-project/hopper_reference.toml --out out/hopper-reference
```

## 3. Next steps

### Roadmap (v4 §14, ADR-0008)

0. ~~**Phase 0 – Architecture validation**~~ done 29 Nov (ADR-0009 to ADR-0013).
1. **Phase 1 – Organisational foundation** (built, ADR-0014): EOM, departments, agent roles, projects, tasking, permissions and audit; the skill registry and controlled execution (Appendix C.5).
2. **Phase 2 – Engineering information foundation:** UUID registry, EKM store, SysML v2 integration, IEC 81346 structures, revision links.
3. **Phase 3 – ESP engineering pilot:** process basis, calculations, ESP system model, product structures; F-3 on real cases (the requirement-analysis runner and TSD importer are the starting point).
4. **Phase 4 – CAD and simulation:** the hopper pipeline resumes (accessories, conveyor, drawing set; ADR-0007 steps 5–6), AP242 exchange, OpenFOAM; F-1, F-2, F-4 to F-7 and GE-01 to GE-08, then the go/no-go ADR (Appendix B.4). **The drawing set, the missing hopper parts and the next subsystem are brought forward now** (product owner, 29 Nov; plan in "Where we left off").
5. **Phase 5 – Verification and release**; **Phase 6 – Domain expansion.**

Optional, when the Anthropic account has credit: rerun `spikes/llm-tool-calling` against Claude (synthetic data only) and update ADR-0002.

### Product owner actions

| # | Action | Ref (v4) |
|:---|:---|:---|
| 1 | ~~Get a Claude API key~~ Key in `.env` and valid. **Still needed: buy prepaid credit** (Console → Settings → Billing) and set a spend limit | C.2 (D-16) |
| 2 | Formally appoint the internal engineer as engineering owner | C.6, §4.4 |
| 3 | Agree targets F-1 to F-7 with the engineering owner | B.1 |
| 4 | ~~Collect reference hopper cases~~ One complete delivery received. **Still needed:** its pre-design input documents (customer specification, design basis, meeting notes), and if possible 1–2 more cases | B.1 |
| 5 | Record today's manual effort for those cases (before seeing platform results) | B.1, F-4 |
| 6 | Ask the drafting office: existing CATIA drawing template, title block, numbering, revision scheme? | §9.1 (Phase 4) |
| 7 | Ask IT / document control which PDM/PLM system is used with CATIA | §6.3, §16.1 |
| 8 | Get company approval of a cloud AI provider for real (confidential) data | C.2 (D-16) |
| 9 | ~~Designation policy~~ Answered 29 Nov: KKS; no IEC 81346 licence yet (fine for the concept prototype, ADR-0013). **Still needed before production use:** licensed IEC 81346-1/-2 and the VGB KKS guidelines, and the company's KKS guidance for the engineering owner | §6.2, E-06 |
| 11 | Which paid standards does the company hold (IEC 81346-1/-2, ISO 10303-242, EN 1090, EN ISO 3834, EN ISO 5817, …)? Fill in "Company copy" in the standards register | §6.4, ADR-0011 |
| 10 | Which SysML v2 tools may be used (licences, on-premises vs. cloud) | §6.1, P0-1 |

## 4. Open questions and notes

### Known gaps against v4 (reviewed 29 Nov), by phase

Answers to the product owner's questions of 29 Nov: what exists, what is missing, and where it belongs. None blocks Phase 0.

| # | Gap | Today | v4 basis | Phase |
|:---|:---|:---|:---|:---|
| G-1 | **Shared catalogue of rolled sections and materials** | Sections (UPN160, L75x50x6, …) and materials are written into every input set or record again (`[profiles.*]`, `[sections.*]`); since 4 Dec section properties are computed from the section outline (ADR-0021), so no property table is needed | §10.4 (controlled property definitions), AD-10 | 2 (with the EKM store) |
| G-2 | **Platform-wide component library and parametric families** | Library items (doors, level nozzles) are per domain package and of fixed size; a different size is another item | AD-10, §13 (domain packs) | 2 (decide where libraries live, ADR); families in 4 |
| G-3 | **Links to standards clauses and structured provenance** | Rules carry a free-text `source`; materials such as EN 10025 are text, not linked entries; only 1 of 67 hopper parameters links to its requirement in a followable form (ADR-0012) | §5.2, §10.3, §11.3 | 2 (EKM relationships), with the standards register (P0-5) |
| G-4 | **Subsystem interfaces and explicit dependencies** | **Partly closed 4 Dec (ADR-0020):** a system record drives shared sizes into its subsystems and checks their interfaces (`interfaces_with`); first interface hopper to casing. Still open: placement and an ESP GA, repeated subsystems, `constrained_by`/`validated_by`, element-to-element dependencies only by name (ADR-0012) | §5.2, §7.2, SysML v2 interfaces (§6.1) | 2 (EKM, P0-1/P0-4 results); used in 3 |
| G-5 | **Design alternatives** | One candidate per record; no side-by-side comparison | §7.3 | 3 |
| G-6 | **Multi-aspect designations and KKS** | Product aspect only, draft placeholder codes; KKS (company practice) needs a second designation scheme per object (ADR-0013) | §6.2, E-06 | 0 (P0-2 policy), 2 (structures) |
| G-7 | **AI proposes the configuration** | AI reads documents only; configuration and accessory positions come from the input set (ADR-0007 step 5 not built) | §8.3 (agent prepares, service executes) | 3–4 |
| G-8 | **AI assistance for drawings** (for example layout, choice of sections and details) | Not planned; needs a product-owner decision. If wanted, it goes the same route as G-7: a proposal as data, checked and approved, never direct editing | §8.3, §11.3 | decision before 4 |
| G-9 | **CAD independence** | Plan, rules, library and most checks are CAD-neutral; the worker (about 1,400 lines: execution, measurement, BOM, flat patterns, drawing) and two native-model checks are FreeCAD-specific; drawings are the expensive part to port | §9.1; production CAD decision still open | 4 (with F-2) |
| G-10 | **AP242 identity and structure** in the worker (ADR-0009) | Proven in the spike, not implemented | §6.3, §10.1 | 4 |

### Earlier questions and notes

- For the engineering owner: stiffener top extensions, bottom clearances and beam end extensions differ per tier in the reference (template inputs, ADR-0004 step 2). Is there a rule behind them? Also: which profile standard (thicknesses, kg/m table) applies, and the steel density (7850 assumed)? Is the hopper height measured to the underside of the top beams (assumed, with a 5 mm gap to the top plates)? Please review the stiffener spacing rules derived from the reference (max spacing per tier, heavy stiffeners on the column lines) for approval.
- Drawing: a long general-tolerance text overlaps the scale field in the title block (cosmetic, to fix).
- For the engineering owner: the reference shortens the middle-tier end panel by about 20 mm more than the template's joint rule, and the bottom-tier side panel by about 2.5 mm (ADR-0004). Which joint detail causes this?

- Taiga-S1 (Hugging Face CAD command model) was evaluated and **not adopted**: it drives the FreeCAD GUI step by step for simple PartDesign features and does not fit the template-first approach, drawings or document understanding.
- The laptop GPU (RTX 3500 Ada, 12 GB) was not used; the Ollama server on `ecsserver` is used instead.
- `ecsserver` holds an unsuitable model (`jimscard/adult-film-screenwriter-nsfw`); recommend `ollama rm` if the server is used for company work. The platform must only use explicitly approved models.
