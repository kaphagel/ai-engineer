"""Spike P0-3: add IAIEP identity attributes to a STEP Part 21 file (pure Python, no Open CASCADE).

    uv run python spikes/ap242/add_attributes.py IN.step IDENTITY.json OUT.step

For every PRODUCT whose name is the record ID, an owner's product name or a part name of the identity map, the
product definition gets user-defined attributes in the structure of the CAx-IF recommended practice for user
defined attributes (PROPERTY_DEFINITION 'user defined attributes' -> PROPERTY_DEFINITION_REPRESENTATION ->
REPRESENTATION of DESCRIPTIVE_REPRESENTATION_ITEMs): ``iaiep_uuid`` and ``iaiep_reference_designation``. The
geometry is not touched. Throw-away code (ADR-0008, P0-3).
"""

import json
import re
import sys
from pathlib import Path

ENTITY = re.compile(r"#(\d+)\s*=\s*([A-Z0-9_]+)\s*\((.*)\)\s*$", re.S)
REF = re.compile(r"#(\d+)")
STRING = re.compile(r"'((?:[^']|'')*)'")


def owner_name(owner: dict[str, str]) -> str:
    return owner["designation"] or owner["id"]


def attributes(identity: dict) -> dict[str, dict[str, str]]:
    rec = identity["record"]
    out = {rec["id"]: {"iaiep_uuid": rec["uuid"], "iaiep_reference_designation": rec["designation"] or ""}}
    for o in identity["owners"]:
        out[owner_name(o)] = {"iaiep_uuid": o["uuid"], "iaiep_reference_designation": o["designation"] or ""}
        for p in o["parts"]:
            out[p["name"]] = {"iaiep_uuid": p["uuid"], "iaiep_reference_designation": o["designation"] or ""}
    return out


def main() -> None:
    src, identity_path, dst = (Path(a) for a in sys.argv[1:4])
    text = src.read_text(encoding="utf-8")
    head, data = text.split("DATA;", 1)
    body, tail = data.rsplit("ENDSEC;", 1)
    ents: dict[int, tuple[str, str]] = {}
    for stmt in body.split(";\n"):
        if m := ENTITY.match(stmt.strip()):
            ents[int(m[1])] = (m[2], m[3])
    product_by_name = {STRING.findall(a)[1]: n for n, (t, a) in ents.items() if t == "PRODUCT"}
    formation_of = {int(REF.findall(a)[0]): n for n, (t, a) in ents.items() if t == "PRODUCT_DEFINITION_FORMATION"}
    definition_of = {int(REF.findall(a)[0]): n for n, (t, a) in ents.items() if t == "PRODUCT_DEFINITION"}

    wanted = attributes(json.loads(identity_path.read_text(encoding="utf-8")))
    next_id = max(ents) + 1
    added, missing = [], []
    for name, attrs in wanted.items():
        product = product_by_name.get(name)
        definition = definition_of.get(formation_of.get(product, -1), None) if product else None
        if definition is None:
            missing.append(name)
            continue
        pd, pdr, rep, ctx = next_id, next_id + 1, next_id + 2, next_id + 3
        items = list(range(next_id + 4, next_id + 4 + len(attrs)))
        added.append(f"#{pd} = PROPERTY_DEFINITION('user defined attributes','',#{definition});")
        added.append(f"#{pdr} = PROPERTY_DEFINITION_REPRESENTATION(#{pd},#{rep});")
        added.append(f"#{rep} = REPRESENTATION('',({','.join(f'#{i}' for i in items)}),#{ctx});")
        added.append(f"#{ctx} = REPRESENTATION_CONTEXT('','');")
        for i, (key, value) in zip(items, attrs.items(), strict=True):
            added.append(f"#{i} = DESCRIPTIVE_REPRESENTATION_ITEM('{key}','{value}');")
        next_id = items[-1] + 1
    dst.write_text(f"{head}DATA;{body.rstrip()}\n" + "\n".join(added) + f"\nENDSEC;{tail}", encoding="utf-8")
    print(json.dumps({"products_with_attributes": len(wanted) - len(missing), "missing": missing}))


if __name__ == "__main__":
    main()
