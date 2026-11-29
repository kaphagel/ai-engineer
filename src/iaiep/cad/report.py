"""Report sections shared by the CAD pipelines (``iaiep-build``, domain pipelines such as the hopper)."""

from typing import Any


def section_text(item: dict[str, Any]) -> str:
    if item["kind"] == "plate":
        return f"PL {item['thickness_mm']:g}"
    if item["kind"] in ("fitting", "bought_in"):
        return str(item["section"])
    return f"{item['section']} L={item['length_mm']:.0f}"


def assembly_markdown(result: dict[str, Any]) -> list[str]:
    """The overview parts list by fabrication sub-assembly and each sub-assembly's own parts list (ADR-0015), until
    the sub-assemblies have their own drawings."""
    bom = {i["mark"]: i for i in result.get("bom", [])}
    listed = result.get("assemblies") or {"items": [], "loose": []}
    lines = [
        "## Parts list by sub-assembly (overview drawing)",
        "",
        "| Item | Mark | Qty | Description | Drawing / section | Mass kg |",
        "|:---|:---|:---|:---|:---|:---|",
        *[
            f"| {a['item']} | {a['mark']} | {a['quantity']} | {a['description']} | {a['drawing_number']} | "
            f"{a['total_mass_kg']:.1f} |"
            for a in listed["items"]
        ],
    ]
    for n, loose in enumerate(listed["loose"], start=len(listed["items"]) + 1):
        i = bom[loose["mark"]]
        lines.append(
            f"| {n} | {i['mark']} | {loose['quantity']} | {i['description']} | {section_text(i)} | "
            f"{loose['total_mass_kg']:.1f} |"
        )
    for a in listed["items"]:
        lines += [
            "",
            f"### {a['mark']} {a['description']} ({a['drawing_number']}), {a['quantity']} off: "
            + ", ".join(a["assemblies"]),
            "",
            "| Mark | Qty per sub-assembly | Description | Section | Unit mass kg |",
            "|:---|:---|:---|:---|:---|",
            *[
                f"| {p['mark']} | {p['quantity']} | {bom[p['mark']]['description']} | {section_text(bom[p['mark']])} | "
                f"{bom[p['mark']]['unit_mass_kg']:.1f} |"
                for p in a["parts"]
            ],
        ]
    return [*lines, ""]
