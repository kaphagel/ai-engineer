"""Operation plan for the CAD worker, version 8 (ADR-0005, ADR-0007, ADR-0008, ADR-0015, ADR-0016, ADR-0017; v4 §9.1,
GE-04).

A plan describes a weldment as general operations in global coordinates (mm): flat plates, rolled profiles,
tubes, bought-in items (an envelope solid with catalogue data), and cuts by a half-space or a prism (openings),
plus keep-out regions for checks and a drawing definition. Version 2 added prism cuts and bought-in items;
version 3 gives every part a persistent UUID and the reference designation of its owner; version 4 adds the
fabrication sub-assemblies the parts are welded into; version 5 nests sub-assemblies (``parent``), and the worker
draws one drawing per scope: the record and every sub-assembly (ADR-0016 D-15); version 6 adds plates bent along
straight lines with round holes on their flat pattern, version 7 slots (rounded rectangles) among those holes
(ADR-0017), version 8 plates folded between planar facets with their unfolded flat pattern (ADR-0023).
The plan builder (``iaiep.cad.build`` from an EKM record) produces it; the worker's
generic template ``weldment`` executes it and contains no equipment geometry. Each part carries the metadata the
BOM, flat patterns and checks need, so the worker never interprets part names.
"""

import math
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from iaiep.cad import sheet

PLAN_SCHEMA_VERSION = 8

Vec3 = tuple[float, float, float]
Vec2 = tuple[float, float]

# Item marks the worker gives itself: plates, fittings, bought-in items and sub-assemblies. A profile or tube with one
# of these prefixes would share marks with them in the parts list.
RESERVED_MARK_PREFIXES = frozenset("PFKA")
MarkPrefix = Annotated[str, Field(pattern="^[A-Z]$")]


def _own_mark_prefix(prefix: str) -> str:
    if prefix in RESERVED_MARK_PREFIXES:
        raise ValueError(
            f"mark prefix {prefix!r} is reserved for the worker's own items "
            f"({', '.join(sorted(RESERVED_MARK_PREFIXES))})"
        )
    return prefix


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Section(_Model):
    """Rolled section as it appears in the BOM. The shape itself is given by the part (outline or tube size)."""

    name: str = Field(min_length=1)
    designation: str = Field(min_length=1)
    material: str = Field(min_length=1)
    mass_per_m_kg: float = Field(gt=0)


class _Part(_Model):
    name: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
    role: str = Field(min_length=1)  # BOM grouping and checks, for example "panel", "stiffener", "base plate"
    zone: str = Field(min_length=1)  # where the part sits, for example the panel it stands on
    # A part may reach into keep-out regions (for example bracing inside a hopper).
    inside_allowed: bool = False
    # Persistent identity and full product designation, set by the plan builder from the part's owner (ADR-0008).
    uuid: UUID | None = None
    reference_designation: str | None = None
    # The fabrication sub-assembly the part is welded into in the workshop; none: the part is delivered loose.
    assembly: str | None = None


class Plate(_Part):
    """Planar outline swept along ``extrude`` (the thickness direction and amount)."""

    op: Literal["plate"] = "plate"
    outline: list[Vec3] = Field(min_length=3)
    extrude: Vec3
    thickness_mm: float = Field(gt=0)
    material: str = Field(min_length=1)
    density_kg_m3: float = Field(gt=0)  # plate masses come from the solid volume
    # Flat-pattern plates (category "plate" in the BOM, one DXF per distinct contour); others are fittings.
    flat_pattern: bool = False
    # The face the flat pattern is measured on is ``outline`` (not the face moved by ``extrude``).
    description: str = Field(min_length=1)
    description_mixed: str | None = None  # flat-pattern items whose parts have different descriptions
    sort_key: tuple[int, str] = (0, "")
    bom_size_mm: Vec3 | None = None  # fittings: size in the parts list (length, width, thickness)

    @model_validator(mode="after")
    def _fitting_size(self) -> Self:
        if not self.flat_pattern and self.bom_size_mm is None:
            raise ValueError(f"{self.name}: a fitting plate needs bom_size_mm")
        return self


