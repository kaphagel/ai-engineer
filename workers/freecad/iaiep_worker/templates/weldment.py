"""Template: generic weldment from an operation plan (ADR-0005, ADR-0008; v4 §9.1, GE-04).

Executes the plan (iaiep_worker.operations), measures the model, and produces the BOM, flat patterns, drawing
and exports. Everything equipment-specific (geometry, part descriptions, dimensions, notes) comes from the plan;
this module contains no equipment geometry.
"""

import hashlib
import math
import os
import re

import FreeCAD as App
import Part

from iaiep_worker import drawing as dw
from iaiep_worker import dxf, flat
from iaiep_worker import layout as lay
from iaiep_worker import operations as ops
from iaiep_worker import panel as pnl
from iaiep_worker import sheet as sm

TEMPLATE_ID = "weldment"
VERSION = "0.16.0"

V = App.Vector


def run(job, out_dir):
    plan = job["plan"]
    title_block = plan["drawing"]["title_block"]

    doc = App.newDocument("Weldment")
    dw.use_millimetres(doc)
    dw.disable_face_detection()
    _store_record(doc, plan.get("record", {}))
    objects = ops.execute(doc, plan)
    doc.recompute()
    parts = [{"name": p["name"], "obj": objects[p["name"]], "spec": p} for p in plan["parts"]]
    plates = [p for p in parts if p["spec"]["op"] == "plate" and p["spec"]["flat_pattern"]]
    profiles = [p for p in parts if p["spec"]["op"] in ("profile", "tube")]
    fittings = [p for p in parts if p["spec"]["op"] == "plate" and not p["spec"]["flat_pattern"]]
    bought = [p for p in parts if p["spec"]["op"] == "bought_in"]
    bent = [p for p in parts if p["spec"]["op"] == "bent_plate"]
    folded = [p for p in parts if p["spec"]["op"] == "folded_plate"]
    ordered = plates + bent + folded + profiles + fittings + bought

    measurements = _measure(plates, profiles, fittings + bought, plan.get("regions", []), bent, folded)
    if job.get("connectivity"):
        measurements["connectivity"] = _connectivity({p["name"]: p["obj"].Shape for p in parts}, job["connectivity"])
    plate_bom = _plate_bom(plates)
    plate_bom += _bent_bom(bent, start=len(plate_bom))
    plate_bom += _folded_bom(folded, start=len(plate_bom))
    bom = plate_bom + _profile_bom(profiles, start=len(plate_bom))
    bom += _fitting_bom(fittings, start=len(bom))
    bom += _bought_in_bom(bought, start=len(bom))
    _add_identities(bom, {p["name"]: p["spec"] for p in parts})
    assemblies = _assemblies(plan, bom, title_block["drawing_number"])
    flat_patterns = _write_flat_patterns(plate_bom, title_block["drawing_number"], out_dir)
    dw.log("model, measurements and flat patterns done")
    # Drawings are optional (product owner, 7 Dec 2026): without them there is no GUI phase (run_job.sh).
    with_drawings = job.get("drawings", True)
    drawings = _make_drawings(doc, parts, plan, bom, assemblies, measurements) if with_drawings else []

    name = plan["name"]
    step_path = os.path.join(out_dir, f"{name}.step")
    Part.setStaticValue("write.step.schema", "AP242DIS")
    import Import

    Import.export([part["obj"] for part in ordered], step_path)
    doc.saveAs(os.path.join(out_dir, f"{name}.FCStd"))

    return {
        "plan_generator": plan["generator"],
        "measurements": measurements,
        "bom": bom,
        "assemblies": assemblies,
        "flat_patterns": flat_patterns,
        "drawings_made": with_drawings,
        "drawing": drawings[0]["result"] if drawings else None,
        "drawings": [{k: v for k, v in d.items() if k != "result"} for d in drawings],
        "files": {
            "model": f"{name}.FCStd",
            "step": f"{name}.step",
            "drawings": [d["pdf"] for d in drawings],
            "flat_patterns": [fp["file"] for fp in flat_patterns],
        },
        "geometry_signature": _signature(ordered),
        "view_signatures": dw.view_signatures(doc),
    }


def _store_record(doc, record):
    """Readable copy of the inputs inside the native model (the job file is the source)."""
    sheet = doc.addObject("Spreadsheet::Sheet", "Parameters")
    for row, name in enumerate(sorted(record), start=1):
        sheet.set(f"A{row}", name)
        sheet.set(f"B{row}", "'" + str(record[name]))


# --- measurements (taken from the model; the platform compares them with its own calculation) ----


def _normal(spec):
    return flat.unit(tuple(spec["extrude"]))


def _inner_face(plate):
    """The face the plate outline lies on (the flat pattern is measured on it)."""
    spec = plate["spec"]
    n, p0 = V(*_normal(spec)), V(*spec["outline"][0])
    for face in plate["obj"].Shape.Faces:
        if abs(abs(face.normalAt(0, 0).dot(n)) - 1) < 1e-9 and abs((face.Vertexes[0].Point - p0).dot(n)) < 1e-6:
            return face
    raise RuntimeError(f"{plate['name']}: outline face not found")


def _model_flat_contour(plate):
    return _model_flat_contours(plate)[0]


def _model_flat_contours(plate):
    """Outline and holes (openings) of the plate's outline face, in its own plane."""
    face = _inner_face(plate)

    def points(wire):
        return [(v.Point.x, v.Point.y, v.Point.z) for v in wire.OrderedVertexes]

    holes = [points(w) for w in face.Wires if not w.isSame(face.OuterWire)]
    return flat.flat_contours(points(face.OuterWire), holes, _normal(plate["spec"]))


