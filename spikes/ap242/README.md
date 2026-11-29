# Spike P0-3: AP242 toolchain

Throw-away code for v4 Phase 0 (ADR-0008). Results and decisions: [ADR-0009](../../doc/adr/0009-ap242-toolchain.md).

Question: what does the FreeCAD worker write as AP242, what is lost, and can the persistent part UUID and the
reference designation travel with the part?

## Run

Build the worker image first (`docker build --build-arg UID=$(id -u) -t iaiep-freecad-worker:dev workers/freecad`).
All data is synthetic (the hopper example).

```bash
# 1. Worker output and identities of the synthetic hopper
uv run iaiep-hopper domains/esp/examples/hopper_synthetic.toml --out out/p03/hopper
uv run python spikes/ap242/identity_map.py out/p03/identity.json
uv run python -c "from pathlib import Path; from iaiep_esp.hopper.inputs import HopperCase; \
from iaiep_esp.hopper.plan import build_plan; Path('out/p03/plan.json').write_text(build_plan(\
HopperCase.load(Path('domains/esp/examples/hopper_synthetic.toml'))).model_dump_json())"

# 2. What the worker writes today (independent Part 21 parser, no Open CASCADE)
uv run python spikes/ap242/inspect_step.py out/p03/hopper/hopper.step --plan out/p03/plan.json

# 3. Nested product structure record -> owner -> part, exported by FreeCAD (in the worker image)
sh spikes/ap242/run_in_worker.sh structure_freecad.py out/p03/hopper/hopper.step out/p03/identity.json \
    out/p03/structured.step

# 4. Identity as user-defined attributes (pure Python post-processing), then inspect and read back with OCCT
uv run python spikes/ap242/add_attributes.py out/p03/structured.step out/p03/identity.json out/p03/attributed.step
uv run python spikes/ap242/inspect_step.py out/p03/attributed.step --plan out/p03/plan.json
sh spikes/ap242/run_in_worker.sh verify_freecad.py out/p03/hopper/hopper.step out/p03/identity.json - \
    out/p03/attributed.step
```

`run_in_worker.sh` copies files into a container instead of mounting them (Docker-outside-of-Docker).
