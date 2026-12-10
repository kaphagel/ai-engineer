"""EKM record of one engineered object (v4 §5.2, §10; ADR-0007, ADR-0008).

A record holds one object (for example a hopper) as data: its persistent UUID and reference designations,
parameters with status and provenance (Appendix C.4), the elements of the design (each built by a general
geometric capability from its arguments), placed library components, and relationships. It contains no geometry
code. Until the EKM technology is chosen (Phase 0, P0-4) a record is a JSON or TOML document.

Element and placement arguments are literal values, or expressions on the parameters when written as a
string starting with ``=`` (for example ``"=plate_thickness_mm"``), as in a spreadsheet.

Identity (ADR-0008): an element or component without its own ``uuid`` gets UUIDv5 of the record UUID and
``element:<id>`` or ``component:<id>``; a generated part gets UUIDv5 of its owner's UUID and ``part:<name>``, where
the name of a component's part is taken without the component ID it starts with.
"""

import json
import re
import tomllib
import uuid
from collections.abc import Callable, Mapping
from datetime import date
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from iaiep.designation import Aspect, Designations, join, syntax_errors
from iaiep.rules.engine import Evaluation, evaluate_rules
from iaiep.rules.expressions import Value, evaluate, parse
from iaiep.rules.model import NAME, VERSION, RulePackage

EKM_SCHEMA_VERSION = 2
EXPRESSION_PREFIX = "="
SECTION_FIELDS = ("depth_mm", "width_mm", "web_thickness_mm", "flange_thickness_mm")


def part_uuid(owner: UUID, part_name: str) -> UUID:
    return uuid.uuid5(owner, f"part:{part_name}")


def assembly_uuid(record: UUID, assembly_id: str) -> UUID:
    return uuid.uuid5(record, f"assembly:{assembly_id}")


