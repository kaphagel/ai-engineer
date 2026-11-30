"""Generic executor of operation plans, version 5 (ADR-0005, ADR-0007, ADR-0008, ADR-0015, ADR-0016): plates,
profiles, tubes, bought-in envelopes, and cuts by a half-space or a prism (openings). Sub-assemblies (version 4,
nested in version 5) do not change the geometry; the template lists them and draws one drawing per sub-assembly.

The plan is produced and validated on the platform (``iaiep.cad.plan``); this module only builds FreeCAD solids
from it and knows nothing about the equipment. Object names are the part names with '-' replaced by '_'; the
label keeps the part name. Each object carries the part's persistent UUID (``IaiepUuid``) and reference designation
(``IaiepReferenceDesignation``) as properties.
"""

import itertools

import FreeCAD as App
import Part

V = App.Vector
PLAN_SCHEMA_VERSION = 5


def execute(doc, plan):
    """Build every part of the plan. Returns {part name: FreeCAD object}, in plan order."""
    if plan.get("schema_version") != PLAN_SCHEMA_VERSION:
        raise ValueError(f"unsupported plan schema_version {plan.get('schema_version')}")
    shapes = {}
    for part in plan["parts"]:
        op = part["op"]
        if op in ("plate", "bought_in"):
            shapes[part["name"]] = plate(part["outline"], part["extrude"])
        elif op == "profile":
            shapes[part["name"]] = profile(part)
        elif op == "tube":
            shapes[part["name"]] = tube(part)
        else:
            raise ValueError(f"{part['name']}: unknown operation {op!r}")
    for cut in plan.get("cuts", []):
        target = cut["target"]
        if cut.get("outline") is not None:
            tool = plate(cut["outline"], cut["extrude"])
        else:
            tool = half_space(V(*cut["point"]), V(*cut["normal"]))
        shapes[target] = shapes[target].cut(tool)
    specs = {part["name"]: part for part in plan["parts"]}
    objects = {}
    for name, shape in shapes.items():
        obj = doc.addObject("Part::Feature", name.replace("-", "_"))
        obj.Label = name
        obj.Shape = shape
        obj.addProperty("App::PropertyString", "IaiepUuid", "IAIEP", "Persistent identity of the part")
        obj.IaiepUuid = specs[name]["uuid"]
        obj.addProperty("App::PropertyString", "IaiepReferenceDesignation", "IAIEP", "Product designation of the owner")
        obj.IaiepReferenceDesignation = specs[name].get("reference_designation") or ""
        objects[name] = obj
    return objects


def plate(outline, extrude):
    pts = [V(*p) for p in outline]
    return Part.Face(Part.makePolygon([*pts, pts[0]])).extrude(V(*extrude))


def profile(part):
    origin, x_axis, y_axis = V(*part["origin"]), V(*part["x_axis"]), V(*part["y_axis"])
    section = [origin + x_axis * a + y_axis * b for a, b in part["outline"]]
    face = Part.Face(Part.makePolygon([*section, section[0]]))
    return face.extrude(V(*part["direction"]) * part["length_mm"])


def tube(part):
    r, t, length = part["outer_diameter_mm"] / 2, part["wall_thickness_mm"], part["length_mm"]
    start, axis = V(*part["origin"]), V(*part["direction"])
    outer = Part.makeCylinder(r, length, start, axis)
    if part.get("solid", False):
        return outer
    return outer.cut(Part.makeCylinder(r - t, length, start, axis))


def half_space(point, normal, size=1.0e5):
    """Large box on the side of the plane through `point` that `normal` points to."""
    u = normal.cross(V(0, 0, 1) if abs(normal.z) < 0.9 else V(1, 0, 0)).normalize()
    w = normal.cross(u)
    corners = [point + u * a * size + w * b * size for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    return Part.Face(Part.makePolygon([*corners, corners[0]])).extrude(normal * size)


def region(sections):
    """Solid lofted (ruled) through closed planar sections, bottom to top."""
    wires = []
    for section in sections:
        pts = [V(*p) for p in section]
        wires.append(Part.makePolygon([*pts, pts[0]]))
    solids = [Part.makeLoft([a, b], True, True) for a, b in itertools.pairwise(wires)]
    return solids[0] if len(solids) == 1 else solids[0].fuse(solids[1:])
