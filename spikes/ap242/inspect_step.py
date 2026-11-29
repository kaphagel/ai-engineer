"""Spike P0-3: summary of a STEP Part 21 file, read without Open CASCADE (independent of the writer).

    uv run python spikes/ap242/inspect_step.py FILE.step [--uuids PLAN.json]

Reports the header (schema and application protocol), the product structure (products, assembly occurrences),
which names the products and solids carry, units, presentation (colours, layers), product properties and PMI
entities, and, given the plan, which part names and UUIDs occur in the file. Throw-away code (ADR-0008, P0-3).
"""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

ENTITY = re.compile(r"#(\d+)\s*=\s*([A-Z0-9_]+)\s*\((.*)\)\s*$", re.S)
COMPLEX = re.compile(r"#(\d+)\s*=\s*\((.*)\)\s*$", re.S)
STRING = re.compile(r"'((?:[^']|'')*)'")

PMI = {
    "DIMENSIONAL_SIZE",
    "DIMENSIONAL_LOCATION",
    "GEOMETRIC_TOLERANCE",
    "DATUM",
    "DRAUGHTING_MODEL",
    "TESSELLATED_ANNOTATION_OCCURRENCE",
    "ANNOTATION_CURVE_OCCURRENCE",
    "SEMANTIC_PMI",
}


def records(text: str) -> tuple[str, dict[int, tuple[str, str]]]:
    header, data = text.split("DATA;", 1)
    out: dict[int, tuple[str, str]] = {}
    for stmt in data.split(";\n"):
        stmt = stmt.strip()
        if m := ENTITY.match(stmt):
            out[int(m[1])] = (m[2], m[3])
        elif m := COMPLEX.match(stmt):
            out[int(m[1])] = ("(complex)", m[2])
    return header, out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("step", type=Path)
    ap.add_argument("--plan", type=Path)
    args = ap.parse_args()
    text = args.step.read_text(encoding="utf-8", errors="replace")
    header, ents = records(text)
    types = Counter(t for t, _ in ents.values())
    schema = re.search(r"FILE_SCHEMA\s*\(\(\s*'([^']*)'", header, re.S)
    apd = [a for t, a in ents.values() if t == "APPLICATION_PROTOCOL_DEFINITION"]
    products = [STRING.findall(a)[:2] for t, a in ents.values() if t == "PRODUCT"]
    named_solids = [STRING.findall(a)[0] for t, a in ents.values() if t == "MANIFOLD_SOLID_BREP"]
    complex_units = [a for t, a in ents.values() if t == "(complex)" and "UNIT" in a]
    summary = {
        "file": str(args.step),
        "size_bytes": args.step.stat().st_size,
        "schema": " ".join(schema[1].split()) if schema else None,
        "application_protocol": apd,
        "entities": len(ents),
        "products": len(products),
        "product_names_sample": products[:5],
        "assembly_occurrences": types["NEXT_ASSEMBLY_USAGE_OCCURRENCE"],
        "solids": types["MANIFOLD_SOLID_BREP"],
        "named_solids": sum(1 for n in named_solids if n),
        "solid_names_sample": [n for n in named_solids if n][:5],
        "units": sorted({" ".join(u.split())[:160] for u in complex_units}),
        "colours": types["COLOUR_RGB"] + types["DRAUGHTING_PRE_DEFINED_COLOUR"],
        "layers": types["PRESENTATION_LAYER_ASSIGNMENT"],
        "property_definitions": types["PROPERTY_DEFINITION"],
        "descriptive_items": types["DESCRIPTIVE_REPRESENTATION_ITEM"],
        "id_attributes": types["ID_ATTRIBUTE"],
        "pmi_entities": {t: types[t] for t in PMI if types[t]},
        "top_entity_types": types.most_common(12),
    }
    if args.plan:
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        parts = plan["parts"]
        summary["plan_parts"] = len(parts)
        summary["part_names_found"] = sum(1 for p in parts if f"'{p['name']}'" in text)
        summary["part_uuids_found"] = sum(1 for p in parts if p.get("uuid") and p["uuid"] in text)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