class Profile(_Part):
    """Section ``outline`` in the plane (origin, x_axis, y_axis), extruded along ``direction`` by ``length_mm``."""

    op: Literal["profile"] = "profile"
    section: Section
    mark_prefix: Annotated[MarkPrefix, AfterValidator(_own_mark_prefix)]
    description: str = Field(min_length=1)
    zone_label: str | None = None  # appended to the BOM description when all parts of an item share one zone
    outline: list[Vec2] = Field(min_length=3)
    origin: Vec3
    x_axis: Vec3
    y_axis: Vec3
    direction: Vec3
    length_mm: float = Field(gt=0)


class Tube(_Part):
    op: Literal["tube"] = "tube"
    section: Section
    mark_prefix: Annotated[MarkPrefix, AfterValidator(_own_mark_prefix)]
    description: str = Field(min_length=1)
    zone_label: str | None = None
    origin: Vec3  # centre of the start face
    direction: Vec3
    length_mm: float = Field(gt=0)
    outer_diameter_mm: float = Field(gt=0)
    wall_thickness_mm: float = Field(gt=0)
    solid: bool = False


class BoughtIn(_Part):
    """A bought-in or standard product from the component library (v4 AD-10), shown as its envelope: the
    planar ``outline`` swept along ``extrude``. Its mass comes from the catalogue, not from the solid."""

    op: Literal["bought_in"] = "bought_in"
    item: str = Field(min_length=1)  # library item ID
    revision: str = Field(min_length=1)
    designation: str = Field(min_length=1)  # catalogue or drawing number, as in the parts list
    description: str = Field(min_length=1)
    mass_kg: float = Field(gt=0)
    outline: list[Vec3] = Field(min_length=3)
    extrude: Vec3


class Hole(_Model):
    """A hole through a bent plate, centred at (``u_mm``, ``v_mm``) on its flat pattern (ADR-0017): round
    (``diameter_mm``) or a slot, a rectangle of ``size_mm`` (along u, along v) with rounded corners."""

    u_mm: float
    v_mm: float
    diameter_mm: float | None = Field(default=None, gt=0)
    size_mm: Vec2 | None = None
    corner_radius_mm: float = Field(default=0.0, ge=0)

    @model_validator(mode="after")
    def _form(self) -> Self:
        if (self.diameter_mm is None) == (self.size_mm is None):
            raise ValueError("a hole needs either diameter_mm or size_mm")
        if self.size_mm is not None:
            if min(self.size_mm) <= 0:
                raise ValueError("a slot's size must be positive")
            if 2 * self.corner_radius_mm > min(self.size_mm):
                raise ValueError("a slot's corner radius must be at most half its width")
        return self

    @property
    def half_size(self) -> Vec2:
        """Half its extent along u and along v."""
        if self.size_mm is None:
            r = (self.diameter_mm or 0.0) / 2
            return r, r
        return self.size_mm[0] / 2, self.size_mm[1] / 2

    @property
    def area(self) -> float:
        if self.size_mm is None:
            return math.pi * ((self.diameter_mm or 0.0) / 2) ** 2
        r = self.corner_radius_mm
        return self.size_mm[0] * self.size_mm[1] - (4 - math.pi) * r * r