def _measure(plates, profiles, fittings, regions, bent=(), folded=()):
    """Bent plates (ADR-0017) and folded plates (ADR-0023) are checked like plates for overlaps and keep-out regions;
    their size and volume are compared through the geometry signature."""
    bent, folded = list(bent), list(folded)
    sheets = plates + bent + folded
    bought = [f for f in fittings if f["spec"]["op"] == "bought_in"]
    fittings = [f for f in fittings if f["spec"]["op"] == "plate"]
    attached = profiles + fittings
    owner = {p["name"]: p["spec"]["zone"] for p in attached}
    # Plates other than profiles do not stand on their zone's plate: overlaps there are cut-outs (connections).
    standing = {p["name"] for p in profiles}
    plate_profile = [
        {**o, "own_plate": o["parts"][1] in standing and o["parts"][0] == owner[o["parts"][1]]}
        for o in _overlaps(sheets, attached)
    ]
    panels = {}
    for pl in plates:
        contour = _model_flat_contour(pl)
        width, height = flat.flat_size(contour)
        n = _inner_face(pl).normalAt(0, 0)
        panels[pl["name"]] = {
            "flat_size_mm": [round(width, 2), round(height, 2)],
            "flat_area_m2": round(flat.polygon_area(contour) / 1e6, 6),
            "slope_to_horizontal_deg": round(math.degrees(math.acos(min(1.0, abs(n.z)))), 4),
            "normal": [round(n.x, 9) + 0.0, round(n.y, 9) + 0.0, round(n.z, 9) + 0.0],  # sign not defined
            "volume_m3": round(pl["obj"].Shape.Volume * 1e-9, 9),
        }
    compound = Part.makeCompound([part["obj"].Shape for part in sheets + attached + bought])
    bb = compound.optimalBoundingBox()
    keep_out = [(r["id"], ops.region(r["sections"])) for r in regions if r["purpose"] == "keep_out"]
    checked = [a for a in attached + bent + folded if not a["spec"]["inside_allowed"]]
    return {
        "panels": panels,
        "bent_plates": {b["name"]: {"volume_mm3": round(b["obj"].Shape.Volume, 1)} for b in bent},
        "folded_plates": {f["name"]: {"volume_mm3": round(f["obj"].Shape.Volume, 1)} for f in folded},
        "overall_mm": [round(bb.XLength, 2), round(bb.YLength, 2), round(bb.ZLength, 2)],
        "profiles": {pr["name"]: _measure_profile(pr) for pr in profiles},
        "fittings": {f["name"]: _measure_fitting(f) for f in fittings},
        "bought_in": {f["name"]: _measure_fitting(f) for f in bought},
        "openings": {pl["name"]: _openings(pl) for pl in plates if _openings(pl)},
        "solids_valid": all(part["obj"].Shape.isValid() for part in sheets + attached + bought),
        # A profile must not cut into the plate it stands on, nor plates into each other; a bought-in item
        # (envelope of a standard product) must not overlap anything.
        "interferences": _overlaps(sheets, sheets)
        + [o for o in plate_profile if o["own_plate"]]
        + _overlaps(bought, sheets + attached)
        + _overlaps(bought, bought),
        # Copes, cut-outs and corner connections are not modelled: overlaps there are expected.
        "connection_overlaps": [o for o in plate_profile if not o["own_plate"]] + _overlaps(attached, attached),
        # Nothing outside the plates may reach into a keep-out region (for a hopper: the bulk material).
        "inside_hopper": [
            {**found, "region": region_id}
            for region_id, region in keep_out
            for found in _inside(checked + bought, region)
        ],
    }


def _connectivity(shapes, request):
    """Exact distances between the solids of the candidate pairs the plan could not rule out (ADR-0033), skipping a
    pair already joined through other parts; the pairs of ``measure`` always (declared joints, ADR-0034). A solid
    wholly inside another counts as touching."""
    tol = request["joint_gap_mm"]

    def distance(a, b):
        sa, sb = shapes[a], shapes[b]
        d = sa.distToShape(sb)[0]
        nested = sa.BoundBox.isInside(sb.BoundBox) or sb.BoundBox.isInside(sa.BoundBox)
        if d > tol and nested and sa.common(sb).Volume > 1e-6:
            d = 0.0
        return round(d, 4)

    known = {}
    parent = {name: name for name in shapes}

    def find(n):
        while parent[n] != n:
            parent[n] = parent[parent[n]]
            n = parent[n]
        return n

    touching, apart = [], []
    for a, b in request["pairs"]:
        if find(a) == find(b):
            continue
        d = known.setdefault((a, b), distance(a, b))
        if d <= tol:
            touching.append([a, b, d])
            parent[find(a)] = find(b)
        else:
            apart.append([a, b, d])
    measured = [[a, b, known[(a, b)] if (a, b) in known else distance(a, b)] for a, b in request.get("measure", [])]
    return {"joint_gap_mm": tol, "touching": touching, "apart": apart, "measured": measured}


def _inside(parts, region):
    found = []
    for part in parts:
        solid = part["obj"].Shape
        if not solid.BoundBox.intersect(region.BoundBox):
            continue
        volume = solid.common(region).Volume
        if volume > 1.0:
            found.append({"part": part["name"], "volume_mm3": round(volume, 1)})
    return found


