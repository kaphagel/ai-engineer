"""Drawing register and delivery list of a build (ADR-0016 D-15, D-16; v4 §7.2).

Generated from the plan and the worker's result, never written by hand. Every drawing lists its scope (the record or
the sub-assemblies it shows) and the UUIDs of the parts on it, so a change to a part identifies the drawings to
reissue. The delivery list holds the general arrangement's items (the pieces delivered: top-level sub-assemblies and
loose parts); nested sub-assemblies are in the sub-drawing list. Document kinds are IAIEP names; their IEC 61355-1
class codes are not assigned yet (the standard is not licensed to the project, ADR-0013; numbering scheme E-05).
"""

from collections.abc import Mapping
from typing import Any

from iaiep.cad.plan import Plan
from iaiep.cad.report import section_text
from iaiep.designation import Aspect
from iaiep.ekm.model import EkmRecord

KINDS = {"general_arrangement": "General arrangement drawing", "assembly": "Assembly drawing"}
CLASS_CODE = "unassigned (IEC 61355-1 class, E-05)"


def drawing_register(
    ekm: EkmRecord, plan: Plan, result: Mapping[str, Any], files_sha256: Mapping[str, str]
) -> dict[str, Any]:
    listed = result["assemblies"]
    bom = {i["mark"]: i for i in result["bom"]}
    parent = {a.id: a.parent for a in plan.assemblies}

    def within(roots: list[str]) -> set[str]:
        found = set(roots)
        while more := {a for a, p in parent.items() if p in found} - found:
            found |= more
        return found

    drawings = []
    for d in result.get("drawings", []):
        if d["scope"] == "record":
            scope = {"kind": "record", "ids": [ekm.id], "uuids": [str(ekm.uuid)]}
            parts = plan.parts
        else:
            uuids = {a.id: str(a.uuid) for a in plan.assemblies}
            scope = {"kind": "sub-assembly", "ids": d["assemblies"], "uuids": [uuids[a] for a in d["assemblies"]]}
            inside = within(d["assemblies"])
            parts = [p for p in plan.parts if p.assembly in inside]
        drawings.append(
            {
                "number": d["number"],
                "revision": d["revision"],
                "kind": KINDS.get(d["kind"], d["kind"]),
                "class_code": CLASS_CODE,
                "title": d["title"],
                "status": plan.drawing.status,
                "sheet": d["sheet"],
                "sheets": len(d.get("sheets", [])) or 1,
                "scale": d["scale"],
                "views": [v for s in d.get("sheets", []) for v in s.get("views", [])],
                "file": d["pdf"],
                "sha256": files_sha256.get(d["pdf"]),
                "scope": scope,
                "part_uuids": [str(p.uuid) for p in parts],
            }
        )

    items = listed["items"]
    deliveries: list[dict[str, Any]] = [
        {
            "quantity": a["top_level_quantity"],
            "reference": a["drawing_number"],
            "description": a["description"],
            "mass_kg": round(a["unit_mass_kg"] * a["top_level_quantity"], 2),
        }
        for a in items
        if a["top_level_quantity"]
    ]
    deliveries += [
        {
            "quantity": x["quantity"],
            "reference": section_text(bom[x["mark"]]),
            "description": bom[x["mark"]]["description"],
            "mass_kg": x["total_mass_kg"],
        }
        for x in listed["loose"]
    ]
    in_parent = {c["mark"]: a["drawing_number"] for a in items for c in a["children"]}
    nested = [
        {
            "number": a["drawing_number"],
            "description": a["description"],
            "quantity": a["quantity"],
            "assembly_of": in_parent[a["mark"]],
        }
        for a in items
        if a["mark"] in in_parent
    ]
    other = [{"file": n, "kind": kind, "sha256": h} for n, h in files_sha256.items() if (kind := _kind(n))]
    return {
        "record": {
            "id": ekm.id,
            "uuid": str(ekm.uuid),
            "designation": ekm.designations.get(Aspect.PRODUCT),
            "classification": ekm.data_classification,
        },
        "generator": plan.generator,
        "drawings": drawings,
        "delivery_list": [{"item": n, **d} for n, d in enumerate(deliveries, start=1)],
        "total_mass_kg": round(sum(d["mass_kg"] for d in deliveries), 1),
        "sub_drawing_list": nested,
        "other_documents": other,
    }


def register_markdown(register: Mapping[str, Any]) -> str:
    record = register["record"]
    lines = [
        f"# Drawing register and delivery list: {record['id']}",
        "",
        "- Status: **DRAFT - NOT FOR FABRICATION**",
        f"- Record {record['uuid']} ({record['designation'] or 'no designation'}), {record['classification']}",
        f"- Generator {register['generator'].get('id')} {register['generator'].get('version')}",
        f"- Document class codes: {CLASS_CODE}",
        "",
        "## Drawings",
        "",
        *(["Not made in this build (iaiep-build --drawings makes them).", ""] if not register["drawings"] else []),
        "| Drawing | Rev | Kind | Title | Scope | Sheet | Sheets | Scale | Sections, details | Parts | File |",
        "|:---|:---|:---|:---|:---|:---|:---|:---|:---|:---|:---|",
        *[
            f"| {d['number']} | {d['revision']} | {d['kind']} | {d['title']} | {', '.join(d['scope']['ids'])} | "
            f"{d['sheet']} | {d['sheets']} | {d['scale']} | {', '.join(d['views']) or '-'} | {len(d['part_uuids'])} | "
            f"`{d['file']}` |"
            for d in register["drawings"]
        ],
        "",
        "## Delivery list",
        "",
        "| Item | Qty | Drawing / reference | Description | Mass kg |",
        "|:---|:---|:---|:---|:---|",
        *[
            f"| {d['item']} | {d['quantity']} | {d['reference']} | {d['description']} | {d['mass_kg']:.1f} |"
            for d in register["delivery_list"]
        ],
        f"| | | | **Total** | **{register['total_mass_kg']:.1f}** |",
        "",
        "## Sub-drawing list (nested sub-assemblies)",
        "",
        "| Drawing | Description | Qty | Assembly of |",
        "|:---|:---|:---|:---|",
        *[
            f"| {n['number']} | {n['description']} | {n['quantity']} | {n['assembly_of']} |"
            for n in register["sub_drawing_list"]
        ],
        "",
        "## Other documents",
        "",
        *[f"- `{o['file']}`: {o['kind']}" for o in register["other_documents"]],
        "",
    ]
    return "\n".join(lines)


def _kind(name: str) -> str | None:
    if name.endswith(".step"):
        return "3D model (STEP AP242)"
    if name.endswith(".FCStd"):
        return "Native 3D model and drawings (FreeCAD)"
    if name.endswith(".dxf"):
        return "Flat pattern (DXF)"
    return None
