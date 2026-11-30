# Spike: sections, details and several sheets (plan step 2.1)

Throw-away code for plan step 2.1 (ADR-0016 D-1, D-4, D-5). Findings: [ADR-0001](../../doc/adr/0001-freecad-headless-execution.md), finding 19.

Questions: do section and detail views compute headless, with their labels and own scales; can a section's base view
be on another page; is there a multi-page PDF export; which text reaches the PDF?

```bash
sh spikes/drawing-set/run.sh out/spike-drawing-set   # needs the worker image iaiep-freecad-worker:dev
```

`views_freecad.py` runs in `freecadcmd` (two A3 pages, a front view, sections A and C, details B and D, the detail D
taken from section A at a model point); `export_freecad.py` exports each page from the GUI binary (offscreen).