def _measure_profile(profile):
    """Length of the solid measured along its axis, its section area and its position, from the model."""
    spec = profile["spec"]
    along = V(*spec["direction"])
    shape = profile["obj"].Shape
    positions = [v.Point.dot(along) for v in shape.Vertexes]
    bb = shape.optimalBoundingBox()
    return {
        "kind": spec["role"],
        "panel": spec["zone"],
        "profile": spec["section"]["name"],
        "length_mm": round(max(positions) - min(positions), 2),
        "section_area_mm2": round(shape.Volume / spec["length_mm"], 2),
        "position_mm": [round(bb.Center.x, 2), round(bb.Center.y, 2)],
        "top_z_mm": round(bb.ZMax, 2),
    }


def _measure_fitting(fitting):
    bb = fitting["obj"].Shape.BoundBox
    return {
        "kind": fitting["spec"]["role"],
        "panel": fitting["spec"]["zone"],
        "size_mm": [round(bb.XLength, 2), round(bb.YLength, 2), round(bb.ZLength, 2)],
        "position_mm": [round(bb.Center.x, 2), round(bb.Center.y, 2)],
        "z_mm": [round(bb.ZMin, 2), round(bb.ZMax, 2)],
        "volume_mm3": round(fitting["obj"].Shape.Volume, 1),
    }


def _overlaps(group_a, group_b):
    """Pairs of solids that overlap by more than 1 mm³ (they should at most touch)."""
    found = []
    same = group_a is group_b
    for i, a in enumerate(group_a):
        for b in group_a[i + 1 :] if same else group_b:
            sa, sb = a["obj"].Shape, b["obj"].Shape
            if not sa.BoundBox.intersect(sb.BoundBox):
                continue
            volume = sa.common(sb).Volume
            if volume > 1.0:
                found.append({"parts": [a["name"], b["name"]], "volume_mm3": round(volume, 1)})
    return found


# --- BOM and flat patterns ---------------------------------------------------------------------


def _add_identities(bom, specs):
    """Every BOM item lists the UUIDs of its parts and their reference designations (ADR-0008)."""
    for item in bom:
        names = item.get("parts") or item["panels"]
        item["part_uuids"] = [specs[n]["uuid"] for n in names]
        item["reference_designations"] = sorted({specs[n].get("reference_designation") or "" for n in names} - {""})


def _plate_bom(plates):
    """One BOM item per distinct flat pattern, thickness and material (mirror-identical plates share an item)."""
    groups = {}
    for pl in plates:
        contour, holes = _model_flat_contours(pl)
        width, height = flat.flat_size(contour)
        hole_key = tuple(sorted((round(min(u for u, _ in h), 1), round(min(v for _, v in h), 1)) for h in holes))
        s = pl["spec"]
        key = (round(width, 1), round(height, 1), round(flat.polygon_area(contour), -2), hole_key)
        key += (s["thickness_mm"], s["material"])
        groups.setdefault(key, []).append((pl, contour, holes))
    items = []
    for (width, height, *_), members in sorted(groups.items(), key=lambda kv: tuple(kv[1][0][0]["spec"]["sort_key"])):
        first = members[0][0]["spec"]
        descriptions = {m[0]["spec"]["description"] for m in members}
        description = first["description"] if len(descriptions) == 1 else first["description_mixed"]
        unit_mass = members[0][0]["obj"].Shape.Volume * 1e-9 * first["density_kg_m3"]
        items.append(
            {
                "item": len(items) + 1,
                "kind": "plate",
                "mark": f"P{len(items) + 1}",
                "description": description or first["description"],
                "panels": [m[0]["name"] for m in members],
                "quantity": len(members),
                "thickness_mm": first["thickness_mm"],
                "flat_size_mm": [round(width, 1), round(height, 1)],
                "material": first["material"],
                "unit_mass_kg": round(unit_mass, 2),
                "total_mass_kg": round(unit_mass * len(members), 2),
                "contour": members[0][1],
                "holes": members[0][2],
            }
        )
    return items


def _bent_bom(parts, start):
    """Bent plates (ADR-0017): one plate item per flat pattern (length, developed width, bends and holes); mass from
    the volume. The flat pattern is the developed rectangle with the holes and the bend lines."""
    groups = {}
    for p in parts:
        s = p["spec"]
        width = sm.developed_width(s["legs_mm"], s["bends_deg"], s["inner_radius_mm"], s["thickness_mm"], s["k_factor"])
        holes = tuple(sorted(_hole_key(h) for h in s["holes"]))
        bends = tuple(round(b, 3) for b in s["bends_deg"])
        key = (round(s["length_mm"], 1), round(width, 1), s["thickness_mm"], s["material"], bends, holes)
        groups.setdefault(key, []).append((p, width))
    items = []
    for _key, members in sorted(groups.items(), key=lambda kv: tuple(kv[1][0][0]["spec"]["sort_key"])):
        first, width = members[0]
        s = first["spec"]
        length = s["length_mm"]
        unit_mass = first["obj"].Shape.Volume * 1e-9 * s["density_kg_m3"]
        lines = sm.bend_lines(s["legs_mm"], s["bends_deg"], s["inner_radius_mm"], s["thickness_mm"], s["k_factor"])
        n = start + len(items) + 1
        items.append(
            {
                "item": n,
                "kind": "plate",
                "mark": f"P{n}",
                "description": s["description"],
                "panels": [m[0]["name"] for m in members],
                "quantity": len(members),
                "thickness_mm": s["thickness_mm"],
                "flat_size_mm": [round(length, 1), round(width, 1)],
                "material": s["material"],
                "unit_mass_kg": round(unit_mass, 2),
                "total_mass_kg": round(unit_mass * len(members), 2),
                "k_factor": s["k_factor"],
                "contour": [(0.0, 0.0), (length, 0.0), (length, width), (0.0, width)],
                "holes": [_slot_outline(h) for h in s["holes"] if h.get("size_mm") is not None],
                "circles": [((h["u_mm"], h["v_mm"]), h["diameter_mm"] / 2) for h in s["holes"] if h.get("diameter_mm")],
                "bend_lines": [((0.0, v), (length, v)) for v in lines],
            }
        )
    return items


