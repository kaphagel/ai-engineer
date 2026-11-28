"""Engineering Design Model, Phase 1 form (ADR-0007; spec §10.7).

The EDM holds the design as data: parameters with status and provenance, the elements of the design (each
built by a general geometric capability from its arguments), placed library components, and relationships.
It contains no geometry code. In Phase 1 it is a JSON or TOML document; storage in PostgreSQL follows later.

Element and placement arguments are literal values, or expressions on the parameters when written as a
string starting with ``=`` (for example ``"=plate_thickness_mm"``), as in a spreadsheet.
"""

import json
import re
import tomllib
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from iaiep.rules.engine import Evaluation, evaluate_rules
from iaiep.rules.expressions import Value, evaluate, parse
from iaiep.rules.model import NAME, RulePackage

EDM_SCHEMA_VERSION = 1
EXPRESSION_PREFIX = "="


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Status(StrEnum):
    SPECIFIED = "specified"  # from an authoritative source or approved requirement
    DERIVED = "derived"  # calculated by an identified rule
    SELECTED = "selected"  # chosen by an agent or engineer, with a rationale
    ASSUMED = "assumed"  # provisional; never silently promoted to a fact
    UNKNOWN = "unknown"
    NOT_APPLICABLE = "not_applicable"


class Parameter(_Model):
    value: float | int | bool | str | list[Any] | None = None
    unit: str = ""
    status: Status
    source: str | None = None
    rule: str | None = None  # id@version of the deriving rule
    package: str | None = None
    inputs: list[str] = []
    rationale: str | None = None

    @model_validator(mode="after")
    def _provenance(self) -> Self:
        s = self.status
        if s in (Status.SPECIFIED, Status.ASSUMED) and not self.source:
            raise ValueError(f"a {s} parameter needs a source")
        if s is Status.DERIVED and not self.rule:
            raise ValueError("a derived parameter needs the rule that derived it")
        if s is Status.SELECTED and not self.rationale:
            raise ValueError("a selected parameter needs a rationale")
        if s in (Status.UNKNOWN, Status.NOT_APPLICABLE) and self.value is not None:
            raise ValueError(f"an {s} parameter has no value")
        if s not in (Status.UNKNOWN, Status.NOT_APPLICABLE) and self.value is None:
            raise ValueError(f"a {s} parameter needs a value")
        return self


class Section(_Model):
    """A rolled section from a catalogue. The mass per metre is used for the BOM; the dimensions only shape the
    3D model (nominal, no root radii)."""

    kind: Literal["channel", "angle", "h_section", "tube"]
    designation: str = Field(min_length=1)
    standard: str = Field(min_length=1)
    material: str = Field(min_length=1)
    depth_mm: float = Field(gt=0)  # channel, H: web depth; angle: outstanding leg; tube: outside diameter
    width_mm: float = Field(gt=0)  # channel, H: flange width; angle: leg on the plate; tube: outside diameter
    web_thickness_mm: float = Field(gt=0)
    flange_thickness_mm: float = Field(gt=0)
    mass_per_m_kg: float = Field(gt=0)
    source: str = Field(min_length=1)


class Element(_Model):
    """One part of the design built by a general capability (for example ``shell_from_sections``)."""

    id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    capability: str = Field(min_length=1)
    assembly: str = Field(min_length=1)  # sub-assembly, for the BOM and the drawing set
    args: dict[str, Any]
    sequence: int | None = None  # position of its parts in the parts list (default: element order)
    when: str | None = None  # expression: the element is built only when it is true


class Placement(_Model):
    """Position of a component on a face of a part built by an element: (u, v) in the face's own coordinates
    (u horizontal, v up the face, origin at the lower-left corner of the plate outline, as in the flat
    pattern) of the component's reference point."""

    element: str
    part: str
    face: Literal["outer", "inner"] = "outer"
    u_mm: float | str
    v_mm: float | str
    axis_tilt_deg: float | str | None = None  # nozzles: axis angle below the horizontal, pointing inwards


class Component(_Model):
    """A library item placed in the design (spec §12.4)."""

    id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    item: str  # library item ID
    revision: str
    assembly: str = Field(min_length=1)
    placement: Placement
    status: Literal["selected", "specified"]
    rationale: str = Field(min_length=1)  # why here (spec §10.7: selected values carry their reason)


class Relationship(_Model):
    kind: Literal["derived_from", "constrained_by", "located_relative_to", "interfaces_with", "validated_by"]
    source: str
    target: str
    detail: str | None = None


class ViewSpec(_Model):
    name: Literal["front", "top", "side", "iso"]
    direction: tuple[float, float, float]
    x_direction: tuple[float, float, float]


DEFAULT_VIEWS = [
    ViewSpec(name="front", direction=(0, -1, 0), x_direction=(1, 0, 0)),
    ViewSpec(name="top", direction=(0, 0, 1), x_direction=(1, 0, 0)),
    ViewSpec(name="side", direction=(-1, 0, 0), x_direction=(0, -1, 0)),
    ViewSpec(name="iso", direction=(1, -1, 1), x_direction=(1, 1, 0)),
]


class DimensionSpec(_Model):
    """A dimension between two model points, written as expressions on the EDM values. With ``each`` (an
    expression giving a list) it is repeated for every item; the variables ``i`` (from 1), ``item`` and
    ``before`` (sum of the items before it) are then available, and ``name`` may contain ``{i}``."""

    name: str = Field(min_length=1)
    kind: Literal["DistanceX", "DistanceY"]
    view: Literal["front", "top", "side"]
    a: str  # expression giving [x, y, z] in mm
    b: str
    expected: str  # expression giving the value in mm
    row: int = Field(ge=0)
    side: Literal[1, -1] = 1
    each: str | None = None
    when: str | None = None


