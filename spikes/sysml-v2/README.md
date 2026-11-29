# Spike P0-1: SysML v2 environment

Throw-away code for v4 Phase 0 (ADR-0008). Results and decisions: [ADR-0010](../../doc/adr/0010-sysml-v2-environment.md).

Question: can requirements and the system structure be held in SysML v2, written and read from Python and validated
automatically, and which tool can serve as the model repository?

## Run

All data is synthetic (the requirement-analysis case `tsd-synthetic-1` and the synthetic hopper sizing).

```bash
# Image: SysML v2 pilot implementation 0.63.1 (release 2026-09.1) as a Jupyter kernel, OpenJDK 21
docker build -t iaiep-sysml-spike:0.63.1 spikes/sysml-v2

# 1. Generate SysML v2 text from the requirement-analysis result (platform side)
mkdir -p out/p01/cells
uv run python spikes/sysml-v2/generate_sysml.py \
    tests/evaluation/requirement-analysis/tsd-synthetic-1/run-2026-11-23.result.json \
    domains/esp/examples/hopper_sizing_synthetic.toml out/p01/cells/10_model.sysml

# 2. Validate and export through the kernel (cells run in order in one kernel session)
printf '%%export IAIEP_SYN_0001' > out/p01/cells/50_export.sysml
sh spikes/sysml-v2/run.sh out/p01/run out/p01/cells/10_model.sysml out/p01/cells/50_export.sysml
cat out/p01/run/result.json          # per cell: output and errors (line and column)

# 3. Read the exported Systems Modeling API JSON back and compare with the source
uv run python spikes/sysml-v2/read_sysml.py out/p01/run/IAIEP_SYN_0001.json \
    tests/evaluation/requirement-analysis/tsd-synthetic-1/run-2026-11-23.result.json \
    domains/esp/examples/hopper_sizing_synthetic.toml
```

`run.sh` copies files into a container instead of mounting them (Docker-outside-of-Docker); set `NETWORK=<docker
network>` to reach a model repository (the SysON test in ADR-0010 used `eclipsesyson/syson:v2026.11.0` with
`postgres:15` on a private network).