def _folded_bom(parts, start):
    """Folded plates (ADR-0023): one plate item per flat pattern (the unfolded inner face the platform computed, with
    its fold lines); mass from the volume. Mirror-identical plates share an item."""
    groups = {}
    for p in parts:
        s = p["spec"]
        contour = [tuple(q) for q in s["flat_outline"]]
        width, height = flat.flat_size(contour)
        key = (round(width, 1), round(height, 1), round(flat.polygon_area(contour), -2), s["thickness_mm"])
        key += (s["material"], len(s["fold_lines"]))
        groups.setdefault(key, []).append((p, contour, width, height))
    items = []
    for _key, members in sorted(groups.items(), key=lambda kv: tuple(kv[1][0][0]["spec"]["sort_key"])):
        first, contour, width, height = members[0]
        s = first["spec"]
        unit_mass = first["obj"].Shape.Volume * 1e-9 * s["density_kg_m3"]
        n = start + len(items) + 1
        items.append(
            {
                "item": n,
                "kind": "plate",
                "mark": f"P{n}",
                "description": s["description"],
                "panels": [m[0]["name"] for m in members],
                "quantity": len(members),
                "thickness_mm": s["thickness_mm"],
                "flat_size_mm": [round(width, 1), round(height, 1)],
                "material": s["material"],
                "unit_mass_kg": round(unit_mass, 2),
                "total_mass_kg": round(unit_mass * len(members), 2),
                "folds": len(s["fold_lines"]),
                "contour": contour,
                "holes": [],
                "bend_lines": [(tuple(a), tuple(b)) for a, b in s["fold_lines"]],
            }
        )
    return items


def _hole_key(h):
    size = h.get("size_mm") or (h["diameter_mm"], 0)
    return round(h["u_mm"], 1), round(h["v_mm"], 1), round(size[0], 1), round(size[1], 1), h.get("corner_radius_mm", 0)


def _slot_outline(h):
    """A slot on the flat pattern: closed outline with bulges for its rounded corners (quarter arcs)."""
    cu, cv = h["u_mm"], h["v_mm"]
    a, b = h["size_mm"][0] / 2, h["size_mm"][1] / 2
    r = h.get("corner_radius_mm", 0)
    if r <= 0:
        return [(cu - a, cv - b), (cu + a, cv - b), (cu + a, cv + b), (cu - a, cv + b)]
    q = math.tan(math.pi / 8)  # bulge of a counter-clockwise quarter arc
    return [
        (cu - a + r, cv - b, 0.0),
        (cu + a - r, cv - b, q),
        (cu + a, cv - b + r, 0.0),
        (cu + a, cv + b - r, q),
        (cu + a - r, cv + b, 0.0),
        (cu - a + r, cv + b, q),
        (cu - a, cv + b - r, 0.0),
        (cu - a, cv - b + r, q),
    ]


def _profile_bom(profiles, start):
    """One BOM item per role, section and cut length. Mass from the catalogue mass per metre. Roles are listed
    in the order they first appear in the plan."""
    roles = list(dict.fromkeys(p["spec"]["role"] for p in profiles))
    groups = {}
    for pr in profiles:
        spec = pr["spec"]
        groups.setdefault((spec["role"], spec["section"]["name"], round(spec["length_mm"])), []).append(pr)
    items = []
    counters = dict.fromkeys(roles, 0)
    used_marks = set()
    for (role, _, _length), members in sorted(groups.items(), key=lambda kv: (roles.index(kv[0][0]), kv[0][1:])):
        counters[role] += 1
        spec = members[0]["spec"]
        mark_number = counters[role]
        mark = f"{spec['mark_prefix']}{mark_number}"
        while mark in used_marks:
            mark_number += 1
            mark = f"{spec['mark_prefix']}{mark_number}"
        counters[role] = mark_number
        used_marks.add(mark)
        section = spec["section"]
        zones = {m["spec"]["zone"] for m in members}
        where = f", {spec['zone_label']}" if len(zones) == 1 and spec.get("zone_label") else ""
        unit_mass = section["mass_per_m_kg"] * spec["length_mm"] / 1000
        items.append(
            {
                "item": start + len(items) + 1,
                "kind": role,
                "mark": mark,
                "description": f"{spec['description']}{where}",
                "parts": [m["name"] for m in members],
                "quantity": len(members),
                "profile": section["name"],
                "section": section["designation"],
                "length_mm": round(spec["length_mm"], 1),
                "material": section["material"],
                "unit_mass_kg": round(unit_mass, 2),
                "total_mass_kg": round(unit_mass * len(members), 2),
            }
        )
    return items


