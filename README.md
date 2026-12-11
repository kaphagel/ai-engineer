# IAIEP – Industrial AI Engineering Platform

AI-assisted engineering platform for industrial equipment, starting with electrostatic precipitators (ESP).

- **How it works, in plain language (diagrams):** [doc/system-overview.md](doc/system-overview.md)
- **Current status and next steps:** [doc/PROJECT_STATUS.md](doc/PROJECT_STATUS.md)
- **Governing document:** [doc/IAIEP_System_Description_v4.0.md](doc/IAIEP_System_Description_v4.0.md) (adopted by ADR-0008; spec v3.0 is archived)
- **Architecture decisions:** [doc/adr/](doc/adr/)

Current phase: v4 Phase 1, the virtual organisation (ADR-0014); Phase 0 is complete (ADR-0009 to ADR-0013). The
organisation (departments, roles, people and AI agents) is data in `config/organisation.toml`; projects follow
workflows in `config/workflows/`, and every task, artifact (with SHA-256) and decision is recorded in PostgreSQL with
an append-only event log. Agents run registered services; the ESP services wrap the hopper pipeline: the
requirement-analysis skill (ADR-0006), sizing, the EKM record and general CAD capabilities executed by a generic
FreeCAD weldment worker (`workers/freecad`, ADR-0005, ADR-0007), and an independent verification. There is no user
interface yet: the commands log what happens.

Development environment: open the folder in VS Code and choose **Dev Containers: Reopen in Container**. Then:

```bash
uv sync                  # install dependencies (done automatically on container creation)
uv run ruff check        # lint
uv run ruff format       # format
uv run mypy              # type check
uv run pytest            # tests
```

Build the FreeCAD worker image first (again after any change in `workers/freecad`):

```bash
docker build --build-arg UID=$(id -u) -t iaiep-freecad-worker:dev workers/freecad
```

The virtual organisation runs a hopper project end to end (synthetic case). `replay` reuses a recorded model run;
leave it out to have the intake agent call the model in `.env` (about 15 minutes on CPU):

```bash
uv run iaiep-org load                                   # migrate the database, load config/organisation.toml
C=skills/engineering/requirement-analysis/tests/cases/tsd-synthetic-1
uv run iaiep-org create --workflow esp-hopper --name demo --as product_owner --classification public \
    --param case=$C/case.json --param sizing=domains/esp/examples/hopper_sizing_synthetic.toml \
    --param replay=tests/evaluation/requirement-analysis/tsd-synthetic-1/run-2026-11-23.record.json
uv run iaiep-org run demo                               # intake -> design -> CAD -> verification, then waits
uv run iaiep-org approve demo approval --as engineering_owner --comment "draft accepted"
uv run iaiep-org status demo                            # also: history, provenance
```

Outputs go to `out/projects/<name>-<id>/<task>/<attempt>/`. An AI agent or a person without the approval right is refused, and
the refusal is logged.