class NoteSpec(_Model):
    """A numbered note. ``text`` is a format string on the EDM values (for example ``{plate_thickness_mm:g}``);
    ``each`` and ``when`` as for dimensions."""

    text: str = Field(min_length=1)
    each: str | None = None
    when: str | None = None


class DrawingLayout(_Model):
    """What the overview drawing shows (spec §12.7): views, critical dimensions and notes, as data."""

    document_type: str = "Weldment drawing"
    views: list[ViewSpec] = DEFAULT_VIEWS
    dimensions: list[DimensionSpec] = []
    notes: list[NoteSpec] = []


class Edm(_Model):
    schema_version: int
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    domain: str
    data_classification: str = Field(pattern="^(public|internal|confidential|restricted)$")
    rule_packages: list[str] = []  # package IDs
    parameters: dict[str, Parameter]
    sections: dict[str, Section] = {}  # catalogue of rolled sections used by the elements
    elements: list[Element] = []
    components: list[Component] = []
    relationships: list[Relationship] = []
    drawing: dict[str, str] = {}  # title block fields
    drawing_layout: DrawingLayout | None = None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        errors = []
        if self.schema_version != EDM_SCHEMA_VERSION:
            errors.append(f"unsupported EDM schema_version {self.schema_version}")
        errors += [f"parameter name {n!r} is not allowed" for n in self.parameters if not re.match(NAME, n)]
        ids = [e.id for e in self.elements] + [c.id for c in self.components]
        if len(ids) != len(set(ids)):
            errors.append("element and component IDs must be unique")
        elements = {e.id for e in self.elements}
        errors += [
            f"component {c.id}: no element {c.placement.element!r}"
            for c in self.components
            if c.placement.element not in elements
        ]
        for e in self.elements:
            _check_args(e.args, errors, f"element {e.id}")
            if e.when is not None:
                _check_args(EXPRESSION_PREFIX + e.when, errors, f"element {e.id}")
        for c in self.components:
            p = c.placement
            _check_args({"u": p.u_mm, "v": p.v_mm, "tilt": p.axis_tilt_deg}, errors, f"component {c.id}")
        if errors:
            raise ValueError("; ".join(errors))
        return self

    def values(self) -> dict[str, Value]:
        return {n: p.value for n, p in self.parameters.items() if p.value is not None}

    def derived_relationships(self) -> list[Relationship]:
        """``derived_from`` edges from the provenance of the derived parameters."""
        return [
            Relationship(kind="derived_from", source=name, target=i, detail=p.rule)
            for name, p in sorted(self.parameters.items())
            for i in p.inputs
        ]

    @classmethod
    def load(cls, path: Path) -> "Edm":
        if path.suffix == ".json":
            return cls.model_validate(json.loads(path.read_text(encoding="utf-8")))
        with path.open("rb") as fh:
            return cls.model_validate(tomllib.load(fh))


class Pattern(_Model):
    """A reusable design pattern (spec §12.3, §12.4): elements and components with the rule packages they
    need, merged into an EDM. An optional starting point; the EDM may also be composed without one."""

    rule_packages: list[str] = []
    elements: list[Element] = []
    components: list[Component] = []
    drawing_layout: DrawingLayout | None = None

    @classmethod
    def load(cls, path: Path) -> "Pattern":
        with path.open("rb") as fh:
            return cls.model_validate(tomllib.load(fh))


def derive(edm: Edm, packages: dict[str, RulePackage]) -> tuple[Edm, Evaluation]:
    """Apply the EDM's rule packages: every value the rules derive is added as a ``derived`` parameter with
    its rule and inputs. Given parameters are never changed."""
    missing = [p for p in edm.rule_packages if p not in packages]
    if missing:
        raise ValueError(f"rule packages not found: {', '.join(missing)}")
    evaluation = evaluate_rules([packages[p] for p in edm.rule_packages], edm.values())
    params = dict(edm.parameters)
    for name, d in evaluation.derived.items():
        params[name] = Parameter(
            value=d.value, unit=d.unit, status=Status.DERIVED, rule=d.rule, package=d.package, inputs=list(d.inputs)
        )
    return edm.model_copy(update={"parameters": params}), evaluation


def resolve_args(args: Any, values: dict[str, Value]) -> Any:
    """Arguments with every ``=expression`` string replaced by its value."""
    if isinstance(args, str) and args.startswith(EXPRESSION_PREFIX):
        # A parameter value may itself contain expressions (for example a layout referring to derived lines).
        return resolve_args(evaluate(args[len(EXPRESSION_PREFIX) :], values), values)
    if isinstance(args, dict):
        return {k: resolve_args(v, values) for k, v in args.items()}
    if isinstance(args, list):
        return [resolve_args(v, values) for v in args]
    return args


def _check_args(args: Any, errors: list[str], where: str) -> None:
    if isinstance(args, str) and args.startswith(EXPRESSION_PREFIX):
        try:
            parse(args[len(EXPRESSION_PREFIX) :])
        except ValueError as exc:
            errors.append(f"{where}: {exc}")
    elif isinstance(args, dict):
        for v in args.values():
            _check_args(v, errors, where)
    elif isinstance(args, list):
        for v in args:
            _check_args(v, errors, where)
