# Authoring standard: records, patterns and the files around them

How the TOML files that describe a design are written. It applies to people and AI agents alike. Every rule names
what enforces it: **editor** (the JSON Schema, while typing), **load** (the tools refuse the file), **build** (a
check in the build report) or **convention** (nothing checks it yet: reviewers do). Decision: ADR-0035.

## 1. The files

| Kind | Where | Schema | Example | Decided in |
|---|---|---|---|---|
| EKM record (part, assembly, system) | `domains/<domain>/examples/` (seeds; the design lives in the revision store, ADR-0032) | `schemas/ekm-record.schema.json` | `hopper_synthetic.toml`, `esp_synthetic.toml` | ADR-0007, 0020, 0032 |
| Design pattern | `domains/<domain>/src/<pkg>/data/patterns/` | `pattern.schema.json` | `hopper-trough.toml` | ADR-0007, 0034 |
| Rule package | `.../data/rules/<package>/rules.toml` | `rule-package.schema.json` | `rules/hopper-shell/rules.toml` | ADR-0007 |
| Design basis | `src/iaiep/data/design-basis/` (platform), `.../data/design-basis/` (domain); company and project files outside the repository | `design-basis.schema.json` | `esp-defaults.toml` | ADR-0019 |
| Library item | `.../data/library/` (synthetic); company items in `data/reference/library/` (local) | `library-item.schema.json` | `level-indicator-nozzle-synthetic.toml` | v4 AD-10 |
| Acceptance rule set | `src/iaiep/data/acceptance/` (fictional); licensed ones outside the workspace | `acceptance-rule-set.schema.json` | `test-geo-2.0.toml` | ADR-0028 |
| Designation policy | `.../data/designation-policies/` | `designation-policy.schema.json` | `esp-draft.toml` | ADR-0008, 0013 |

The schemas are generated from the models the tools load the files with (`uv run python -m iaiep.schemas`) and
mapped to the files in `.taplo.toml`. Install the VS Code extension *Even Better TOML* (recommended by the workspace)
to see errors while typing. A test keeps the schemas current and validates every committed file.

## 2. Rules for every file

1. **Top-level keys come before the first table** (`[parameters]`, `[[elements]]`, …). In TOML a key written after
   a table belongs to that table: a pattern flag written at the end of the file becomes an argument of the last
   element. *Editor, build* (unknown arguments are refused).
2. **Names:** lowercase with underscores (`plate_thickness_mm`); IDs as the schema says. **Units in the name** for
   lengths, angles, pressures and masses (`_mm`, `_deg`, `_kpa`, `_kg`), and the `unit` field set where the format
   has one. *Load* (name pattern); the unit suffix is *convention*.
3. **Every value says where it comes from.** A parameter's `status` is `specified` or `assumed` (needs `source`),
   `selected` (needs `rationale`), `derived` (set by a rule, never written by hand), `unknown` or
   `not_applicable` (no value). A `source` names the document, drawing, standard or "synthetic: …"; an assumption
   says so. *Load*; assumed values are listed by the build (`design.assumed_values`).
4. **No hidden numbers.** A design value is a named parameter, never a number in element arguments, placements or
   expressions. Allowed in arguments: axes and directions, zero offsets; in expressions: 0, 1, 2, 0.5 and list
   indices. *Build* (`design.hidden_values`, an error).
5. **Committed files are synthetic.** Real company values, drawing numbers, masses and dimensions go only in
   git-ignored `data/reference/`; comparisons in committed text are percentages. Licensed standards and the rule
   sets derived from them never enter the repository or the assistant's workspace. *Convention*
   (`.gitignore` covers the folders).
6. **Version what changes output.** A pattern or rule package whose output changes gets a new `version`
   (semantic: a new part or rule is a minor step). *Convention*; the regression tests (golden plans) show unplanned
   changes.

## 3. EKM record

- Required: `schema_version`, `uuid` (never changed; renaming keeps it), `id`, `domain`, `data_classification`,
  `parameters`. A record built on a pattern names it with `pattern = "<id>"`; its parameters override the
  pattern's of the same name. *Load*
