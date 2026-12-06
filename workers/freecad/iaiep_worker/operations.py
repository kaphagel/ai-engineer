"""Generic executor of operation plans, version 8 (ADR-0005, ADR-0007, ADR-0008, ADR-0015, ADR-0016, ADR-0017,
ADR-0023): plates, plates bent along straight lines (with round holes and slots), plates folded between planar
facets, profiles, tubes, bought-in envelopes, and cuts by a half-space or a prism (openings). Sub-assemblies
(version 4, nested in version 5) do not change the geometry; the template lists them and draws one drawing per
sub-assembly.

The plan is produced and validated on the platform (``iaiep.cad.plan``); this module only builds FreeCAD solids
from it and knows nothing about the equipment. Object names are the part names with '-' replaced by '_'; the
label keeps the part name. Each object carries the part's persistent UUID (``IaiepUuid``) and reference designation
(``IaiepReferenceDesignation``) as properties.
"""

import itertools

import FreeCAD as App
import Part

from iaiep_worker import sheet

V = App.Vector
PLAN_SCHEMA_VERSION = 8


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
        elif op == "bent_plate":
            shapes[part["name"]] = bent_plate(part)
        elif op == "folded_plate":
            shapes[part["name"]] = folded_plate(part)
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


def folded_plate(part):
    """Every facet thickened along its outward normal, and a mitred wedge along every fold that closes the outer
    face between two facets (the plate folds away from its thickness only); fused into one solid."""
    t = part["thickness_mm"]
    facets = [[V(*p) for p in f] for f in part["facets"]]
    normals = [V(*n) for n in part["outward"]]
    solids = [Part.Face(Part.makePolygon([*f, f[0]])).extrude(n * t) for f, n in zip(facets, normals, strict=True)]
    for i, j in itertools.combinations(range(len(facets)), 2):
        shared = [p for p in facets[i] if any((p - q).Length < 1e-6 for q in facets[j])]
        n1, n2 = normals[i], normals[j]
        if len(shared) != 2 or n1.dot(n2) > 1 - 1e-12:
            continue
        a, b = shared
        corner = (n1 + n2) * (t / (1 + n1.dot(n2)))
        quad = [a, a + n1 * t, a + corner, a + n2 * t]
        solids.append(Part.Face(Part.makePolygon([*quad, quad[0]])).extrude(b - a))
    fused = solids[0].multiFuse(solids[1:]).removeSplitter()
    if len(fused.Solids) != 1:
        raise ValueError(f"{part['name']}: the folded plate is not one solid ({len(fused.Solids)} pieces)")
    return fused.Solids[0]


def tube(part):
    r, t, length = part["outer_diameter_mm"] / 2, part["wall_thickness_mm"], part["length_mm"]
    start, axis = V(*part["origin"]), V(*part["direction"])
    outer = Part.makeCylinder(r, length, start, axis)
    if part.get("solid", False):
        return outer
    return outer.cut(Part.makeCylinder(r - t, length, start, axis))


def bent_plate(part):
    """The exact section (lines and arcs) swept along the direction; all holes cut in one boolean."""
    origin, x_axis, y_axis = V(*part["origin"]), V(*part["x_axis"]), V(*part["y_axis"])
    direction = V(*part["direction"]).normalize()
    legs, bends = part["legs_mm"], part["bends_deg"]
    r, t, k = part["inner_radius_mm"], part["thickness_mm"], part["k_factor"]

    def at(p):
        return origin + x_axis * p[0] + y_axis * p[1]

    edges = []
    for seg in sheet.segments(legs, bends, r, t):
        if seg[0] == "line":
            edges.append(Part.LineSegment(at(seg[1]), at(seg[2])).toShape())
        else:
            edges.append(Part.Arc(at(seg[1]), at(seg[2]), at(seg[3])).toShape())
    solid = Part.Face(Part.Wire(edges)).extrude(direction * part["length_mm"])
    tools = []
    for h in part.get("holes", []):
        point, normal = sheet.hole_on_face(h["v_mm"], legs, bends, r, t, k)
        axis = x_axis * normal[0] + y_axis * normal[1]
        along = x_axis * normal[1] - y_axis * normal[0]  # the leg's direction
        centre = at(point) + direction * h["u_mm"] - axis * 1.0
        if h.get("diameter_mm") is not None:
            tools.append(Part.makeCylinder(h["diameter_mm"] / 2, t + 2.0, centre, axis))
        else:
            size = h["size_mm"]
            face = rounded_rectangle(centre, direction, along, size[0] / 2, size[1] / 2, h.get("corner_radius_mm", 0))
            tools.append(face.extrude(axis * (t + 2.0)))
    return solid.cut(Part.makeCompound(tools)) if tools else solid


def rounded_rectangle(centre, u, v, a, b, r):
    """Face of the rectangle 2a x 2b around ``centre`` in the plane of the unit vectors u and v, corners rounded."""

    def p(x, y):
        return centre + u * x + v * y

    if r <= 0:
        pts = [p(-a, -b), p(a, -b), p(a, b), p(-a, b)]
        return Part.Face(Part.makePolygon([*pts, pts[0]]))
    c = r * (1 - 2**-0.5)  # a corner arc's middle point lies this far in from the corner
    edges = [
        Part.LineSegment(p(-a + r, -b), p(a - r, -b)).toShape(),
        Part.Arc(p(a - r, -b), p(a - c, -b + c), p(a, -b + r)).toShape(),
        Part.LineSegment(p(a, -b + r), p(a, b - r)).toShape(),
        Part.Arc(p(a, b - r), p(a - c, b - c), p(a - r, b)).toShape(),
        Part.LineSegment(p(a - r, b), p(-a + r, b)).toShape(),
        Part.Arc(p(-a + r, b), p(-a + c, b - c), p(-a, b - r)).toShape(),
        Part.LineSegment(p(-a, b - r), p(-a, -b + r)).toShape(),
        Part.Arc(p(-a, -b + r), p(-a + c, -b + c), p(-a + r, -b)).toShape(),
    ]
    return Part.Face(Part.Wire(edges))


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
