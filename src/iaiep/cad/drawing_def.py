"""Drawing definition from an EKM's drawing layout (ADR-0007 step 3; v4 §9.1).

Views, dimensions and notes are data in the EKM (or its design pattern); this module evaluates them on the EKM
values and the built parts. It knows no equipment. Every drawing is marked DRAFT - NOT FOR FABRICATION.
"""

import string
from collections.abc import Mapping
from typing import Any

from iaiep.cad.build import Built
from iaiep.cad.plan import Dimension, DrawingDefinition, View
from iaiep.ekm.model import DrawingLayout, EkmRecord
from iaiep.rules.expressions import Value, evaluate

DRAFT_STATUS = "DRAFT - NOT FOR FABRICATION"
TITLE_BLOCK_FIELDS = [
    "title",
    "supplementary_title_1",
    "supplementary_title_2",
    "drawing_number",
    "revision_index",
    "date_of_issue",
    "document_status",
    "document_type",
    "creator",
    "approval_person",
    "responsible_department",
    "general_tolerances",
    "part_material",
    "language_code",
    "sheet_number",
    "legal_owner_1",
    "legal_owner_2",
    "legal_owner_3",
    "legal_owner_4",
]


def drawing_definition(ekm: EkmRecord, built: Built, generator: Mapping[str, str]) -> DrawingDefinition:
    layout = ekm.drawing_layout or DrawingLayout()
    values: dict[str, Value] = {**ekm.values(), **_part_values(built)}
    title_block = dict.fromkeys(TITLE_BLOCK_FIELDS, "-")
    title_block.update({k: v for k, v in ekm.drawing.items() if k in title_block})
    title_block |= {
        "supplementary_title_2": f"Generator {generator['id']} {generator['version']}",
        "document_status": DRAFT_STATUS,
        "document_type": layout.document_type,
        "language_code": "EN",
        "sheet_number": "1/1",
        "legal_owner_2": "",
        "legal_owner_3": "",
        "legal_owner_4": "",
    }
    dimensions = []
    for spec in layout.dimensions:
        for env in _instances(spec.each, spec.when, values):
            dimensions.append(
                Dimension(
                    name=spec.name.format(i=env.get("i", "")),
                    kind=spec.kind,
                    view=spec.view,
                    a=_point(spec.a, env),
                    b=_point(spec.b, env),
                    expected_mm=float(evaluate(spec.expected, env)),  # type: ignore[arg-type]
                    row=spec.row,
                    side=spec.side,
                )
            )
    notes = ["NOTES"]
    for note in layout.notes:
        for env in _instances(note.each, note.when, values):
            notes.append(f"{len(notes)}. {_format(note.text, env)}")
    return DrawingDefinition(
        title_block=title_block,
        status=DRAFT_STATUS,
        views=[View(name=v.name, direction=v.direction, x_direction=v.x_direction) for v in layout.views],
        dimensions=dimensions,
        notes=notes,
        document_type=layout.document_type,
    )


def _part_values(built: Built) -> dict[str, Value]:
    """Values the layout may use about the parts: the materials of members and other plates (as in the
    parts list, every material besides the flat-pattern plates)."""
    other = sorted({p.section.material for p in built.profiles} | {f.material for f in built.fittings})
    return {
        "other_materials": ", ".join(other),
        "has_other_materials": bool(other),
        "has_bought_in": bool(built.bought_in),
    }


def _instances(each: str | None, when: str | None, values: dict[str, Value]) -> list[dict[str, Value]]:
    if when is not None and not evaluate(when, values):
        return []
    if each is None:
        return [values]
    items = evaluate(each, values)
    if not isinstance(items, list):
        raise ValueError(f"'each' must give a list: {each!r}")
    result, before = [], 0.0
    for i, item in enumerate(items, start=1):
        result.append({**values, "i": i, "item": item, "before": before})
        before += float(item) if isinstance(item, int | float) else 0.0
    return result


def _point(expression: str, env: Mapping[str, Value]) -> tuple[float, float, float]:
    value = evaluate(expression, env)
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError(f"a dimension point must be [x, y, z]: {expression!r}")
    x, y, z = (float(v) for v in value)
    return x, y, z


def _format(text: str, env: Mapping[str, Any]) -> str:
    """str.format with plain names only (no attribute or index access)."""
    for _, field, _, _ in string.Formatter().parse(text):
        if field is not None and not field.isidentifier():
            raise ValueError(f"note {text!r}: only plain names are allowed in {{}}")
    return text.format_map(env)
