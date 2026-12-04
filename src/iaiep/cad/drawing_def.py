"""Drawing definition from an EKM's drawing layout (ADR-0007 step 3; v4 §9.1).

Views, dimensions and notes are data in the EKM (or its design pattern); this module evaluates them on the EKM
values and the built parts. It knows no equipment. Every drawing is marked DRAFT - NOT FOR FABRICATION.
"""

import string
from collections.abc import Mapping
from typing import Any

from iaiep.cad.build import Built
from iaiep.cad.plan import DetailView, Dimension, DrawingDefinition, SectionView, View, letters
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
    sections, details = _sections_and_details(layout, values)
    return DrawingDefinition(
        title_block=title_block,
        status=DRAFT_STATUS,
        views=[View(name=v.name, direction=v.direction, x_direction=v.x_direction) for v in layout.views],
        dimensions=dimensions,
        notes=notes,
        document_type=layout.document_type,
        sections=sections,
        details=details,
    )


def _sections_and_details(
    layout: DrawingLayout, values: dict[str, Value]
) -> tuple[list[SectionView], list[DetailView]]:
    """Sections, then details, lettered in that order (ADR-0016 D-5). A detail of a section names the section's ID."""
    found = [s for s in layout.sections if s.when is None or evaluate(s.when, values)]
    detail_envs = [(d, env) for d in layout.details for env in _instances(d.each, d.when, values)]
    names = letters(len(found) + len(detail_envs))
    letter_of = {s.id: names[i] for i, s in enumerate(found)}
    sections = [
        SectionView(
            letter=letter_of[s.id],
            view=s.view,
            point=_point(s.point, values),
            normal=s.normal,
            x_direction=s.x_direction or _right_of(s.normal),
            scale_denominator=s.scale,
        )
        for s in found
    ]
    details = []
    for (d, env), letter in zip(detail_envs, names[len(found) :], strict=True):
        if d.view not in {"front", "top", "side"} and d.view not in letter_of:
            raise ValueError(f"detail on {d.view!r}: no main view or section of that ID (sections left out by 'when'?)")
        details.append(
            DetailView(
                letter=letter,
                view=letter_of.get(d.view, d.view),
                centre=_point(d.centre, env),
                radius_mm=d.radius_mm,
                scale_denominator=d.scale,
            )
        )
    return sections, details


def _right_of(normal: tuple[float, float, float]) -> tuple[float, float, float]:
    """Horizontal x direction of a view looking against ``normal`` (as the main views: up is +z); for a vertical
    normal, +x."""
    x, y, _ = normal
    length = (x * x + y * y) ** 0.5
    if length < 1e-9:
        return 1.0, 0.0, 0.0
    return -y / length + 0.0, x / length + 0.0, 0.0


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
        raise ValueError(f"a drawing point must be [x, y, z]: {expression!r}")
    x, y, z = (float(v) for v in value)
    return x, y, z


def _format(text: str, env: Mapping[str, Any]) -> str:
    """str.format with parameter names only (no attribute or index access); a dotted name such as
    ``hopper.height_mm`` is a parameter name (a subsystem's value, ADR-0022)."""
    names = {}
    for _, field, _, _ in string.Formatter().parse(text):
        if field is None:
            continue
        if not all(part.isidentifier() for part in field.split(".")):
            raise ValueError(f"note {text!r}: only parameter names are allowed in {{}}")
        names[field] = field.replace(".", "__")
    for dotted, plain in names.items():
        text = text.replace("{" + dotted, "{" + plain)
    return text.format_map({names.get(k, k): v for k, v in env.items()} | {p: env[d] for d, p in names.items()})
