"""A system's general arrangement (ADR-0022): the subsystems' plans moved into the system's frame and merged into one
plan, drawn as one general arrangement whose parts list shows each subsystem with its own drawing number. No
equipment knowledge.

Each subsystem is placed by its ``placement`` (origin and rotation about the vertical axis; expressions on the
system's values and the subsystems' final values). Its parts, cuts and keep-out regions are moved rigidly and
renamed with the subsystem ID as prefix; its sub-assemblies are nested in one sub-assembly per subsystem, which
carries the subsystem's drawing number. Bought-in items stay delivered loose (ADR-0015).
"""

import math
from collections.abc import Callable, Mapping
from typing import Any

from iaiep.cad.build import Built
from iaiep.cad.cli import plan_for
from iaiep.cad.drawing_def import drawing_definition
from iaiep.cad.plan import Assembly, BentPlate, BoughtIn, Cut, Part, Plan, Plate, Profile, Region, Tube, Vec3
from iaiep.ekm.content import Content
from iaiep.ekm.model import EkmRecord, Parameter, Status, resolve_args
from iaiep.rules.expressions import ExpressionError, Value

GENERATOR = {"id": "iaiep.arrangement", "version": "0.1.0"}


class Placement:
    """A rigid move: rotation about the vertical axis, then a translation."""

    def __init__(self, origin: Vec3 = (0.0, 0.0, 0.0), rotation_deg: float = 0.0) -> None:
        self.origin = origin
        a = math.radians(rotation_deg)
        self.c, self.s = math.cos(a), math.sin(a)

    def vector(self, v: Vec3) -> Vec3:
        return (self.c * v[0] - self.s * v[1], self.s * v[0] + self.c * v[1], v[2])

    def point(self, p: Vec3) -> Vec3:
        x, y, z = self.vector(p)
        return (x + self.origin[0], y + self.origin[1], z + self.origin[2])


def move_part(part: Part, m: Placement, rename: Callable[[str], str]) -> Part:
    """The part moved by ``m`` and renamed; its sub-assembly is renamed by the caller."""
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
    elif isinstance(part, Tube):
        update |= {"origin": m.point(part.origin), "direction": m.vector(part.direction)}
    moved: Part = part.model_copy(update=update)
    return moved


def move_cut(cut: Cut, m: Placement, rename: Callable[[str], str]) -> Cut:
    return cut.model_copy(
        update={
            "target": rename(cut.target),
            "point": None if cut.point is None else m.point(cut.point),
            "normal": None if cut.normal is None else m.vector(cut.normal),
            "outline": None if cut.outline is None else [m.point(p) for p in cut.outline],
            "extrude": None if cut.extrude is None else m.vector(cut.extrude),
        }
    )


def move_region(region: Region, m: Placement, rename: Callable[[str], str]) -> Region:
    return region.model_copy(
        update={"id": rename(region.id), "sections": [[m.point(p) for p in s] for s in region.sections]}
    )


def placements(system: EkmRecord, subsystem_values: Mapping[str, Mapping[str, Value]]) -> dict[str, Placement]:
    """Each subsystem's placement, its expressions evaluated on the system's values and the subsystems' values."""
    env: dict[str, Value] = dict(system.values())
    for sid, values in subsystem_values.items():
        env |= {f"{sid}.{n}": v for n, v in values.items()}
    found = {}
    for sub in system.subsystems:
        if sub.placement is None:
            found[sub.id] = Placement()
            continue
        try:
            origin = resolve_args(sub.placement.origin_mm, env)
            rotation = resolve_args(sub.placement.rotation_deg, env)
        except ExpressionError as exc:
            raise ValueError(f"subsystem {sub.id}: placement: {exc}") from exc
        if not (isinstance(origin, list) and len(origin) == 3):
            raise ValueError(f"subsystem {sub.id}: placement origin_mm must give [x, y, z]")
        found[sub.id] = Placement((float(origin[0]), float(origin[1]), float(origin[2])), float(rotation))
    return found


def arrangement_record(system: EkmRecord, subsystems: Mapping[str, EkmRecord]) -> EkmRecord:
    """The system record with every subsystem value added as ``<subsystem>.<name>``, for the drawing layout."""
    params = dict(system.parameters)
    for sid, ekm in subsystems.items():
        for name, p in ekm.parameters.items():
            if p.value is not None:
                params[f"{sid}.{name}"] = Parameter(
                    value=p.value, unit=p.unit, status=Status.DERIVED, rule=f"subsystem {sid}: {name}"
                )
    return system.model_copy(update={"parameters": params})


def arrangement_plan(system: EkmRecord, subsystems: Mapping[str, tuple[EkmRecord, Content]]) -> tuple[EkmRecord, Plan]:
    """The arrangement record and the merged plan of the subsystems (each composed and derived) in the system's
    frame, with the system's drawing layout as one general arrangement."""
    plans = {sid: plan_for(ekm, content) for sid, (ekm, content) in subsystems.items()}
    final = {sid: ekm for sid, (ekm, _) in plans.items()}
    moves = placements(system, {sid: ekm.values() for sid, ekm in final.items()})

    parts: list[Part] = []
    assemblies: list[Assembly] = []
    cuts: list[Cut] = []
    regions: list[Region] = []
    for sid, (ekm, plan) in plans.items():

        def rename(name: str, sid: str = sid) -> str:
            return f"{sid}-{name}"

        assemblies.append(
            Assembly(
                id=sid,
                uuid=ekm.uuid,
                description=ekm.drawing.get("title", sid),
                drawing_number=ekm.drawing.get("drawing_number"),
            )
        )
        assemblies += [
            a.model_copy(update={"id": rename(a.id), "parent": rename(a.parent) if a.parent else sid})
            for a in plan.assemblies
        ]
        for p in plan.parts:
            moved = move_part(p, moves[sid], rename)
            # Bought-in items stay delivered loose (ADR-0015); every other part goes into its subsystem.
            loose = isinstance(p, BoughtIn)
            assembly = None if loose else (rename(p.assembly) if p.assembly else sid)
            parts.append(moved.model_copy(update={"assembly": assembly}))
        cuts += [move_cut(c, moves[sid], rename) for c in plan.cuts]
        regions += [move_region(r, moves[sid], rename) for r in plan.regions]

    record = arrangement_record(system, final)
    built = Built(
        profiles=[p for p in parts if isinstance(p, Profile | Tube)],
        fittings=[p for p in parts if isinstance(p, Plate) and not p.flat_pattern],
        bought_in=[p for p in parts if isinstance(p, BoughtIn)],
    )
    drawing = drawing_definition(record, built, GENERATOR).model_copy(update={"assembly_drawings": False})
    plan = Plan(
        generator=GENERATOR,
        name=system.id.replace("-", "_"),
        parts=parts,
        assemblies=assemblies,
        cuts=cuts,
        regions=regions,
        drawing=drawing,
        record={n: str(p.value) for n, p in sorted(system.parameters.items()) if p.value is not None},
    )
    return record, plan