def _fitting_bom(fittings, start):
    """Plates that are not flat-pattern plates: one item per role and plate size; mass from the volume."""
    groups = {}
    for f in fittings:
        spec = f["spec"]
        groups.setdefault((spec["role"], tuple(spec["bom_size_mm"])), []).append(f)
    items = []
    for (_role, size), members in sorted(groups.items()):
        spec = members[0]["spec"]
        unit_mass = members[0]["obj"].Shape.Volume * 1e-9 * spec["density_kg_m3"]
        items.append(
            {
                "item": start + len(items) + 1,
                "kind": "fitting",
                "mark": f"F{len(items) + 1}",
                "description": spec["description"],
                "parts": [m["name"] for m in members],
                "quantity": len(members),
                "section": f"PL {size[2]:g}x{size[0]:g}x{size[1]:g}",
                "size_mm": list(size),
                "material": spec["material"],
                "unit_mass_kg": round(unit_mass, 2),
                "total_mass_kg": round(unit_mass * len(members), 2),
            }
        )
    return items


def _bought_in_bom(parts, start):
    """Bought-in and standard products: one item per library item and revision; mass from the catalogue."""
    groups = {}
    for p in parts:
        spec = p["spec"]
        groups.setdefault((spec["item"], spec["revision"]), []).append(p)
    items = []
    for (_item, _revision), members in sorted(groups.items()):
        spec = members[0]["spec"]
        items.append(
            {
                "item": start + len(items) + 1,
                "kind": "bought_in",
                "mark": f"K{len(items) + 1}",
                "description": spec["description"],
                "parts": [m["name"] for m in members],
                "quantity": len(members),
                "section": spec["designation"],
                "library_item": f"{spec['item']} rev {spec['revision']}",
                "unit_mass_kg": round(spec["mass_kg"], 2),
                "total_mass_kg": round(spec["mass_kg"] * len(members), 2),
            }
        )
    return items


def _assemblies(plan, bom, drawing_number):
    """The sub-assembly items (ADR-0015, ADR-0016 D-15). Sub-assemblies with the same direct parts (marks and
    quantities) and the same nested sub-assemblies share one item with its own drawing number; parts in no
    sub-assembly are listed loose by mark. Items are numbered in plan order (a parent before its children). The hand
    of mirrored sub-assemblies is not compared."""
    by_mark = {i["mark"]: i for i in bom}
    mark_of = {n: i["mark"] for i in bom for n in (i.get("parts") or i["panels"])}
    specs = plan.get("assemblies", [])
    parent = {a["id"]: a.get("parent") for a in specs}
    direct = {a["id"]: {} for a in specs}
    loose = {}
    for p in plan["parts"]:
        counts = direct[p["assembly"]] if p.get("assembly") else loose
        counts[mark_of[p["name"]]] = counts.get(mark_of[p["name"]], 0) + 1
    children = {a["id"]: [] for a in specs}
    for a in specs:
        if parent[a["id"]]:
            children[parent[a["id"]]].append(a["id"])
    keys = {}

    def key(a):
        if a not in keys:
            parts = tuple(sorted(direct[a].items(), key=lambda kv: by_mark[kv[0]]["item"]))
            nested = {}
            for c in children[a]:
                nested[key(c)] = nested.get(key(c), 0) + 1
            keys[a] = (parts, tuple(sorted(nested.items(), key=repr)))
        return keys[a]

    groups = {}
    for a in specs:
        groups.setdefault(key(a["id"]), []).append(a)
    item_mark = {k: f"A{n}" for n, k in enumerate(groups, start=1)}

    def unit_mass(k):
        parts, nested = k
        return sum(by_mark[m]["unit_mass_kg"] * q for m, q in parts) + sum(unit_mass(c) * q for c, q in nested)

    items = []
    for n, (k, members) in enumerate(groups.items(), start=1):
        parts, nested = k
        unit = unit_mass(k)
        items.append(
            {
                "item": n,
                "mark": f"A{n}",
                "description": members[0]["description"],
                "drawing_number": members[0].get("drawing_number") or f"{drawing_number}-A{n}",
                "assemblies": [a["id"] for a in members],
                "assembly_uuids": [a["uuid"] for a in members],
                "parents": [parent[a["id"]] for a in members],
                "quantity": len(members),
                "top_level_quantity": sum(1 for a in members if not parent[a["id"]]),
                "parts": [{"mark": m, "quantity": q} for m, q in parts],
                "children": sorted(
                    ({"mark": item_mark[c], "quantity": q} for c, q in nested), key=lambda c: int(c["mark"][1:])
                ),
                "unit_mass_kg": round(unit, 2),
                "total_mass_kg": round(unit * len(members), 2),
            }
        )
    loose_items = [
        {"mark": m, "quantity": q, "total_mass_kg": round(by_mark[m]["unit_mass_kg"] * q, 2)}
        for m, q in sorted(loose.items(), key=lambda kv: by_mark[kv[0]]["item"])
    ]
    return {"items": items, "loose": loose_items}


def _section_text(item):
    if item["kind"] == "plate":
        return f"PL {item['thickness_mm']:g}"
    if item["kind"] in ("fitting", "bought_in"):
        return item["section"]
    return f"{item['section']} L={item['length_mm']:.0f}"


def _openings(plate):
    """Size of each opening in the plate, in its own plane (width along u, height along v), and position of
    its lower-left corner."""
    _, holes = _model_flat_contours(plate)
    result = []
    for h in holes:
        us, vs = [u for u, _ in h], [v for _, v in h]
        result.append(
            {
                "size_mm": [round(max(us) - min(us), 2), round(max(vs) - min(vs), 2)],
                "corner_mm": [round(min(us), 2), round(min(vs), 2)],
            }
        )
    return result