class BentPlate(_Part):
    """A plate bent along straight lines (ADR-0017; ``iaiep.cad.sheet``): the section is a walk on one face in the
    plane through ``origin`` spanned by ``x_axis`` and ``y_axis``, starting at the origin along ``x_axis`` with the
    thickness towards ``y_axis``; straight ``legs_mm`` (tangent lengths) and signed ``bends_deg`` between them
    (positive: towards the thickness). It is swept along ``direction`` by ``length_mm``. Always a flat-pattern part:
    the flat pattern is ``length_mm`` by the developed width with the ``k_factor``; holes are given on it."""

    op: Literal["bent_plate"] = "bent_plate"
    origin: Vec3
    x_axis: Vec3
    y_axis: Vec3
    direction: Vec3
    length_mm: float = Field(gt=0)
    legs_mm: list[float] = Field(min_length=1)
    bends_deg: list[float] = []
    thickness_mm: float = Field(gt=0)
    inner_radius_mm: float = Field(ge=0)
    k_factor: float = Field(ge=0, le=0.5)
    holes: list[Hole] = []
    material: str = Field(min_length=1)
    density_kg_m3: float = Field(gt=0)
    description: str = Field(min_length=1)
    sort_key: tuple[int, str] = (0, "")

    @model_validator(mode="after")
    def _shape(self) -> Self:
        errors = []
        if len(self.bends_deg) != len(self.legs_mm) - 1:
            errors.append(f"{len(self.legs_mm)} legs need {len(self.legs_mm) - 1} bends")
        errors += [f"leg {i} must be longer than 0" for i, x in enumerate(self.legs_mm) if x <= 0]
        errors += [
            f"bend {i} must be within ±180° and not 0" for i, b in enumerate(self.bends_deg) if not 0 < abs(b) <= 180
        ]
        axes = (_unit(self.x_axis), _unit(self.y_axis), _unit(self.direction))
        if any(abs(_dot(a, b)) > 1e-6 for a, b in ((axes[0], axes[1]), (axes[0], axes[2]), (axes[1], axes[2]))):
            errors.append("x_axis, y_axis and direction must be perpendicular")
        if not errors:
            steps = sheet.walk(self.legs_mm, self.bends_deg, self.inner_radius_mm, self.thickness_mm, self.k_factor)
            for h in self.holes:
                half_u, half_v = h.half_size
                inside = half_u <= h.u_mm <= self.length_mm - half_u
                if not inside or sheet.hole_leg(h.v_mm, half_v, steps) is None:
                    errors.append(f"hole at ({h.u_mm:g}, {h.v_mm:g}) mm is not inside one straight leg")
        if errors:
            raise ValueError(f"{self.name}: " + "; ".join(errors))
        return self


class FoldedPlate(_Part):
    """A plate folded along straight lines between planar facets (ADR-0023; ``iaiep.cad.folded``), for example a
    round-to-rectangle transition developed by triangulation. ``facets`` are its inner face, each planar; facets that
    share an edge are folded along it, away from the thickness only. Each facet is thickened along its ``outward``
    normal and every fold is closed by a mitred wedge. Always a flat-pattern part: ``flat_outline`` is the unfolded
    inner face, ``fold_lines`` the folds on it."""

    op: Literal["folded_plate"] = "folded_plate"
    facets: list[list[Vec3]] = Field(min_length=1)
    outward: list[Vec3] = Field(min_length=1)
    thickness_mm: float = Field(gt=0)
    material: str = Field(min_length=1)
    density_kg_m3: float = Field(gt=0)
    description: str = Field(min_length=1)
    sort_key: tuple[int, str] = (0, "")
    flat_outline: list[Vec2] = Field(min_length=3)
    fold_lines: list[tuple[Vec2, Vec2]] = []

    @model_validator(mode="after")
    def _shape(self) -> Self:
        errors = []
        if len(self.outward) != len(self.facets):
            errors.append("one outward normal per facet")
        for k, (facet, n) in enumerate(zip(self.facets, self.outward, strict=False)):
            if len(facet) < 3:
                errors.append(f"facet {k} needs at least 3 points")
                continue
            if abs(math.sqrt(_dot(n, n)) - 1) > 1e-6:
                errors.append(f"facet {k}: the outward normal must be a unit vector")
            if any(abs(_dot(n, _minus(p, facet[0]))) > 1e-3 for p in facet):
                errors.append(f"facet {k} is not planar or not square to its normal")
        if errors:
            raise ValueError(f"{self.name}: " + "; ".join(errors))
        return self


Part = Annotated[Plate | Profile | Tube | BoughtIn | BentPlate | FoldedPlate, Field(discriminator="op")]


