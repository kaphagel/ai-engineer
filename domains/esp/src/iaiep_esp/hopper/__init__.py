"""ESP hopper: input set, design model adapter, operation plan, independent key values, checks and reference
comparison (spec §24.3, Phase 1; ADR-0007)."""

# Plan generator (ADR-0005); the plans are executed by the worker's generic template below.
GENERATOR_ID = "esp.hopper"
GENERATOR_VERSION = "0.10.0"
# Must match workers/freecad/iaiep_worker/templates/weldment.py.
WORKER_TEMPLATE_ID = "weldment"
WORKER_TEMPLATE_VERSION = "0.3.0"