def _write_flat_patterns(bom, drawing_number, out_dir):
    results = []
    for item in bom:
        contour = item.pop("contour")
        holes = item.pop("holes")
        circles = item.pop("circles", [])
        bend_lines = item.pop("bend_lines", [])
        file_name = f"flat_{item['mark']}.dxf"
        label = f"{drawing_number} {item['mark']} QTY {item['quantity']} T={item['thickness_mm']:g} {item['material']}"
        if bend_lines and "folds" in item:
            label += f" FOLDS {len(bend_lines)} (INNER FACE)"
        elif bend_lines:
            label += f" BENDS {len(bend_lines)} K={item['k_factor']:g} (ASSUMED)"
        dxf.write_flat_pattern(
            os.path.join(out_dir, file_name), [contour, *holes], [((10.0, -40.0), 25.0, label)], circles, bend_lines
        )
        result = {"mark": item["mark"], "file": file_name, "contour": [[round(u, 3), round(v, 3)] for u, v in contour]}
        if holes:
            result["holes"] = [[[round(p[0], 3), round(p[1], 3)] for p in h] for h in holes]
        results.append(result)
    return results


# --- drawing ---------------------------------------------------------------------------------

DIM_ROW = 10.0  # paper mm between dimension rows
DIM_FIRST = 8.0  # first dimension row beyond the view
DIM_TEXT = 7.0  # room for the text beyond the outermost row

PARTS_LIST_HEADER = ["Item", "Mark", "Qty", "Description", "Drawing / section", "Mass kg"]  # direct children
PARTS_LIST_COLUMNS = [12.0, 14.0, 10.0, 62.0, 48.0, 22.0]
VIEW_OBJECTS = {"front": "ViewFront", "top": "ViewTop", "side": "ViewLeft", "iso": "ViewIso"}


def _make_drawings(doc, parts, plan, bom, assemblies, m):
    """One drawing per scope (ADR-0016 D-15): the general arrangement of the whole record, then one drawing per
    sub-assembly item, showing the parts of its first sub-assembly with everything nested in it. Each parts list
    shows the scope's direct children: sub-assembly items with their drawing numbers, and parts. All drawings are
    views of the same model."""
    definition = plan["drawing"]
    title_block = definition["title_block"]
    number = title_block["drawing_number"]
    by_mark = {i["mark"]: i for i in bom}
    items = {a["mark"]: a for a in assemblies["items"]}
    ordered = [p for p in parts if p["spec"]["op"] == "plate" and p["spec"]["flat_pattern"]]
    ordered += [p for p in parts if p not in ordered]

    rows = [
        [
            a["mark"],
            str(a["top_level_quantity"]),
            a["description"],
            a["drawing_number"],
            _kg(a, a["top_level_quantity"]),
        ]
        for a in assemblies["items"]
        if a["top_level_quantity"]
    ]
    for loose in assemblies["loose"]:
        i = by_mark[loose["mark"]]
        rows.append(
            [i["mark"], str(loose["quantity"]), i["description"], _section_text(i), f"{loose['total_mass_kg']:.1f}"]
        )
    ga = _make_page(
        doc,
        "",
        [p["obj"] for p in ordered],
        m["overall_mm"],
        definition,
        {**title_block},
        rows,
        definition["notes"],
        definition["dimensions"],
        definition.get("sections", []),
        definition.get("details", []),
    )
    drawings = [
        {
            "number": number,
            "revision": title_block.get("revision_index", ""),
            "kind": "general_arrangement",
            "title": title_block.get("title", ""),
            "scope": "record",
            "assemblies": [],
            "page": ga["page"],
            "pdf": _pdf_name(number),
            "sheets": _sheet_files(number, ga["sheets"]),
            "sheet": ga["sheet"],
            "scale": ga["scale"],
            "parts_list": [r[3] for r in rows],
            "result": ga,
        }
    ]

    if not definition.get("assembly_drawings", True):
        return drawings  # their drawings are made elsewhere (a system's arrangement, ADR-0022)
    parent_number = {}
    for a in assemblies["items"]:
        for c in a["children"]:
            parent_number[c["mark"]] = a["drawing_number"]
    for a in assemblies["items"]:
        first = a["assemblies"][0]
        scope = _descendants(plan, first)
        sources = [p for p in ordered if p["spec"].get("assembly") in scope]
        rows = [
            [
                c["mark"],
                str(c["quantity"]),
                items[c["mark"]]["description"],
                items[c["mark"]]["drawing_number"],
                _kg(items[c["mark"]], c["quantity"]),
            ]
            for c in a["children"]
        ]
        for p in a["parts"]:
            i = by_mark[p["mark"]]
            rows.append(
                [
                    i["mark"],
                    str(p["quantity"]),
                    i["description"],
                    _section_text(i),
                    f"{i['unit_mass_kg'] * p['quantity']:.1f}",
                ]
            )
        notes = [
            f"REQUIRED {a['quantity']} OFF: {', '.join(a['assemblies'])}",
            f"ASSEMBLY OF {parent_number.get(a['mark'], number)}",
        ]
        fields = {
            **title_block,
            "title": a["description"].upper(),
            "supplementary_title_1": title_block.get("title", ""),
            "drawing_number": a["drawing_number"],
            "document_type": definition.get("assembly_document_type", "Assembly drawing"),
        }
        page = _make_page(
            doc, f"{a['mark']}_", [p["obj"] for p in sources], _extents(sources), definition, fields, rows, notes, []
        )
        failed = [c for c in page["checks"] if c["status"] != "pass"]
        detail = (
            "; ".join(f"{c['id']}: {c['detail']}" for c in failed)
            if failed
            else f"{len(page['checks'])} checks passed (title block, views)"
        )
        page["checks"] = [
            {
                "id": f"drawing.{a['mark']}",
                "status": "fail" if failed else "pass",
                "detail": f"{a['drawing_number']} {page['sheet']} {page['scale']}: {detail}",
            }
        ]
        drawings[0]["result"]["checks"] += page["checks"]
        drawings.append(
            {
                "number": a["drawing_number"],
                "revision": title_block.get("revision_index", ""),
                "kind": "assembly",
                "title": a["description"],
                "scope": first,
                "assemblies": a["assemblies"],
                "page": page["page"],
                "pdf": _pdf_name(a["drawing_number"]),
                "sheets": _sheet_files(a["drawing_number"], page["sheets"]),
                "sheet": page["sheet"],
                "scale": page["scale"],
                "parts_list": [r[3] for r in rows],
            }
        )
    return drawings