class Cut(_Model):
    """Removes material from ``target``: either the half-space on the side ``normal`` points to, from the plane
    through ``point``, or the prism of the planar ``outline`` swept along ``extrude`` (an opening)."""

    op: Literal["cut"] = "cut"
    target: str
    point: Vec3 | None = None
    normal: Vec3 | None = None
    outline: list[Vec3] | None = Field(default=None, min_length=3)
    extrude: Vec3 | None = None

    @model_validator(mode="after")
    def _one_form(self) -> Self:
        plane = self.point is not None and self.normal is not None
        prism = self.outline is not None and self.extrude is not None
        if plane == prism or (plane and self.outline is not None) or (prism and self.point is not None):
            raise ValueError(f"cut of {self.target}: give either point and normal, or outline and extrude")
        return self


class Region(_Model):
    """Closed volume lofted (ruled) through planar sections, bottom to top. Parts not marked ``inside_allowed``
    must not reach into a ``keep_out`` region by more than 1 mm³."""

    id: str = Field(min_length=1)
    purpose: Literal["keep_out"]
    sections: list[list[Vec3]] = Field(min_length=2)


class Assembly(_Model):
    """A fabrication sub-assembly: parts welded together in the workshop and delivered as one piece, with its own
    drawing (ADR-0015). Its parts name it in ``assembly``; a nested one names the sub-assembly it is welded or
    bolted into in ``parent`` (ADR-0016 D-15)."""

    id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
    uuid: UUID
    description: str = Field(min_length=1)
    parent: str | None = None
    # A sub-assembly with its own drawing elsewhere (a subsystem in a system's arrangement, ADR-0022): the parts
    # list refers to that drawing number instead of numbering a new one.
    drawing_number: str | None = None


class View(_Model):
    name: Literal["front", "top", "side", "iso"]
    direction: Vec3
    x_direction: Vec3


# ISO 5455 preferred scales 1:n (ADR-0016 D-4) and the letters of sections and details (D-5: no I, O or Q).
SCALE_DENOMINATORS = (1, 2, 5, 10, 20, 50, 100, 200)
LETTERS = list("ABCDEFGHJKLMNPRSTUVWXYZ")
LETTER = r"^[A-HJ-NPR-Z]{1,2}$"


def letters(n: int) -> list[str]:
    """The first ``n`` view letters: A to Z without I, O and Q, then AA, AB, …"""
    single = LETTERS
    double = [a + b for a in single for b in single]
    if n > len(single) + len(double):
        raise ValueError(f"{n} sections and details: too many letters")
    return [*single, *double][:n]


class SectionView(_Model):
    """A section (ADR-0016 D-5): the cutting plane through ``point`` with ``normal`` (towards the viewer; the material
    on that side is removed), drawn as a cutting line on the main view ``view``; ``scale_denominator`` none: the main
    scale. Placed on a sheet after the first, labelled "SECTION A-A" with its scale."""

    letter: str = Field(pattern=LETTER)
    view: Literal["front", "top", "side"]
    point: Vec3
    normal: Vec3
    x_direction: Vec3
    scale_denominator: int | None = None


class DetailView(_Model):
    """A detail (ADR-0016 D-5): the circle of ``radius_mm`` (model mm) around the model point ``centre`` of the main
    view or section ``view`` (a section's letter), enlarged at ``scale_denominator``; labelled "DETAIL C"."""

    letter: str = Field(pattern=LETTER)
    view: str
    centre: Vec3
    radius_mm: float = Field(gt=0)
    scale_denominator: int


class Dimension(_Model):
    """Distance between two model points in a view. Rows count outwards from the view (0 nearest); ``side`` is the
    side of the view the dimension stands on."""

    name: str = Field(min_length=1)
    kind: Literal["DistanceX", "DistanceY"]
    view: Literal["front", "top", "side"]
    a: Vec3
    b: Vec3
    expected_mm: float
    row: int = Field(ge=0)
    side: Literal[1, -1] = 1


