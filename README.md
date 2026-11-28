# IAIEP – Industrial AI Engineering Platform

AI-assisted engineering platform for industrial equipment, starting with electrostatic precipitators (ESP).

- **Current status and next steps:** [doc/PROJECT_STATUS.md](doc/PROJECT_STATUS.md)
- **Specification:** [doc/IAIEP_Comprehensive_Specification_v3.0.md](doc/IAIEP_Comprehensive_Specification_v3.0.md)
- **Architecture decisions:** [doc/adr/](doc/adr/)

Current phase: Phase 1 feasibility prototype (spec §25) with an ESP hopper. The hopper is an operation plan built by the
ESP domain package (`domains/esp`) and executed by a generic FreeCAD weldment worker (`workers/freecad`, ADR-0005).
AI skills live in `skills/<namespace>/<name>/` (spec §6.8); the requirement-analysis skill extracts the hopper inputs
from customer documents (ADR-0006).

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

Hopper from customer documents to drawing (synthetic case): requirement-analysis skill → sizing → model, drawing PDF,
STEP, DXF flat patterns, BOM and checks. `--replay` reuses a recorded model run (about 1.5 minutes in total); leave it
out for a live run against the model in `.env` (about 15 minutes, see `.env.example`).

```bash
C=skills/engineering/requirement-analysis/tests/cases/tsd-synthetic-1
uv run iaiep-tsd-extract $C/case.json --out out/demo/extract \
    --replay tests/evaluation/requirement-analysis/tsd-synthetic-1/run-2026-11-23.record.json
uv run iaiep-hopper-size out/demo/extract --sizing domains/esp/examples/hopper_sizing_synthetic.toml --out out/demo/case
uv run iaiep-hopper out/demo/case/case.json --out out/demo/hopper
```

Results: `out/demo/case/sizing.md` (where every input value comes from, open issues) and `out/demo/hopper/report.md`
(checks). Hopper from a hand-written input set only: `uv run iaiep-hopper domains/esp/examples/hopper_synthetic.toml --out out/hopper-synthetic`
(with two inspection doors and two level indicators from the library). Company library items are confidential: add them
with `--library data/reference/library`.

Generic build from an Engineering Design Model (ADR-0007): rule files per sub-assembly in
`domains/esp/src/iaiep_esp/data/rules/`, library items (for example standard doors) in `.../data/library/`.
Synthetic casing walls with row beams, stiffeners and two inspection doors (no casing-specific code):

```bash
uv run iaiep-build domains/esp/examples/casing_wall_synthetic.toml --rules domains/esp/src/iaiep_esp/data/rules \
    --library domains/esp/src/iaiep_esp/data/library --out out/casing-synthetic
```

Conventions: [doc/adr/0003-repository-conventions.md](doc/adr/0003-repository-conventions.md). Company reference data is confidential and lives only in the git-ignored `doc/drawings/` and `data/reference/` folders.
