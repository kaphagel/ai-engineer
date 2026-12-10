# ADR-0035: Authoring standard: declared capability arguments, JSON Schemas and one guide

- **Status:** Accepted (product owner, 10 Dec 2026: "please do 1-3"); implemented
- **Date:** 2026-12-10
- **Related:** ADR-0003 (D-12: exchanged schemas exported), ADR-0007, ADR-0019, ADR-0028, ADR-0032, ADR-0034
- **Code:** `src/iaiep/cad/arguments.py`, `src/iaiep/schemas.py`, `schemas/*.schema.json`, `.taplo.toml`,
  `.vscode/extensions.json`; guide [authoring-standard.md](../authoring-standard.md); tests
  `tests/unit/test_schemas.py`, `domains/esp/tests/test_esp_system.py` (argument refusal)

## Context

The file formats were enforced by the models and explained across some twenty ADRs; the examples were the de-facto
templates. Element arguments were free tables: a key a capability does not read was ignored without a word. That
hid a real defect on 10 Dec: the pattern flag `joints_complete`, written after the element tables, became an
argument of the last element and had no effect. ADR-0003 (D-12) asked for exported schemas; none existed for these
files.

## Decision

1. **Every capability declares its arguments** (`iaiep.cad.arguments.ARGUMENTS`), including the keys of
   list-of-table arguments where a misspelt engineering value is likely (a hopper's `struts`, `trusses`). The build
   refuses an unknown argument before the capability runs, naming the nearest known one, and a missing one with a
   clear message. The declaration was taken from what the code reads and checked against every committed pattern
   and record (static scan and a build of every example recording each key read): nothing given was unread.
2. **JSON Schemas are generated** from the loading models for the seven file kinds (`uv run python -m
   iaiep.schemas`), element arguments from the declaration. Defaults the loaders add (a rule package's or design
   basis's file-level `source`, `approved`, `status`; a round bar's thicknesses) are expressed exactly (an item may
   omit such a key only when the file gives it). `.taplo.toml` maps them to the files for editors; a test keeps them
   current and validates every committed file. The hopper sizing input is a separate, older format and not covered.
3. **One guide**, [authoring-standard.md](../authoring-standard.md): the files, the rules for all of them, each
   kind's parts, where a value belongs, and for every rule what enforces it (editor, load, build or convention).

## Findings

- All 48 committed authored files are valid; the taplo CLI (the editors' engine) validates them and points at a
  misplaced key's line. A relative `$id` made taplo reject the schemas; they carry none.

## Not yet

- List-of-table arguments other than `struts` and `trusses` (layouts, walls, plates) are not checked key by key.
- Unit suffixes, version bumps and "committed files are synthetic" are conventions, not checks.
- Argument descriptions in the schema (editor hover help) and which arguments are required.
