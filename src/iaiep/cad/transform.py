"""Rigid moves of plan parts (ADR-0022, ADR-0023): a rotation followed by a translation, applied to every kind of part,
cut and keep-out region, so a part keeps its shape, volume and identity."""

import math
from collections.abc import Callable, Sequence
from typing import Any

from iaiep.cad.plan import BentPlate, BoughtIn, Cut, FoldedPlate, Part, Plate, Profile, Region, Tube, Vec3

Rename = Callable[[str], str]


def _same(name: str) -> str:
    return name


class Rigid:
    """``point(p) = R p + origin`` with the proper rotation ``R`` whose columns are the images of x, y and z."""

    def __init__(self, columns: Sequence[Vec3], origin: Vec3 = (0.0, 0.0, 0.0)) -> None:
        self.columns = tuple(columns)
        self.origin = origin

    @classmethod
    def about_z(cls, rotation_deg: float = 0.0, origin: Vec3 = (0.0, 0.0, 0.0)) -> "Rigid":
        c, s = math.cos(math.radians(rotation_deg)), math.sin(math.radians(rotation_deg))
        return cls(((c, s, 0.0), (-s, c, 0.0), (0.0, 0.0, 1.0)), origin)

    @classmethod
    def from_axes(cls, x_axis: Vec3, y_axis: Vec3, origin: Vec3 = (0.0, 0.0, 0.0)) -> "Rigid":
        """The local frame whose x and y axes are given (in the target frame); z = x cross y. The axes must be
        perpendicular; they are normalised."""
        x, y = _unit(x_axis), _unit(y_axis)
        if abs(sum(a * b for a, b in zip(x, y, strict=True))) > 1e-9:
            raise ValueError("a frame's x_axis and y_axis must be perpendicular")
        z = (x[1] * y[2] - x[2] * y[1], x[2] * y[0] - x[0] * y[2], x[0] * y[1] - x[1] * y[0])
        return cls((x, y, z), origin)

    def vector(self, v: Vec3) -> Vec3:
        cx, cy, cz = self.columns
        return tuple(cx[i] * v[0] + cy[i] * v[1] + cz[i] * v[2] for i in range(3))  # type: ignore[return-value]

    def point(self, p: Vec3) -> Vec3:
        x, y, z = self.vector(p)
        return (x + self.origin[0], y + self.origin[1], z + self.origin[2])


def move_part(part: Part, m: Rigid, rename: Rename = _same) -> Part:
    """The part moved by ``m``; its name and zone renamed (its sub-assembly is the caller's)."""
    update: dict[str, Any] = {"name": rename(part.name), "zone": rename(part.zone)}
    if isinstance(part, Plate | BoughtIn):
        update |= {"outline": [m.point(p) for p in part.outline], "extrude": m.vector(part.extrude)}
    elif isinstance(part, Profile | BentPlate):
        update |= {
            "origin": m.point(part.origin),
            "x_axis": m.vector(part.x_axis),
            "y_axis": m.vector(part.y_axis),
            "direction": m.vector(part.direction),
        }
    elif isinstance(part, FoldedPlate):  # the flat pattern does not move
        update |= {
            "facets": [[m.point(p) for p in f] for f in part.facets],
            "outward": [m.vector(n) for n in part.outward],
        }
    elif isinstance(part, Tube):
        update |= {"origin": m.point(part.origin), "direction": m.vector(part.direction)}
    moved: Part = part.model_copy(update=update)
    return moved


def move_cut(cut: Cut, m: Rigid, rename: Rename = _same) -> Cut:
    return cut.model_copy(
        update={
            "target": rename(cut.target),
            "point": None if cut.point is None else m.point(cut.point),
            "normal": None if cut.normal is None else m.vector(cut.normal),
            "outline": None if cut.outline is None else [m.point(p) for p in cut.outline],
            "extrude": None if cut.extrude is None else m.vector(cut.extrude),
        }
    )


def move_region(region: Region, m: Rigid, rename: Rename = _same) -> Region:
    return region.model_copy(
        update={"id": rename(region.id), "sections": [[m.point(p) for p in s] for s in region.sections]}
    )


def _unit(v: Vec3) -> Vec3:
    n = math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2)
    if n == 0:
        raise ValueError("a frame axis must not be zero")
    return (v[0] / n, v[1] / n, v[2] / n)