To check what the model was asked and what it answered, open `conversation.md` next to `record.json` (the intake
task's folder, or the `--out` folder of `iaiep-tsd-extract`): the instructions and documents sent, the model's
reasoning (if the provider returns it), its answers and the runner's follow-up, the runner's checks, and per field what
the model claimed against what the runner concluded. Older records: `uv run iaiep-conversation RECORD.json`.

The same pipeline without the organisation, step by step: requirement-analysis skill → sizing → model, drawing PDF,
STEP, DXF flat patterns, BOM and checks. `--replay` reuses a recorded model run (about 1.5 minutes in total); leave it
out for a live run against the model in `.env` (about 15 minutes, see `.env.example`).

```bash
C=skills/engineering/requirement-analysis/tests/cases/tsd-synthetic-1
uv run iaiep-tsd-extract $C/case.json --out out/demo/extract \
    --replay tests/evaluation/requirement-analysis/tsd-synthetic-1/run-2026-11-23.record.json
uv run iaiep-hopper-size out/demo/extract --sizing domains/esp/examples/hopper_sizing_synthetic.toml --out out/demo/case
uv run iaiep-build out/demo/case/ekm_record.json --out out/demo/hopper --drawings
```

Results: `out/demo/case/sizing.md` (where every input value comes from, open issues), `out/demo/hopper/report.md`
(checks) and `out/demo/hopper/register.md` (drawing register and delivery list: the general arrangement and one PDF
per sub-assembly, ADR-0016). The drawing set can use several sheets: sections and details are generated on additional
A4-to-A0 sheets and the platform merges those sheets into one PDF per drawing scope.

**Drawings are off by default** while the 3D model is the focus ([ADR-0001](doc/adr/0001-freecad-headless-execution.md)
finding 22): FreeCAD's GUI, which exports the PDFs, takes minutes for drawings with many repeated parts. Without
`--drawings`, `iaiep-build` and `iaiep-system --build` make the model, STEP, flat patterns, BOM and every model check in
seconds; the drawing, PDF and register checks are reported as `not_run`, never as passed.

Every design is an EKM record built by the generic `iaiep-build` (ADR-0007, ADR-0008); there is no equipment-specific
build code. The record's `domain` selects the content its domain package registered: for ESP, rule files per
sub-assembly in `domains/esp/src/iaiep_esp/data/rules/`, design patterns in `.../data/patterns/`, library items (for
example standard doors) in `.../data/library/` and draft designation policies in `.../data/designation-policies/`.
A record can name a pattern (`pattern = "esp.hopper-trough"`); a domain check registered for that pattern adds its
checks (for the hopper: key values, measured slopes). Company library items are confidential: add them with
`--library data/reference/library`.

```bash
# Hopper (two inspection doors, two level indicators from the library)
uv run iaiep-build domains/esp/examples/hopper_synthetic.toml --out out/hopper-synthetic
# Casing walls with row beams, stiffeners and two inspection doors (no casing-specific code)
uv run iaiep-build domains/esp/examples/casing_wall_synthetic.toml --out out/casing-synthetic
# Screen plate of an inlet screen: a channel bent from thin plate with rows of holes, two hooks (ADR-0017)
uv run iaiep-build domains/esp/examples/screen_plate_synthetic.toml --out out/screen-plate-synthetic
# Outlet nozzle: a truncated pyramid of stiffened panels with a flange frame and hip angles, built along the gas
# flow (ADR-0023)
uv run iaiep-build domains/esp/examples/outlet_nozzle_synthetic.toml --out out/outlet-nozzle-synthetic
# Inlet nozzle: a chamber with a profiled outer wall, flares, roof and box seat, stiffener rings, and a
# round-to-rectangle transition of two developed (folded) plates with a bolted ring flange (ADR-0023)
uv run iaiep-build domains/esp/examples/inlet_nozzle_synthetic.toml --out out/inlet-nozzle-synthetic
# Casing hot roof: stiffened plate panels in strips, welded suspension support frames, roof doors (ADR-0024)
uv run iaiep-build domains/esp/examples/casing_roof_synthetic.toml --out out/casing-roof-synthetic
# Primary structure: braced portals with roof girders inside the casing at the column lines (ADR-0025)
uv run iaiep-build domains/esp/examples/primary_structure_synthetic.toml --out out/primary-structure-synthetic
# Collecting plates: rows of profiled (bent) plates at the duct spacing, field by field (ADR-0026)
uv run iaiep-build domains/esp/examples/collecting_plates_synthetic.toml --out out/collecting-plates-synthetic
# Inlet screen field: screen plates hung by hooks through a slotted suspension plate, with baffles, flaps and a
# notched guide bar (flat plates from an outline, catalogue members with notches)
uv run iaiep-build domains/esp/examples/inlet_screen_synthetic.toml --out out/inlet-screen-synthetic
# Mounting bracket: the first workbench test part, one bent plate checked against FICTIONAL acceptance rule sets on
# its built geometry (ADR-0028); add --acceptance DIR for rule sets kept outside the repository
uv run iaiep-build domains/esp/examples/bracket_synthetic.toml --out out/bracket-synthetic
```

**Acceptance rule sets** ([ADR-0028](doc/adr/0028-workbench-design-and-acceptance.md)): a record can pin versioned
rule sets (`[acceptance]`) and bind each rule input to a geometry fact, a record parameter or a simulation result.
Every check is `pass`, `fail`, `inconclusive`, `not_applicable` or `not_run`, with the approval of its criterion
recorded separately. The repository holds only fictional test rule sets (`src/iaiep/data/acceptance/`).

**Revisions and change requests** ([ADR-0029](doc/adr/0029-revisions-and-change-requests.md)): an approved design is
an immutable revision; a change is a request against the revision it expects, built and checked on a working copy,
then approved by a person with approval rights (`config/organisation.toml`) or rejected:

```bash
uv run iaiep-change baseline domains/esp/examples/bracket_synthetic.toml --store out/revisions --by engineering_owner
uv run iaiep-change propose CHANGE.toml --store out/revisions          # report in the working copy
uv run iaiep-change approve CHANGE_ID --store out/revisions --by engineering_owner
uv run iaiep-change history RECORD_UUID --store out/revisions
```

**Connected changes** ([ADR-0030](doc/adr/0030-connected-changes-and-impact.md)): a system record is revised with its
parts; a change that breaks an interface is refused and the report names the parts that must change, step by step
along the chain. What-if, for the bracket bolted to a plate with screws, nuts and washers:

```bash
uv run iaiep-change impact domains/esp/examples/bracket_assembly_synthetic.toml --set bracket.hole_diameter_mm=13mm
```

**One source of truth** ([ADR-0032](doc/adr/0032-single-source-of-truth.md)): once baselined, the revision store
(`store/`, git-ignored; `IAIEP_STORE`) is the design; repository records are seeds, and the build tools refuse a copy
that differs from it. Every design value is a named parameter (`design.hidden_values`). Agents read one resolved,
read-only model of the whole design and propose changes against its `change_target` names:

```bash
uv run iaiep-change baseline domains/esp/examples/esp_synthetic.toml --by engineering_owner
uv run iaiep-change export 17b4236d-eaea-4904-b789-29081d293308      # store/<uuid>/export/revision-0001.json
uv run iaiep-change checkout 17b4236d-eaea-4904-b789-29081d293308 --out out/esp-checkout
uv run iaiep-system out/esp-checkout/system.json --out out/esp --build
```

**Build the whole ESP** (every modelled subsystem, the general arrangement as one model, all checks):

```bash
scripts/build-esp.sh                 # about 2 min; --drawings for the PDFs, --standalone for the inlet screen and rapping drive
```

Results: `out/esp/system.md` (all checks), `out/esp/arrangement/esp_synthetic.step` (the whole ESP). If the ESP is
baselined in the revision store, the script builds its current revision.

**Writing the files** ([ADR-0035](doc/adr/0035-authoring-standard.md)): records, patterns, rule packages and
the other authored files follow [doc/authoring-standard.md](doc/authoring-standard.md); JSON Schemas in `schemas/`
(editor validation with the *Even Better TOML* extension) and the build refuse arguments a capability does not take.

**One body** ([ADR-0033](doc/adr/0033-connectivity-check.md)): every build checks that its parts are joined
(`model.connected`); the system's arrangement fails a part that touches nothing (`arrangement.model.connected.*`),
certain from the plan's convex hulls, exact from the CAD model. **Declared joints**
([ADR-0034](doc/adr/0034-declared-joints.md)): patterns say which part is welded, bolted or resting on which
(`[[joints]]`); `model.joint.*` and `model.joined` check them (worker template weldment 0.16.0).

A part of a system is changed only through it; a part's own failing rule is traced to the values that could fix it;
with `--suggest` (and in every incomplete proposal, as `suggested-request.toml`) the system suggests the follow-on
changes, for example catalogue rows from a design-basis table ([ADR-0031](doc/adr/0031-robust-connected-changes.md)).

**Design basis** ([ADR-0019](doc/adr/0019-design-basis.md)): engineering values that are not part of one design
(the bend rule, material, tolerances, hopper sizing rules, gaps and extensions, structural selections, stiffener
layouts; later load cases) are layered data files: platform defaults (`src/iaiep/data/design-basis/`), ESP defaults
(`domains/esp/src/iaiep_esp/data/design-basis/`), both assumed, then company and project files. A higher level replaces a lower one,
and a record receives only the values it refers to, with their source. Company standards replace the defaults without
code changes; keep the real company files in a git-ignored folder and add them with `--design-basis DIR`:

```bash
# The screen field with a SYNTHETIC company bend table instead of the platform's assumed K = 0.33
uv run iaiep-build domains/esp/examples/inlet_screen_synthetic.toml \
    --design-basis domains/esp/examples/design-basis --out out/inlet-screen-company
```

**System records** ([ADR-0020](doc/adr/0020-system-records.md)): an ESP-level record holds the sizes its subsystems
share, drives them into the subsystem records and checks the interfaces between them on the subsystems' final values
(first interface: hopper top to casing bottom). `iaiep-system` writes the driven subsystem records and a system
report; `--build` builds every subsystem. With placements (ADR-0022) the subsystems are also merged into one model of
the ESP with its general arrangement drawing, whose parts list refers to the subsystems' own drawings
(`arrangement/`):

```bash
uv run iaiep-system domains/esp/examples/esp_synthetic.toml --out out/esp-synthetic --build [--drawings]
```

**Structural check** ([ADR-0021](doc/adr/0021-calculation-services.md)): every build checks the wall stiffeners on
the built plan with the calculation service `iaiep.stiffener-bending` (versioned, tested, with a stated validity),
against the project load `design_pressure_kpa` / `design_vacuum_kpa` of the record or its system; section properties
come from the stiffener's outline, the method's values from the design basis. A record without a load is reported
NOT CHECKED. The synthetic ESP gives a synthetic 3 kPa.

**Experimental MCP server** ([ADR-0018](doc/adr/0018-experimental-mcp-server.md)): read-only and what-if tools on
the public example records (list content, validate a record, explain a value, plan summary, compare a variant), answered
by the rules and the plan builder without FreeCAD. VS Code starts it from `.vscode/mcp.json`; ask the assistant, for
example, "what changes if the synthetic hopper is 9 m long?". Run it by hand with `uv run iaiep-mcp`. Confidential
records are refused, and nothing is saved.

Conventions: [doc/adr/0003-repository-conventions.md](doc/adr/0003-repository-conventions.md). Company reference data is confidential (Appendix C.1) and lives only in the git-ignored `doc/drawings/`, `doc/spec/`,
`data/reference/` and `data/evaluation/` folders.