class DrawingDefinition(_Model):
    title_block: dict[str, str]  # every editable field of the title block
    status: str = Field(min_length=1)
    views: list[View]
    dimensions: list[Dimension]
    notes: list[str]
    document_type: str = "Weldment drawing"
    assembly_document_type: str = "Assembly drawing"  # the drawings of the sub-assemblies (ADR-0016 D-15)
    sections: list[SectionView] = []
    details: list[DetailView] = []
    # False: only the general arrangement, no drawing per sub-assembly (a system's arrangement, ADR-0022).
    assembly_drawings: bool = True

    @model_validator(mode="after")
    def _views(self) -> Self:
        errors = []
        directions = {v.name: v.direction for v in self.views}
        found = [s.letter for s in self.sections] + [d.letter for d in self.details]
        if len(found) != len(set(found)):
            errors.append("section and detail letters must be unique")
        for s in self.sections:
            if s.view not in directions:
                errors.append(f"section {s.letter}: no main view {s.view!r}")
            elif abs(_dot(_unit(s.normal), _unit(directions[s.view]))) > 1e-6:
                errors.append(f"section {s.letter}: its normal must be perpendicular to the {s.view} view direction")
            if abs(_dot(_unit(s.normal), _unit(s.x_direction))) > 1e-6:
                errors.append(f"section {s.letter}: x_direction must be perpendicular to the normal")
        bases = set(directions) - {"iso"} | {s.letter for s in self.sections}
        errors += [
            f"detail {d.letter}: no main view or section {d.view!r}" for d in self.details if d.view not in bases
        ]
        scales = [s.scale_denominator for s in self.sections if s.scale_denominator is not None]
        scales += [d.scale_denominator for d in self.details]
        errors += [f"scale 1:{n} is not a preferred scale (ISO 5455)" for n in scales if n not in SCALE_DENOMINATORS]
        if errors:
            raise ValueError("; ".join(errors))
        return self


def _unit(v: Vec3) -> Vec3:
    n = (v[0] ** 2 + v[1] ** 2 + v[2] ** 2) ** 0.5
    if n == 0:
        raise ValueError("a direction must not be zero")
    return v[0] / n, v[1] / n, v[2] / n


def _minus(a: Vec3, b: Vec3) -> Vec3:
    return a[0] - b[0], a[1] - b[1], a[2] - b[2]


def _dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


class Plan(_Model):
    schema_version: int = PLAN_SCHEMA_VERSION
    generator: dict[str, str]  # id and version of the plan generator
    name: str = Field(pattern=r"^[a-z0-9_-]+$")  # base name of the model files
    parts: list[Part]
    assemblies: list[Assembly] = []
    cuts: list[Cut] = []
    regions: list[Region] = []
    drawing: DrawingDefinition
    record: dict[str, str] = {}  # readable copy of the inputs stored in the native model

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        names = [p.name for p in self.parts]
        errors = []
        if len(names) != len(set(names)):
            errors.append("part names must be unique")
        errors += [f"cut target {c.target!r} is not a part" for c in self.cuts if c.target not in set(names)]
        uuids = [p.uuid for p in self.parts]
        errors += [f"part {p.name} has no uuid" for p in self.parts if p.uuid is None]
        if len(uuids) != len(set(uuids)):
            errors.append("part UUIDs must be unique")
        assemblies = [a.id for a in self.assemblies]
        if len(assemblies) != len(set(assemblies)):
            errors.append("sub-assembly IDs must be unique")
        used = {p.assembly for p in self.parts} - {None}
        errors += [
            f"part {p.name}: no sub-assembly {p.assembly!r}"
            for p in self.parts
            if p.assembly not in {None, *assemblies}
        ]
        parents = {a.id: a.parent for a in self.assemblies}
        errors += [
            f"sub-assembly {a}: no parent {p!r}" for a, p in parents.items() if p is not None and p not in parents
        ]
        used |= {p for p in parents.values() if p is not None}
        errors += [f"sub-assembly {a} has no parts" for a in assemblies if a not in used]
        for a in parents:
            seen, p = {a}, parents[a]
            while p is not None and p in parents and p not in seen:
                seen.add(p)
                p = parents[p]
            if p == a:
                errors.append(f"sub-assembly {a} contains itself")
        errors += [
            f"bought-in item {p.name} is delivered loose, not in a sub-assembly"
            for p in self.parts
            if isinstance(p, BoughtIn) and p.assembly
        ]
        if errors:
            raise ValueError("; ".join(errors))
        return self
