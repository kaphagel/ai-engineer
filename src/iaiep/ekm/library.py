"""Component library items (ADR-0007; v4 AD-10): reusable products and parts described as data.

A library item is placed on a plate of the design (its host) and turned into general plan operations by
``iaiep.cad.placement``. Three mountings exist:

- ``surface``: a bought-in product represented by a dimensioned envelope and catalogue mass on a host plate face.
- ``wall_opening``: a standard product with fixed geometry (for example an inspection door): a rectangular opening
  in the host plate, the product's envelope on the outer face, and a clearance zone in front of it.
- ``nozzle``: a pipe through the host plate on an inclined axis, a flange on its outer end, a bought-in
  instrument on the flange (for example a level indicator), a withdrawal zone outside, and optionally a shield
  inside above the pipe axis (a protective cover, two flat legs meeting at a ridge).

Standard products do not scale with the equipment they are placed in. Committed items are synthetic; company
items live in the git-ignored reference data.
"""

import tomllib
from pathlib import Path
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

LIBRARY_SCHEMA_VERSION = 2


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Rectangle(_Model):
    """Size on the host face: width along the face's horizontal axis, height up the face."""

    width_mm: float = Field(gt=0)
    height_mm: float = Field(gt=0)


class Box(Rectangle):
    depth_mm: float = Field(gt=0)  # outwards from the host's outer face (envelope) or from the envelope (clearance)


class _Item(_Model):
    schema_version: int
    uuid: UUID  # persistent identity of the item, the same for all its revisions (v4 §10.1)
    id: str = Field(pattern=r"^[a-z0-9-]+\.[a-z0-9-]+$")
    revision: str = Field(min_length=1)
    description: str = Field(min_length=1)
    designation: str = Field(min_length=1)  # catalogue or drawing number
    data_classification: str = Field(pattern="^(public|internal|confidential|restricted)$")
    source: str = Field(min_length=1)
    approved: bool

    @model_validator(mode="after")
    def _schema(self) -> Self:
        if self.schema_version != LIBRARY_SCHEMA_VERSION:
            raise ValueError(f"unsupported library schema_version {self.schema_version}")
        return self

    @property
    def ref(self) -> str:
        return f"{self.id} rev {self.revision}"

    def values(self) -> dict[str, float]:
        """The item's dimensions as values for placement expressions (``item.<group>_<field>``)."""
        out: dict[str, float] = {}
        for name, value in self:
            if isinstance(value, BaseModel):
                for field, v in value:
                    if isinstance(v, int | float) and not isinstance(v, bool):
                        out[f"item.{name}_{field}"] = float(v)
            elif isinstance(value, int | float) and not isinstance(value, bool):
                out[f"item.{name}"] = float(value)
        return out


class Envelope(Box):
    """The product's bounding box outwards from the host's outer face (``depth_mm``); ``inner_depth_mm``: how far
    a part of the opening's size hangs through it into the vessel (a roof door's frame), kept free of other parts."""

    inner_depth_mm: float = Field(default=0, ge=0)


class WallOpeningItem(_Item):
    kind: Literal["standard_product"] = "standard_product"
    mounting: Literal["wall_opening"]
    mass_kg: float = Field(gt=0)
    opening: Rectangle
    envelope: Envelope
    clearance: Box | None = None  # free space in front of the envelope (access, maintenance)

    @model_validator(mode="after")
    def _fits(self) -> Self:
        if self.envelope.width_mm < self.opening.width_mm or self.envelope.height_mm < self.opening.height_mm:
            raise ValueError(f"{self.id}: the envelope must cover the opening")
        return self


class SurfaceMountedItem(_Item):
    """A bought-in product shown as a rectangular envelope on a host face."""

    kind: Literal["standard_product"] = "standard_product"
    mounting: Literal["surface"]
    mass_kg: float = Field(gt=0)
    envelope: Box


class Pipe(_Model):
    designation: str = Field(min_length=1)
    material: str = Field(min_length=1)
    outer_diameter_mm: float = Field(gt=0)
    wall_thickness_mm: float = Field(gt=0)
    length_mm: float = Field(gt=0)  # outside the host's inner face, along the axis
    mass_per_m_kg: float = Field(gt=0)


class Flange(_Model):
    diameter_mm: float = Field(gt=0)
    thickness_mm: float = Field(gt=0)
    material: str = Field(min_length=1)


class Instrument(_Model):
    description: str = Field(min_length=1)
    designation: str = Field(min_length=1)
    mass_kg: float = Field(gt=0)
    diameter_mm: float = Field(gt=0)  # envelope of the part outside the flange
    length_mm: float = Field(gt=0)
    withdrawal_mm: float = Field(ge=0)  # free length needed outside the envelope to pull the instrument out
    connection: str | None = None
    housing_diameter_mm: float | None = Field(default=None, gt=0)
    housing_length_mm: float | None = Field(default=None, gt=0)
    rod_length_mm: float | None = Field(default=None, gt=0)  # into the vessel, beyond the pipe's inner end
    rod_diameter_mm: float | None = Field(default=None, gt=0)
    rod_material: str | None = None


class Shield(_Model):
    """Two flat legs meeting at a ridge parallel to the pipe axis, above it inside the vessel."""

    ridge_above_axis_mm: float = Field(gt=0)
    leg_width_mm: float = Field(gt=0)
    length_mm: float = Field(gt=0)  # along the axis, from the host's inner face
    thickness_mm: float = Field(gt=0)
    opening_angle_deg: float = Field(gt=0, lt=180)
    material: str = Field(min_length=1)


class NozzleItem(_Item):
    kind: Literal["nozzle_assembly"] = "nozzle_assembly"
    mounting: Literal["nozzle"]
    density_kg_m3: float = Field(gt=0)  # of the welded plates (flange, shield)
    hole_clearance_mm: float = Field(ge=0)  # hole diameter minus pipe outer diameter
    pipe: Pipe
    flange: Flange
    instrument: Instrument
    shield: Shield | None = None

    @model_validator(mode="after")
    def _fits(self) -> Self:
        if self.flange.diameter_mm < self.pipe.outer_diameter_mm:
            raise ValueError(f"{self.id}: the flange must be larger than the pipe")
        return self


LibraryItem = Annotated[SurfaceMountedItem | WallOpeningItem | NozzleItem, Field(discriminator="mounting")]
_ADAPTER: TypeAdapter[SurfaceMountedItem | WallOpeningItem | NozzleItem] = TypeAdapter(LibraryItem)


def load_item(path: Path) -> SurfaceMountedItem | WallOpeningItem | NozzleItem:
    with path.open("rb") as fh:
        return _ADAPTER.validate_python(tomllib.load(fh))


def find_items(directory: Path) -> dict[str, SurfaceMountedItem | WallOpeningItem | NozzleItem]:
    """Every library item below ``directory`` (``*.toml``), by ID."""
    found: dict[str, SurfaceMountedItem | WallOpeningItem | NozzleItem] = {}
    for path in sorted(directory.rglob("*.toml")):
        item = load_item(path)
        if item.id in found:
            raise ValueError(f"library item {item.id} defined twice")
        found[item.id] = item
    return found