def _make_page(doc, prefix, sources, extents, definition, title_block, rows, notes, dims, sections=(), details=()):
    """One drawing: on its first sheet the front, top, side and isometric views of ``sources`` at a scale and on a
    sheet chosen to fit, the planned dimensions, the parts list with notes; then the sections and details, in letter
    order, on further sheets (ADR-0016 D-1, D-4, D-5). Every sheet has the title block ("sheet n/m") and the status
    marking."""
    ex, ey, ez = extents
    views_def = {v["name"]: v for v in definition["views"]}
    iso = views_def["iso"]
    rows = [[str(n), *row] for n, row in enumerate(rows, start=1)]
    panel_svg, panel_w, panel_h = pnl.side_panel_svg(PARTS_LIST_HEADER, rows, PARTS_LIST_COLUMNS, notes)
    layout = lay.plan_layout(
        front=(ex, ez),
        top=(ex, ey),
        side=(ey, ez),
        iso=lay.projected_size((ex, ey, ez), tuple(iso["direction"]), tuple(iso["x_direction"])),
        side_panel=(panel_w, panel_h),
        margins={
            view: DIM_FIRST + DIM_ROW * max((d["row"] for d in dims if d["view"] == view), default=0) + DIM_TEXT
            for view in ("front", "top", "side")
        },
    )
    scale = 1.0 / layout.scale_denominator
    cuts = [("section", s) for s in sections] + [("detail", d) for d in details]
    cut_scales = [c.get("scale_denominator") or layout.scale_denominator for _, c in cuts]
    low, high = _bounds(sources) if cuts else ((0, 0, 0), extents)
    sizes = []
    for (kind, c), n in zip(cuts, cut_scales, strict=True):
        if kind == "detail":
            sizes.append((2 * c["radius_mm"] / n, 2 * c["radius_mm"] / n))
            continue
        circles = [(tuple(d["centre"]), d["radius_mm"]) for d in details if d["view"] == c["letter"]]
        w, h = lay.section_size(low, high, tuple(c["normal"]), tuple(c["x_direction"]), circles)
        sizes.append((w / n, h / n))
    more = lay.pack_sheets(sizes, layout.sheet) if cuts else []
    sheet_count = 1 + len(more)
    dw.log(f"{prefix or 'GA '}layout {layout.sheet} {layout.scale_label}, {sheet_count} sheets")
    page, template = dw.create_page(doc, layout.sheet, prefix)
    checks = dw.fill_title_block(
        template, {**title_block, "scale": layout.scale_label, "sheet_number": f"1/{sheet_count}"}
    )

    pv = layout.views
    views = {
        name: dw.add_view(
            doc,
            page,
            prefix + VIEW_OBJECTS[name],
            sources,
            tuple(views_def[name]["direction"]),
            tuple(views_def[name]["x_direction"]),
            scale,
            pv[name].x,
            pv[name].y,
        )
        for name in ("front", "top", "side", "iso")
    }
    if not dw.wait_for_views(doc, list(views.values())):
        raise RuntimeError(f"TechDraw views of {page.Name} were not computed in time")
    dw.log(f"{page.Name}: views computed")

    for d in dims:
        placed = pv[d["view"]]
        extent = placed.height if d["kind"] == "DistanceX" else placed.width
        offset = d["side"] * (extent / 2 + DIM_FIRST + d["row"] * DIM_ROW)
        a, b = tuple(d["a"]), tuple(d["b"])
        checks.append(
            dw.add_distance(doc, page, views[d["view"]], d["name"], d["kind"], a, b, d["expected_mm"], offset)
        )

    panel = layout.side_panel
    symbol = doc.addObject("TechDraw::DrawViewSymbol", prefix + "PartsListAndNotes")
    symbol.Symbol = panel_svg
    page.addView(symbol)
    symbol.X, symbol.Y = (panel.x0 + panel.x1) / 2, (panel.y0 + panel.y1) / 2
    frame = lay.frame(layout.sheet)
    dw.add_text(doc, page, prefix + "StatusMark", [definition["status"]], (frame.x0 + frame.x1) / 2, frame.y1 - 7, 7.0)
    doc.recompute()

    checks += dw.view_checks(list(views.values()), layout.sheet, [lay.title_block(layout.sheet), panel])
    sheets = [{"page": page.Name, "sheet": layout.sheet, "views": []}]
    if cuts:
        more_sheets, more_checks = _cut_sheets(
            doc, prefix, sources, definition, title_block, layout, views, cuts, cut_scales, more
        )
        sheets += more_sheets
        checks += more_checks
    return {
        "page": page.Name,
        "sheet": layout.sheet,
        "scale": layout.scale_label,
        "projection": "first angle",
        "standard_profile": "ISO (EN ISO)",
        "notes": notes,
        "checks": checks,
        "sheets": sheets,
    }