# Fabrication sub-assembly of a part (ADR-0015): a name (all the parts of the element or component form, or join, the
# sub-assembly of that name), or "{zone}": each part joins the sub-assembly of the plate it stands on, and a plate
# standing on itself (a shell panel) starts one. Bought-in items are always delivered loose.
ASSEMBLY_HELP = "fabrication sub-assembly: a name, or {zone} for the plate the part stands on"
ASSEMBLY_ID = r"^[A-Za-z0-9][A-Za-z0-9_-]*$"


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
    3D model (nominal, no root radii). A round bar is solid: its thicknesses are its radius, and may be left out. A
    flat bar stands on the plate: depth is its height, width its thickness (ADR-0023)."""

    kind: Literal["channel", "angle", "h_section", "tube", "round_bar", "flat_bar"]
    designation: str = Field(min_length=1)
    standard: str = Field(min_length=1)
    material: str = Field(min_length=1)
    depth_mm: float = Field(gt=0)  # channel, H: web depth; angle: outstanding leg; tube, bar: outside diameter
    width_mm: float = Field(gt=0)  # channel, H: flange width; angle: leg on the plate; tube, bar: outside diameter
    web_thickness_mm: float = Field(gt=0)
    flange_thickness_mm: float = Field(gt=0)
    mass_per_m_kg: float = Field(gt=0)
    source: str = Field(min_length=1)

    @model_validator(mode="before")
    @classmethod
    def _solid_bar(cls, data: Any) -> Any:
        if isinstance(data, Mapping) and data.get("kind") == "round_bar" and "depth_mm" in data:
            radius = float(data["depth_mm"]) / 2
            return {"web_thickness_mm": radius, "flange_thickness_mm": radius, **data}
        return data

    @model_validator(mode="after")
    def _round(self) -> Self:
        if self.kind in ("tube", "round_bar") and self.depth_mm != self.width_mm:
            raise ValueError(f"{self.designation}: a {self.kind} has one outside diameter (depth_mm = width_mm)")
        if self.kind == "round_bar" and self.web_thickness_mm != self.depth_mm / 2:
            raise ValueError(f"{self.designation}: a round bar is solid (thickness = radius)")
        if self.kind == "flat_bar" and not self.width_mm == self.web_thickness_mm == self.flange_thickness_mm:
            raise ValueError(f"{self.designation}: a flat bar's width is its thickness (width = thicknesses)")
        return self


class Element(_Model):
    """One part of the design built by a general capability (for example ``shell_from_sections``)."""

    id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    uuid: UUID | None = None
    designations: Designations = {}  # relative to the record's designations
    capability: str = Field(min_length=1)
    assembly: str = Field(min_length=1, description=ASSEMBLY_HELP)
    # Description of the sub-assemblies the element starts, when they do not stand on a plate of the same name.
    assembly_description: str | None = None
    args: dict[str, Any]
    sequence: int | None = None  # position of its parts in the parts list (default: element order)
    when: str | None = None  # expression: the element is built only when it is true
    # Expression giving a list: the element is built once per item, with ``item`` and ``i`` (from 1) in its
    # arguments' expressions; "{i}" in its string arguments and its assembly becomes the number, and the last level of
    # its designations counts on from their number (-SP1, -SP2, …).
    each: str | None = None


class Placement(_Model):
    """Position of a component on a face of a part built by an element: (u, v) in the face's own coordinates
    (u horizontal, v up the face, origin at the lower-left corner of the plate outline, as in the flat
    pattern) of the component's reference point. Expressions may use the plate's size, ``host.width_mm`` and
    ``host.height_mm``, so that a position relative to the plate follows it when it is resized."""

    element: str
    part: str
    face: Literal["outer", "inner"] = "outer"
    u_mm: float | str
    v_mm: float | str
    axis_tilt_deg: float | str | None = None  # nozzles: axis angle below the horizontal, pointing inwards


class Component(_Model):
    """A library item placed in the design (v4 AD-10)."""

    id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    uuid: UUID | None = None
    designations: Designations = {}  # relative to the record's designations
    item: str  # library item ID
    revision: str
    assembly: str = Field(min_length=1, description=ASSEMBLY_HELP)
    placement: Placement
    status: Literal["selected", "specified"]
    rationale: str = Field(min_length=1)  # why here (Appendix C.4: selected values carry their reason)
    when: str | None = None  # expression: the component is placed only when it is true


class AssemblySpec(_Model):
    """A sub-assembly made of other sub-assemblies (nesting, ADR-0015 amendment; ADR-0016 D-15). ``contains`` lists
    patterns (``*`` and ``?``, as for file names) matched against the IDs of the other sub-assemblies, including those
    declared before it; each match becomes its child. Elements may also name it in ``assembly`` to add parts of
    their own (for example connecting plates)."""

    id: str = Field(pattern=ASSEMBLY_ID)
    description: str = Field(min_length=1)
    contains: list[str] = Field(min_length=1)


class Relationship(_Model):
    kind: Literal["derived_from", "constrained_by", "located_relative_to", "interfaces_with", "validated_by"]
    source: str
    target: str
    detail: str | None = None


class SubsystemPlacement(_Model):
    """Where a subsystem's own frame lies in the system's frame (ADR-0022): its origin, and a rotation about the
    vertical axis. Values or ``=expressions`` on the system's values and the subsystems' final values
    (``hopper.height_mm``)."""

    origin_mm: Any = [0, 0, 0]
    rotation_deg: Any = 0


class Subsystem(_Model):
    """A subsystem of a system record (ADR-0020): another EKM record, named by its file relative to the system
    record. ``drives`` gives the values the system sets in it (a value, or ``=expression`` on the system's values);
    they replace the subsystem record's own values of the same name. ``placement`` puts it into the system's frame
    for the system's general arrangement (ADR-0022)."""

    id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    record: str = Field(min_length=1)
    drives: dict[str, Any] = {}
    placement: SubsystemPlacement | None = None


class JointSpec(_Model):
    """A declared joint (ADR-0034): every part of ``between[0]`` (an element or component, only its parts with role
    ``roles[0]`` if given) is joined to a part of ``between[1]`` (role ``roles[1]``); both may name the same element.
    ``host = "zone"``: the partner is the part the first part's zone names (a stiffener's own panel), not any part
    that happens to touch. ``bears_on``: the first part rests on the second by gravity, not a rigid joint;
    ``contact``: a deliberate contact that is not a joint (nothing is required of it). Shop or site welding follows
    from the sub-assemblies. ``source`` says where the joint is shown; the engineering owner approves it."""

    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    between: tuple[str, str]
    roles: tuple[str | None, str | None] = (None, None)
    kind: Literal["weld", "bolt", "bears_on", "contact"]
    host: Literal["any", "zone"] = "any"
    # False: where parts of the two sides touch they are joined so, but not every part must touch (stiffeners welded
    # to the beams they run over); their contacts are declared, nothing is required.
    required: bool = True
    source: str = Field(min_length=1)
    approved: bool = False

    @property
    def rigid(self) -> bool:
        return self.kind in ("weld", "bolt")


class Interface(_Model):
    """An interface between subsystems (ADR-0020): constraints on their values, written as expressions with the
    subsystem ID as prefix (``hopper.top_length_outside_mm``) and the system's own values without one."""

    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    between: list[str] = Field(min_length=2)
    description: str = Field(min_length=1)
    constraints: list[str] = Field(min_length=1)
    source: str = Field(min_length=1)
    approved: bool = False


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
    """A dimension between two model points, written as expressions on the EKM values. With ``each`` (an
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
    """A numbered note. ``text`` is a format string on the EKM values (for example ``{plate_thickness_mm:g}``);
    ``each`` and ``when`` as for dimensions."""

    text: str = Field(min_length=1)
    each: str | None = None
    when: str | None = None


class SectionSpec(_Model):
    """A section view (ADR-0016 D-5): the model cut by the plane through ``point`` (expression giving [x, y, z] in mm)
    with the normal ``normal``, seen against the normal (the material on the side the normal points to is removed).
    The cutting line is drawn on the main view ``view``, whose direction must be perpendicular to the normal. Its
    letter is given by the builder; ``scale`` is the ISO 5455 denominator (default: the main scale)."""

    id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    view: Literal["front", "top", "side"]
    point: str
    normal: tuple[float, float, float]
    x_direction: tuple[float, float, float] | None = None  # default: horizontal, to the right of the viewer
    scale: int | None = None
    when: str | None = None


class DetailSpec(_Model):
    """A detail view (ADR-0016 D-5): the circle of ``radius_mm`` around the model point ``centre`` (expression) of the
    main view or section ``view`` (a section's ``id``), enlarged at ``scale`` (ISO 5455 denominator). ``each`` and
    ``when`` as for dimensions."""

    view: str = Field(min_length=1)
    centre: str
    radius_mm: float = Field(gt=0)
    scale: int
    each: str | None = None
    when: str | None = None


class DrawingLayout(_Model):
    """What the general arrangement shows (v4 §9.1): views, critical dimensions, notes, sections and details, as
    data."""

    document_type: str = "Weldment drawing"
    views: list[ViewSpec] = DEFAULT_VIEWS
    dimensions: list[DimensionSpec] = []
    notes: list[NoteSpec] = []
    sections: list[SectionSpec] = []
    details: list[DetailSpec] = []


class BuildFrame(_Model):
    x_axis: tuple[float, float, float]
    y_axis: tuple[float, float, float]
    origin: tuple[float, float, float] = (0.0, 0.0, 0.0)

    @model_validator(mode="after")
    def _perpendicular(self) -> Self:
        if abs(sum(a * b for a, b in zip(self.x_axis, self.y_axis, strict=True))) > 1e-9:
            raise ValueError("build_frame: x_axis and y_axis must be perpendicular")
        if not any(self.x_axis) or not any(self.y_axis):
            raise ValueError("build_frame: an axis must not be zero")
        return self


# Acceptance against versioned rule sets (ADR-0028). The record pins the rule sets and binds every rule input to
# where its value must come from; it never holds a value itself, so a measured input cannot be typed in.
SOURCE_KINDS = ("geometry", "record", "simulation")
type SourceKind = Literal["geometry", "record", "simulation"]


class InputBinding(_Model):
    """Exactly one source: a geometry fact of a built part (``Part.fact``, for example ``Bracket.thickness_mm``), a
    record parameter, or a named simulation result."""

    geometry: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]+\.[a-z0-9_]+$")
    parameter: str | None = None
    simulation: str | None = None

    @model_validator(mode="after")
    def _one(self) -> Self:
        if sum(x is not None for x in (self.geometry, self.parameter, self.simulation)) != 1:
            raise ValueError("an input binding names exactly one of geometry, parameter or simulation")
        return self

    @property
    def kind(self) -> SourceKind:
        if self.geometry is not None:
            return "geometry"
        return "record" if self.parameter is not None else "simulation"


class Waiver(_Model):
    """An approved departure from one rule (v4 §11.2). It is recorded next to the verdict and never changes it."""

    rule: str = Field(pattern=r"^[A-Za-z0-9_.-]+@[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")  # set@version/rule
    design_revision: str = Field(min_length=1)  # until revisions exist: the design fingerprint it was approved for
    approved_by: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    expires: date


class Selection(_Model):
    """The record's values are one row of a catalogue: a design-basis table (ADR-0019, ADR-0031). Each named
    parameter must equal the row's value in its column, so a combination that is not in the catalogue is caught, and
    a change can be suggested as another row."""

    table: str = Field(pattern=NAME)
    columns: dict[str, str] = Field(min_length=1)  # parameter -> column


class AcceptanceSpec(_Model):
    rule_sets: list[str] = Field(min_length=1)  # id@version (pinned) or id (its current version)
    inputs: dict[str, InputBinding] = {}
    waivers: list[Waiver] = []


class EkmRecord(_Model):
    schema_version: int
    uuid: UUID  # persistent identity of the object (v4 §10.1)
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")  # readable name; not an identity
    designations: Designations = {}
    designation_policy: str | None = None  # policy ID the designation codes are checked against
    domain: str
    data_classification: str = Field(pattern="^(public|internal|confidential|restricted)$")
    # The pattern the record was composed from, as id@version (provenance; see ``compose``).
    based_on: str | None = None
    rule_packages: list[str] = []  # package IDs
    project_basis: list[str] = []  # project design-basis files that apply to this record (ADR-0019)
    design_basis: list[str] = []  # design-basis files in effect, as id@version (provenance; ADR-0019)
    parameters: dict[str, Parameter]
    sections: dict[str, Section] = {}  # catalogue of rolled sections used by the elements
    elements: list[Element] = []
    components: list[Component] = []
    assemblies: list[AssemblySpec] = []  # nested sub-assemblies, in nesting order (inner first)
    relationships: list[Relationship] = []
    subsystems: list[Subsystem] = []  # a system record: the records it connects (ADR-0020)
    interfaces: list[Interface] = []
    drawing: dict[str, str] = {}  # title block fields
    drawing_layout: DrawingLayout | None = None
    # The elements are built in a local frame whose x and y axes (and origin) are given in the record's frame; the
    # built parts are turned into the record's frame (ADR-0023). For a shell whose axis is not vertical.
    build_frame: BuildFrame | None = None
    acceptance: AcceptanceSpec | None = None  # rule sets the design is checked against (ADR-0028)
    selections: list[Selection] = []  # catalogue rows the record's values are taken from (ADR-0031)
    joints: list[JointSpec] = []  # declared joints between its elements and components (ADR-0034)
    joints_complete: bool = False  # every joint is declared: only declared joints join parts (model.joined)

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        errors = []
        if self.schema_version != EKM_SCHEMA_VERSION:
            errors.append(f"unsupported EKM schema_version {self.schema_version}")
        errors += [f"parameter name {n!r} is not allowed" for n in self.parameters if not re.match(NAME, n)]
        ids = [e.id for e in self.elements] + [c.id for c in self.components]
        if len(ids) != len(set(ids)):
            errors.append("element and component IDs must be unique")
        declared = [a.id for a in self.assemblies]
        if len(declared) != len(set(declared)):
            errors.append("declared sub-assembly IDs must be unique")
        joint_ids = [j.id for j in self.joints]
        if len(joint_ids) != len(set(joint_ids)):
            errors.append("joint IDs must be unique")
        errors += [
            f"joint {j.id}: no element or component {x!r}" for j in self.joints for x in j.between if x not in ids
        ]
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
            if c.when is not None:
                _check_args(EXPRESSION_PREFIX + c.when, errors, f"component {c.id}")
        errors += syntax_errors(self.designations, f"record {self.id}")
        objects: list[Element | Component] = [*self.elements, *self.components]
        for obj in objects:
            errors += syntax_errors(obj.designations, f"{obj.id}")
        uuids = [self.uuid, *(self.uuid_of(o) for o in objects)]
        if len(uuids) != len(set(uuids)):
            errors.append("UUIDs of the record, its elements and components must be unique")
        subsystems = [s.id for s in self.subsystems]
        if len(subsystems) != len(set(subsystems)):
            errors.append("subsystem IDs must be unique")
        for s in self.subsystems:
            _check_args(s.drives, errors, f"subsystem {s.id}")
            if s.placement is not None:
                _check_args(s.placement.model_dump(), errors, f"subsystem {s.id} placement")
        for i in self.interfaces:
            unknown = [s for s in i.between if s not in subsystems]
            if unknown:
                errors.append(f"interface {i.id}: no subsystem {', '.join(unknown)}")
            _check_args([EXPRESSION_PREFIX + c for c in i.constraints], errors, f"interface {i.id}")
        if errors:
            raise ValueError("; ".join(errors))
        return self

    def values(self) -> dict[str, Value]:
        return {n: p.value for n, p in self.parameters.items() if p.value is not None}

    def functions(self) -> dict[str, Callable[..., Value]]:
        """The host functions (``iaiep.rules.expressions.HOST_FUNCTIONS``) the record gives its rules and element
        arguments: ``section(name, field)``, a dimension of a catalogue section, for example
        ``section(frame_section, "depth_mm")``."""

        def section(name: str, field: str) -> Value:
            if name not in self.sections:
                raise ValueError(f"section({name!r}): not in the record's sections")
            if field not in SECTION_FIELDS:
                raise ValueError(f"section(..., {field!r}): one of {', '.join(SECTION_FIELDS)}")
            return float(getattr(self.sections[name], field))

        return {"section": section}

    def uuid_of(self, obj: "Element | Component") -> UUID:
        kind = "element" if isinstance(obj, Element) else "component"
        return obj.uuid or uuid.uuid5(self.uuid, f"{kind}:{obj.id}")

    def designation_of(self, obj: "Element | Component", aspect: Aspect) -> str | None:
        return join(self.designations.get(aspect), obj.designations.get(aspect))

    def all_designations(self) -> list[tuple[str, Aspect, str]]:
        """Every full designation in the record: (owner, aspect, designation)."""
        out = [(f"record {self.id}", a, d) for a, d in self.designations.items()]
        objects: list[Element | Component] = [*self.elements, *self.components]
        for obj in objects:
            for aspect in obj.designations:
                full = self.designation_of(obj, aspect)
                if full is not None:
                    out.append((obj.id, aspect, full))
        return out

    def derived_relationships(self) -> list[Relationship]:
        """``derived_from`` edges from the provenance of the derived parameters, and ``interfaces_with`` edges
        between the subsystems an interface connects."""
        derived = [
            Relationship(kind="derived_from", source=name, target=i, detail=p.rule)
            for name, p in sorted(self.parameters.items())
            for i in p.inputs
        ]
        interfaces = [
            Relationship(kind="interfaces_with", source=a, target=b, detail=i.id)
            for i in self.interfaces
            for a, b in zip(i.between, i.between[1:], strict=False)
        ]
        return derived + interfaces

    @classmethod
    def load(cls, path: Path, patterns: Mapping[str, "Pattern"] | None = None) -> "EkmRecord":
        """A record from TOML or JSON. A record that names a ``pattern`` is composed with it (``compose``)."""
        try:
            return cls.compose(read_record(path), patterns)
        except ValueError as exc:
            raise ValueError(f"{path}: {exc}") from exc

    @classmethod
    def compose(cls, data: Mapping[str, Any], patterns: Mapping[str, "Pattern"] | None = None) -> "EkmRecord":
        """The record of ``data``. If it names a pattern, the pattern's elements, components, sub-assembly
        declarations and rule packages come before the record's own, its drawing layout applies unless the record has
        one, its parameters are the defaults of the record's (a record value of the same name wins), its joints come
        with the record's (one of the same ID replaces it), and ``based_on``
        records the pattern and its version. The composed record no longer names the pattern, so it reloads without
        it."""
        if PATTERN_KEY not in data:
            return cls.model_validate(data)
        name = data[PATTERN_KEY]
        if patterns is None:
            raise ValueError(f"the record uses pattern {name!r}: give the pattern directory")
        if name not in patterns:
            raise ValueError(f"pattern {name!r} not found")
        p = patterns[name]
        merged = {k: v for k, v in data.items() if k != PATTERN_KEY}
        merged["elements"] = [*p.elements, *data.get("elements", [])]
        merged["components"] = [*p.components, *data.get("components", [])]
        merged["assemblies"] = [*p.assemblies, *data.get("assemblies", [])]
        # A record adds joints or replaces one of the pattern's by its ID; it cannot drop one silently (ADR-0034).
        own = {str(j["id"]) if isinstance(j, Mapping) else j.id: j for j in data.get("joints", [])}
        merged["joints"] = [own.pop(j.id, j) for j in p.joints] + list(own.values())
        merged["joints_complete"] = data.get("joints_complete", p.joints_complete)
        merged["rule_packages"] = list(dict.fromkeys([*p.rule_packages, *data.get("rule_packages", [])]))
        defaults = {
            n: v.model_copy(update={"source": f"pattern {p.ref}: {v.source}"}) if v.source else v
            for n, v in p.parameters.items()
        }
        merged["parameters"] = {**defaults, **data.get("parameters", {})}
        if merged.get("drawing_layout") is None:
            merged["drawing_layout"] = p.drawing_layout
        merged["based_on"] = p.ref
        return cls.model_validate(merged)


PATTERN_KEY = "pattern"


def read_record(path: Path) -> dict[str, Any]:
    """The raw data of a record file (TOML or JSON), before it is composed or validated."""
    if path.suffix == ".json":
        data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        return data
    with path.open("rb") as fh:
        return tomllib.load(fh)


class Pattern(_Model):
    """A reusable design pattern (v4 AD-10): elements and components with the rule packages they need and a
    drawing layout. A record names it with ``pattern = "<id>"`` (``EkmRecord.compose``); a record may also be
    composed without one."""

    id: str = Field(pattern=r"^[a-z0-9-]+\.[a-z0-9-]+$")
    version: str = Field(pattern=VERSION)
    description: str = Field(min_length=1)
    rule_packages: list[str] = []
    # Values of the pattern's own design (part geometry, construction allowances), named so that nothing is hidden in
    # element arguments; a record that uses the pattern may give its own value of the same name (ADR-0032).
    parameters: dict[str, Parameter] = {}
    elements: list[Element] = []
    components: list[Component] = []
    assemblies: list[AssemblySpec] = []
    joints: list[JointSpec] = []
    joints_complete: bool = False
    drawing_layout: DrawingLayout | None = None

    @property
    def ref(self) -> str:
        return f"{self.id}@{self.version}"

    @classmethod
    def load(cls, path: Path) -> "Pattern":
        with path.open("rb") as fh:
            return cls.model_validate(tomllib.load(fh))


def find_patterns(directory: Path) -> dict[str, Pattern]:
    """Every pattern below ``directory`` (``*.toml``), by ID."""
    found: dict[str, Pattern] = {}
    for path in sorted(directory.rglob("*.toml")):
        pattern = Pattern.load(path)
        if pattern.id in found:
            raise ValueError(f"pattern {pattern.id} defined twice")
        found[pattern.id] = pattern
    return found


def derive(ekm: EkmRecord, packages: dict[str, RulePackage]) -> tuple[EkmRecord, Evaluation]:
    """Apply the EKM's rule packages: every value the rules derive is added as a ``derived`` parameter with
    its rule and inputs. Given parameters are never changed."""
    missing = [p for p in ekm.rule_packages if p not in packages]
    if missing:
        raise ValueError(f"rule packages not found: {', '.join(missing)}")
    evaluation = evaluate_rules([packages[p] for p in ekm.rule_packages], ekm.values(), ekm.functions())
    params = dict(ekm.parameters)
    for name, d in evaluation.derived.items():
        params[name] = Parameter(
            value=d.value, unit=d.unit, status=Status.DERIVED, rule=d.rule, package=d.package, inputs=list(d.inputs)
        )
    return ekm.model_copy(update={"parameters": params}), evaluation


def resolve_args(
    args: Any, values: dict[str, Value], functions: Mapping[str, Callable[..., Value]] | None = None
) -> Any:
    """Arguments with every ``=expression`` string replaced by its value."""
    if isinstance(args, str) and args.startswith(EXPRESSION_PREFIX):
        # A parameter value may itself contain expressions (for example a layout referring to derived lines).
        return resolve_args(evaluate(args[len(EXPRESSION_PREFIX) :], values, functions), values, functions)
    if isinstance(args, dict):
        return {k: resolve_args(v, values, functions) for k, v in args.items()}
    if isinstance(args, list):
        return [resolve_args(v, values, functions) for v in args]
    return args


def _check_args(args: Any, errors: list[str], where: str, functions: frozenset[str] = frozenset()) -> None:
    if isinstance(args, str) and args.startswith(EXPRESSION_PREFIX):
        try:
            parse(args[len(EXPRESSION_PREFIX) :], functions)
        except ValueError as exc:
            errors.append(f"{where}: {exc}")
    elif isinstance(args, dict):
        for v in args.values():
            _check_args(v, errors, where, functions)
    elif isinstance(args, list):
        for v in args:
            _check_args(v, errors, where, functions)
