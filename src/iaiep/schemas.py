"""JSON Schemas of the files people and agents write (authoring standard, ADR-0035).

Generated from the same models the tools load the files with, so a schema cannot claim more or less than the tools
accept; element arguments come from the capabilities' declared arguments (``iaiep.cad.arguments``). Editors use them
while typing (``.taplo.toml``); a test keeps the committed schemas equal to the models and validates every committed
file against its schema.

    uv run python -m iaiep.schemas            # write schemas/*.schema.json
    uv run python -m iaiep.schemas --check    # exit 1 if a committed schema is out of date
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter

from iaiep.acceptance import RuleSet
from iaiep.cad.arguments import ARGUMENTS, ListOf, Spec, Table
from iaiep.designation import Policy
from iaiep.ekm.design_basis import DesignBasis
from iaiep.ekm.library import LibraryItem
from iaiep.ekm.model import PATTERN_KEY, EkmRecord, Pattern
from iaiep.rules.model import RulePackage

SCHEMA_DIR = Path(__file__).parents[2] / "schemas"
DIALECT = "https://json-schema.org/draft/2020-12/schema"

# File kind -> (title, model). The globs that use each schema are in .taplo.toml and tests/unit/test_schemas.py.
KINDS: dict[str, tuple[str, Any]] = {
    "ekm-record": ("EKM record (a part, an assembly or a system; may name a pattern)", EkmRecord),
    "pattern": ("Design pattern", Pattern),
    "rule-package": ("Rule package", RulePackage),
    "design-basis": ("Design-basis file", DesignBasis),
    "library-item": ("Component library item", LibraryItem),
    "acceptance-rule-set": ("Acceptance rule set", RuleSet),
    "designation-policy": ("Designation policy", Policy),
}


def schema(kind: str) -> dict[str, Any]:
    title, model = KINDS[kind]
    found: dict[str, Any] = TypeAdapter(model).json_schema(mode="validation")
    found = {"$schema": DIALECT, **found, "title": title}  # no relative $id: editors (taplo) refuse it
    if kind == "ekm-record":
        # A record file may name a pattern (composed by the tools, EkmRecord.compose).
        found["properties"][PATTERN_KEY] = {"type": "string", "description": "pattern ID the record is composed with"}
    defs = found.get("$defs", {})
    if "Element" in defs:
        defs["Element"]["allOf"] = [_capability_arguments(c, args) for c, args in sorted(ARGUMENTS.items())]
    if "Section" in defs:  # a round bar's thicknesses default to its radius (Section._solid_bar)
        section = defs["Section"]
        given = ["web_thickness_mm", "flange_thickness_mm"]
        section["required"] = [r for r in section["required"] if r not in given]
        section["if"] = {"properties": {"kind": {"const": "round_bar"}}, "required": ["kind"]}
        section["else"] = {"required": given}
    if kind == "rule-package":  # RulePackage._defaults
        _file_defaults(found, defs["Rule"], "rules", ["source", "approved"], keyed=False)
    if kind == "design-basis":  # DesignBasis._defaults
        _file_defaults(found, defs["BasisValue"], "values", ["source", "status"], keyed=True)
    return found


def _file_defaults(found: dict[str, Any], item: dict[str, Any], container: str, keys: list[str], keyed: bool) -> None:
    """Keys a file may give once for all its items (the loader copies them in): an item may leave such a key out
    only when the file gives it."""
    for key in keys:
        found["properties"][key] = item["properties"][key]
        item["required"] = [r for r in item["required"] if r != key]
    rules = []
    for key in keys:
        needs = {"required": [key]}
        items = {"additionalProperties": needs} if keyed else {"items": needs}
        rules.append({"if": {"not": {"required": [key]}}, "then": {"properties": {container: items}}})
    found["allOf"] = rules


def _capability_arguments(capability: str, args: dict[str, Spec | None]) -> dict[str, Any]:
    """Element ``args``: only the capability's arguments, their tables only their keys (at any depth). A value of
    another type than declared (an expression string, a number in a positions list) is left to the build."""
    return {
        "if": {"properties": {"capability": {"const": capability}}, "required": ["capability"]},
        "then": {"properties": {"args": _spec(Table(args))}},
    }


def _spec(spec: Spec | None) -> dict[str, Any]:
    if spec is None:
        return {}
    if isinstance(spec, Table):
        then = {"properties": {k: _spec(v) for k, v in sorted(spec.keys.items())}, "additionalProperties": False}
        return {"if": {"type": "object"}, "then": then}
    if isinstance(spec, ListOf):
        return {"if": {"type": "array"}, "then": {"items": _spec(spec.item)}}
    return {"if": {"type": "object"}, "then": {"additionalProperties": _spec(spec.value)}}


def text(kind: str) -> str:
    return json.dumps(schema(kind), indent=2, sort_keys=True) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m iaiep.schemas", description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true", help="only check that the committed schemas are current")
    args = parser.parse_args(argv)
    stale = []
    for kind in KINDS:
        path = SCHEMA_DIR / f"{kind}.schema.json"
        if args.check:
            if not path.is_file() or path.read_text(encoding="utf-8") != text(kind):
                stale.append(path.name)
        else:
            SCHEMA_DIR.mkdir(exist_ok=True)
            path.write_text(text(kind), encoding="utf-8")
    if stale:
        print(f"out of date: {', '.join(stale)} (run: uv run python -m iaiep.schemas)", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
