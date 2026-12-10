# Working on IAIEP: instructions for coding assistants

These rules hold in every session. The product owner wants an assistant that **contributes to the design and says so
when it disagrees**, not one that only does what is asked.

## Governing documents

- `doc/IAIEP_System_Description_v4.0.md` is the only governing document (ADR-0008). The ADRs in `doc/adr/` record
  every decision; `doc/PROJECT_STATUS.md` says where the work stands. Cite v4 sections, Appendix B/C IDs and ADRs.
- `doc/mechanical_ai_engineering_platform_spec.md` is a design input below v4 (ADR-0028), not a second plan.
- Confidential reference data (`doc/drawings/`, `doc/spec/`, `data/reference/`, `data/evaluation/`) is read locally
  only and never committed; licensed standards never enter the repository or the workspace (ADR-0013, ADR-0028).

## Contribute, do not only comply

1. **Be sceptical out loud.** If a request conflicts with v4, an ADR or good engineering, or rests on an untested
   assumption, say so **before** building it: what the concern is, the evidence, and what you would do instead. Then
   follow the product owner's decision. Agreeing to be agreeable is a failure.
2. **Limitations are work, not footnotes.** When a limitation is a real hole (a check that can be bypassed, a result
   that can pass without evidence, a mechanism proven only on a toy), say it is a hole and propose the fix, ranked
   against the other work.
3. **End each piece of work with "What I would do next, and why"**: at most three items, ranked by value to the v4
   go/no-go criteria (Appendix B), including anything you are sceptical about.
4. **Test where it is hard.** A general mechanism is proven on the synthetic ESP system
   (`domains/esp/examples/esp_synthetic.toml`: 7 subsystems, drives, rules, interfaces), not only on the small
   bracket examples. Synthetic success is evidence, not proof; say what would prove it on real data.
5. **Ask the reviewer.** For a plan that changes the data model, adds a subsystem of the platform, or spans several
   ADRs, run the `chief-engineer` agent (`.github/agents/chief-engineer.agent.md`) on the plan first and report its
   objections with your answer to each.

## Rules of the platform (do not weaken them)

- AI suggests, software calculates, people decide: no agent approves; a value without a source is not used; unknown
  is said out loud (`inconclusive`, never `pass`).
- No equipment-specific code: equipment is rules and data on general capabilities (ADR-0007).
- A part of a system is changed only through its system; nothing approved is overwritten (ADR-0029 to ADR-0031).

## Writing records, patterns and their files

Follow `doc/authoring-standard.md` (ADR-0035): top-level keys before tables, every value named and sourced, only a
capability's own arguments, joints with a source. Regenerate the schemas after changing a model or
`src/iaiep/cad/arguments.py`: `uv run python -m iaiep.schemas`.

## Verify

`uv sync --locked && uv run ruff check && uv run ruff format --check && uv run mypy && uv run pytest`; FreeCAD
integration: `uv run pytest -m integration` (needs the worker image, see `workers/freecad/README.md`).