def _cut_sheets(doc, prefix, sources, definition, title_block, layout, views, cuts, scales, more):
    """The sheets after the first with the sections and details (ADR-0016 D-5): a section is cut from its main view
    (the cutting line and letters appear there), a detail enlarges a circle of a main view or section around a model
    point. Each is labelled with its letter and scale. Details are added after the sections they are taken from are
    computed, because their anchor is a point projected into the computed base view."""
    total = 1 + len(more)
    sheets, pages, checks = [], [], []
    for n, sheet in enumerate(more, start=2):
        page, template = dw.create_page(doc, sheet.sheet, f"{prefix}S{n}_")
        fields = {**title_block, "scale": layout.scale_label, "sheet_number": f"{n}/{total}"}
        checks += [{**c, "id": f"sheet{n}.{c['id']}"} for c in dw.fill_title_block(template, fields)]
        fr = lay.frame(sheet.sheet)
        dw.add_text(doc, page, f"{prefix}S{n}_StatusMark", [definition["status"]], (fr.x0 + fr.x1) / 2, fr.y1 - 7, 7.0)
        pages.append(page)
        sheets.append({"page": page.Name, "sheet": sheet.sheet, "views": []})
    where = {i: (k, placed) for k, sheet in enumerate(more) for i, placed in sheet.views.items()}
    bases = dict(views)
    made = []
    for phase in ("section", "detail"):
        for i, (kind, c) in enumerate(cuts):
            if kind != phase:
                continue
            k, placed = where[i]
            page, letter, scale = pages[k], c["letter"], 1.0 / scales[i]
            if kind == "section":
                view = dw.add_section(
                    doc, page, f"{prefix}Section_{letter}", bases[c["view"]], sources, c, scale, placed.x, placed.y
                )
                label = f"SECTION {letter}-{letter}"
                bases[letter] = view
            else:
                view = dw.add_detail(
                    doc, page, f"{prefix}Detail_{letter}", bases[c["view"]], sources, c, scale, placed.x, placed.y
                )
                label = f"DETAIL {letter}"
            label_y = placed.y - placed.height / 2 - lay.LABEL_HEIGHT / 2 - 2
            dw.add_text(doc, page, f"{view.Name}_Label", [label, f"SCALE 1:{scales[i]}"], placed.x, label_y, 5.0)
            sheets[k]["views"].append(label)
            made.append((view, more[k].sheet, placed))
        if not dw.wait_for_views(doc, [v for v, _, _ in made]):
            raise RuntimeError(f"{phase} views of {prefix or 'the general arrangement'} were not computed in time")
        for view, _, placed in made:
            dw.centre_view(view, placed.x, placed.y)
        dw.log(f"{prefix or 'GA '}{phase}s computed")
    doc.recompute()
    for view, size, _ in made:
        checks += dw.view_checks([view], size, [lay.title_block(size)])
    return sheets, checks


def _sheet_files(number, sheets):
    """One PDF per sheet, merged by the platform into the drawing's PDF in sheet order."""
    stem = _pdf_name(number).removesuffix(".pdf")
    return [{**s, "pdf": f"{stem}.sheet{n}.pdf"} for n, s in enumerate(sheets, start=1)]


def _descendants(plan, assembly):
    """The sub-assembly and every sub-assembly nested in it, at any depth."""
    found = {assembly}
    grew = True
    while grew:
        more = {a["id"] for a in plan.get("assemblies", []) if a.get("parent") in found} - found
        found |= more
        grew = bool(more)
    return found


def _extents(parts):
    low, high = _bounds([p["obj"] for p in parts])
    return tuple(b - a for a, b in zip(low, high, strict=True))


def _bounds(objects):
    """Lowest and highest corner of the objects' exact bounding box (ADR-0001 finding 4)."""
    box = objects[0].Shape.optimalBoundingBox()
    for o in objects[1:]:
        box.add(o.Shape.optimalBoundingBox())
    return (box.XMin, box.YMin, box.ZMin), (box.XMax, box.YMax, box.ZMax)


def _kg(item, quantity):
    return f"{item['unit_mass_kg'] * quantity:.1f}"


def _pdf_name(number):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", number) + ".pdf"


def _signature(parts):
    """Geometry summary for repeatability comparison (F-6)."""
    data = []
    for pl in parts:
        s = pl["obj"].Shape
        bb = s.optimalBoundingBox()
        data.append(
            [
                pl["name"],
                _r3(s.Volume),
                _r3(s.Area),
                [_r3(x) for x in (bb.XMin, bb.YMin, bb.ZMin, bb.XMax, bb.YMax, bb.ZMax)],
            ]
        )
    return {"plates": data, "sha256": hashlib.sha256(repr(data).encode()).hexdigest()}


def _r3(x):
    """Rounded to 0.001; -0.0 becomes 0.0 so that the signature does not depend on the sign of zero."""
    return round(x, 3) + 0.0
