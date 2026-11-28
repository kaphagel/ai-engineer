"""ESP hopper: input set, EKM record adapter, operation plan, independent key values, checks and reference
comparison (Appendix B; ADR-0007, ADR-0008)."""

# Plan generator (ADR-0005); the plans are executed by the worker's generic template below.
GENERATOR_ID = "esp.hopper"
GENERATOR_VERSION = "0.11.0"
# Must match workers/freecad/iaiep_worker/templates/weldment.py.
WORKER_TEMPLATE_ID = "weldment"
WORKER_TEMPLATE_VERSION = "0.4.0"
