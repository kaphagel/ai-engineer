# IAIEP – Industrial AI Engineering Platform

AI-assisted engineering platform for industrial equipment, starting with electrostatic precipitators (ESP).

- **How it works, in plain language (diagrams):** [doc/system-overview.md](doc/system-overview.md)
- **Current status and next steps:** [doc/PROJECT_STATUS.md](doc/PROJECT_STATUS.md)
- **Governing document:** [doc/IAIEP_System_Description_v4.0.md](doc/IAIEP_System_Description_v4.0.md) (adopted by ADR-0008; spec v3.0 is archived)
- **Architecture decisions:** [doc/adr/](doc/adr/)

Current phase: v4 Phase 0, architecture validation (SysML v2 environment, IEC 81346 designation policy, AP242
toolchain, EKM technology; ADR-0008). The earlier hopper prototype is kept, refactored to the v4 concepts and frozen
until Phases 3–4: the hopper is an EKM record (persistent UUIDs, draft reference designations) whose rules derive the
design; general capabilities turn it into an operation plan that a generic FreeCAD weldment worker executes
(`workers/freecad`, ADR-0005, ADR-0007). AI skills live in `skills/<namespace>/<name>/` (Appendix C.5); the
requirement-analysis skill extracts the hopper inputs from customer documents (ADR-0006).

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

Generic build from an EKM record (ADR-0007, ADR-0008): rule files per sub-assembly in
`domains/esp/src/iaiep_esp/data/rules/`, library items (for example standard doors) in `.../data/library/`, draft
designation policies in `.../data/designation-policies/`.
Synthetic casing walls with row beams, stiffeners and two inspection doors (no casing-specific code):

```bash
uv run iaiep-build domains/esp/examples/casing_wall_synthetic.toml --rules domains/esp/src/iaiep_esp/data/rules \
    --library domains/esp/src/iaiep_esp/data/library \
    --policies domains/esp/src/iaiep_esp/data/designation-policies --out out/casing-synthetic
```

Conventions: [doc/adr/0003-repository-conventions.md](doc/adr/0003-repository-conventions.md). Company reference data is confidential (Appendix C.1) and lives only in the git-ignored `doc/drawings/`, `doc/spec/`,
`data/reference/` and `data/evaluation/` folders.