- `[sections.<name>]`: the rolled sections its elements use (a round bar may omit its thicknesses). *Load*
- `[[components]]`: library items placed on a plate of an element (`item`, `revision`, `placement`). *Load*
- `[[selections]]`: values taken as one row of a catalogue table (ADR-0031). *Build* (`design.selection.*`)
- `[acceptance]`: the rule sets the design is checked against and the source of each rule input (ADR-0028). *Build*
- `[[joints]]`: a record may add joints to its pattern's or replace one by ID; it cannot drop one (ADR-0034). *Load*
- **System record** (ADR-0020): `[[subsystems]]` (`id`, `record`, `drives`, `placement`) and `[[interfaces]]`
  (`between`, `constraints`, `source`). A value a system drives is changed at the system, not in the part. *Load,
  build* (`interface.*`, `arrangement.*`)

## 4. Design pattern

- `[parameters]`: the pattern's own construction values (allowances, small part sizes), `assumed` with a source
  until the company gives them (ADR-0032). *Load*
- `[[elements]]`: `id`, `capability`, `assembly` (`"{zone}"`: the plate a part stands on), `args`; optional `when`
  (an expression: built only when true), `each` (one instance per list item, `item` in the arguments), `sequence`,
  `designations`. **Only the capability's own arguments**, and in their tables only the declared keys (at any depth):
  the list is in `src/iaiep/cad/arguments.py`, and the schema and the build refuse any other, naming the nearest one. *Editor, build*
- `joints_complete` and `[[joints]]`: which part is welded, bolted or resting on which, each with a `source`; the
  engineering owner approves them (ADR-0034). Joints inside one element are made by its capability. *Load, build*
  (`model.joint.*`, `model.joined`)
- `[drawing_layout]`: dimensions and notes of its drawings as data (ADR-0016). *Build* (drawing checks)

**Where does a value belong?**

| The value is… | Put it in |
|---|---|
| A fact of this design (a size, a material, a load) | the record's `[parameters]` |
| A construction allowance of the pattern, the same for most designs | the pattern's `[parameters]` (`assumed`) |
| A company or project standard (bend rule, tolerances, defaults) | the design basis, at its level (ADR-0019) |
| Calculated from other values | a rule (`derived`), never typed in |
| One row of a catalogue (a screw, a section) | a catalogue table in the design basis and a `[[selections]]` entry |

## 5. Rule package

- `id`, `version`, `rules`; each rule has `id`, `type` (`equation` with `output`, `unit`, `expression`; `solve`
  with `equation` and `bracket`; `constraint` with an `expression`), `description`, `source`, `approved` (the file
  may give `source` and `approved` once for all its rules). *Load*
- An expression is at most 2000 characters and has no local names: split a long one into rules with named
  intermediate outputs. *Load*
- `tests`: given values and the expected result for a rule that computes. *Load, unit tests*
- Draft rules are `approved = false`; they pass as "passed against an unapproved criterion" until approved. *Build*

## 6. Design basis, library items, acceptance rule sets, designation policies

- **Design basis:** `level` (`platform`, `domain`, `company`, `project`), `values` each with `description`, `value`,
  `unit` if any, `status` (`specified` or `assumed`) and `source` (the file may give `status` and `source` once). A
  table has `columns` and rows; a higher level must keep a table's columns and a value's unit. *Load*
- **Library item:** `mounting` (`surface`, `wall_opening`, `nozzle`) decides its fields; `revision` is part of its
  identity. *Load*
- **Acceptance rule set:** every quantity type has a unit and a tolerance; every input has a type and the sources it
  may come from (`from`: geometry, record, simulation); a limit compares an input with a value or a factor of another
  input; licensed sets stay outside the workspace (ADR-0028). *Load*
- **Designation policy:** the codes a designation may use; the ESP draft codes are placeholders (ADR-0013). *Load,
  build* (`design.designations`)

## 7. Before committing a file

```bash
uv run python -m iaiep.schemas --check          # schemas current (after changing a model or arguments.py)
uv run iaiep-build RECORD.toml --out out/x      # 0 failed; read the warnings and inconclusive checks
uv run pytest                                   # includes: every committed file valid against its schema
```

For a pattern or capability change also run `uv run pytest -m integration` and review the golden-plan diff.

## 8. AI agents

Agents follow the same rules and change a stored design only through change requests (`set_parameter`, ADR-0029);
pattern, rule, joint and capability changes are proposals with a source that a person reviews. A value an agent
cannot source is `unknown`, never invented.
