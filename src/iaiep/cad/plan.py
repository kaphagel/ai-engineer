"""Operation plan for the CAD worker, version 5 (ADR-0005, ADR-0007, ADR-0008, ADR-0015, ADR-0016; v4 §9.1, GE-04).

A plan describes a weldment as general operations in global coordinates (mm): flat plates, rolled profiles,
tubes, bought-in items (an envelope solid with catalogue data), and cuts by a half-space or a prism (openings),
plus keep-out regions for checks and a drawing definition. Version 2 added prism cuts and bought-in items;
version 3 gives every part a persistent UUID and the reference designation of its owner; version 4 adds the
fabrication sub-assemblies the parts are welded into; version 5 nests sub-assemblies (``parent``), and the worker
draws one drawing per scope: the record and every sub-assembly (ADR-0016 D-15).
The plan builder (``iaiep.cad.build`` from an EKM record) produces it; the worker's
generic template ``weldment`` executes it and contains no equipment geometry. Each part carries the metadata the
BOM, flat patterns and checks need, so the worker never interprets part names.
"""

from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

PLAN_SCHEMA_VERSION = 5

Vec3 = tuple[float, float, float]
Vec2 = tuple[float, float]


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
    mark_prefix: str = Field(pattern="^[A-Z]$")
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
    mark_prefix: str = Field(pattern="^[A-Z]$")
    description: str = Field(min_length=1)
    zone_label: str | None = None
    origin: Vec3  # centre of the start face
    direction: Vec3
    length_mm: float = Field(gt=0)
    outer_diameter_mm: float = Field(gt=0)
    wall_thickness_mm: float = Field(gt=0)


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


Part = Annotated[Plate | Profile | Tube | BoughtIn, Field(discriminator="op")]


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


class View(_Model):
    name: Literal["front", "top", "side", "iso"]
    direction: Vec3
    x_direction: Vec3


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
