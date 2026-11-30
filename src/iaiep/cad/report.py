"""Report sections shared by the CAD pipelines (``iaiep-build``, domain pipelines such as the hopper)."""

from typing import Any


def section_text(item: dict[str, Any]) -> str:
    if item["kind"] == "plate":
        return f"PL {item['thickness_mm']:g}"
    if item["kind"] in ("fitting", "bought_in"):
        return str(item["section"])
    return f"{item['section']} L={item['length_mm']:.0f}"


def assembly_markdown(result: dict[str, Any]) -> list[str]:
    """The general arrangement's parts list and each sub-assembly drawing's parts list: its direct children, nested
    sub-assemblies first (ADR-0015, ADR-0016 D-15)."""
    bom = {i["mark"]: i for i in result.get("bom", [])}
    listed = result.get("assemblies") or {"items": [], "loose": []}
    items = {a["mark"]: a for a in listed["items"]}
    top = [a for a in listed["items"] if a.get("top_level_quantity", a["quantity"])]
    lines = [
        "## Parts list of the general arrangement",
        "",
        "| Item | Mark | Qty | Description | Drawing / section | Mass kg |",
        "|:---|:---|:---|:---|:---|:---|",
        *[
            f"| {n} | {a['mark']} | {a.get('top_level_quantity', a['quantity'])} | {a['description']} | "
            f"{a['drawing_number']} | {a['unit_mass_kg'] * a.get('top_level_quantity', a['quantity']):.1f} |"
            for n, a in enumerate(top, start=1)
        ],
    ]
    for n, loose in enumerate(listed["loose"], start=len(top) + 1):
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
            "| Mark | Qty per sub-assembly | Description | Drawing / section | Unit mass kg |",
            "|:---|:---|:---|:---|:---|",
            *[
                f"| {c['mark']} | {c['quantity']} | {items[c['mark']]['description']} | "
                f"{items[c['mark']]['drawing_number']} | {items[c['mark']]['unit_mass_kg']:.1f} |"
                for c in a.get("children", [])
            ],
            *[
                f"| {p['mark']} | {p['quantity']} | {bom[p['mark']]['description']} | {section_text(bom[p['mark']])} | "
                f"{bom[p['mark']]['unit_mass_kg']:.1f} |"
                for p in a["parts"]
            ],
        ]
    return [*lines, ""]
