# FreeCAD CAD worker

Runs one CAD job inside FreeCAD 1.1.4 (v4 §9.1, ADR-0001). The platform talks to it only through files: `/job/job.json` in, `/job/out/` out (including `result.json`). It never imports platform code; it runs on FreeCAD's own Python 3.11.

## Build

```bash
docker build --build-arg UID=$(id -u) -t iaiep-freecad-worker:dev workers/freecad
```

The build writes FreeCAD's user preferences (`configure_freecad.py`) and fails if they are missing; without them the GUI phase can deadlock (ADR-0001, finding 9).

## Run

Normally through the platform (`uv run iaiep-build ...`, see `iaiep.cad.worker`). A job runs in two phases (`run_job.sh`):

1. `freecadcmd main.py`: model, measurements, BOM, flat-pattern DXF, one drawing page per scope (general arrangement and every sub-assembly item, ADR-0016 D-15) with drawing checks, STEP AP242, FCStd.
2. `freecad export_pdf.py` (Qt offscreen): opens the saved model and exports every drawing page as its own PDF; then (and in a job without drawings, only) saves the model again with the solids shown and a fitted camera.

## Layout

| Path | Content |
|:---|:---|
| `iaiep_worker/templates/` | Templates, one module each, with `TEMPLATE_ID`, `VERSION` and `run(job, out_dir)`. `weldment` executes an operation plan (ADR-0005) |
| `iaiep_worker/operations.py` | Executor of operation plans: plates, profiles, tubes, cuts, keep-out regions (needs FreeCAD) |
| `iaiep_worker/flat.py` | Flat patterns of planar plates (pure Python) |
| `iaiep_worker/layout.py`, `panel.py`, `dxf.py` | Sheet and scale choice, parts list and notes, DXF writer (pure Python) |
| `iaiep_worker/drawing.py` | TechDraw helpers and drawing checks (needs FreeCAD) |
| `tests/` | Unit tests of the pure-Python modules, run by the platform's pytest |

Modules that need FreeCAD are covered by the integration test (`uv run pytest -m integration`).

## Limits

`run_job.sh` stops a hung FreeCAD: the model phase after `IAIEP_BUILD_TIMEOUT_S` (default 600 s), the drawing export
phase after `IAIEP_EXPORT_TIMEOUT_S` (default 1080 s), and each view in the export after `IAIEP_VIEW_TIMEOUT_S`
(default 300 s). The platform passes them from `IAIEP_FREECAD_BUILD_TIMEOUT_S`, `IAIEP_FREECAD_EXPORT_TIMEOUT_S`
and `IAIEP_FREECAD_VIEW_TIMEOUT_S`, and stops the whole container run after `IAIEP_FREECAD_TIMEOUT_S` (default
1800 s). The export first waits up to the view limit for the views FreeCAD computes when it opens the model, then
recomputes one at a time only the views whose geometry differs from the headless phase's; raise the limits for large
perforated assemblies (ADR-0001, findings 20–21). A drawing that runs out of time is missing, and the checks report it.

