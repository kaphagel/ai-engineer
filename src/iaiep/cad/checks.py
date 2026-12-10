"""General checks of a CAD worker run against its plan and EKM record (ADR-0007 step 3, ADR-0008; v4 §11.1).

Equipment-independent; used by ``iaiep-build`` and by domain pipelines (for example the hopper):

- Model against plan: the worker built what the plan says (every part present, plate flat sizes and areas,
  bounding boxes and volumes of members, other plates and bought-in items), valid solids, no interference,
  keep-out regions free.
- Outputs: BOM counts and masses against the plan, every flat-pattern DXF (closed outlines, openings, size), the
  PDF (status marking and every planned dimension) and the native model (parts visible, camera fitted).
- Design: every rule constraint, again on values measured on the model where given, with its approval state; values
  only assumed in the EKM record are reported as such; designations against the record's designation policy.
- Identity: every part's UUID is listed in the BOM and stored in the native model (ADR-0008).
- Sub-assemblies: the items group exactly the planned sub-assemblies by their parts and nested sub-assemblies, with
  the right quantities and masses, and every other part is listed loose (ADR-0015).
- Drawings (ADR-0016 D-15, D-16): one general arrangement for the record and one drawing per sub-assembly item, every
  sub-assembly in exactly one drawing; each parts list shows the drawing numbers of its direct sub-assemblies; each
  page in the native model carries its own drawing number and those of its parts list; every PDF exists.

An export that reports success is not proof of a correct output (ADR-0001): the files themselves are opened.
"""

import ast
import html
import re
import zipfile
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from ezdxf.entities.polyline import Polyline
from ezdxf.filemanagement import readfile
from ezdxf.lldxf.const import DXFError
from pypdf import PdfReader

from iaiep.cad import plan_geometry as pg
from iaiep.cad.plan import BentPlate, BoughtIn, FoldedPlate, Plan, Plate, Profile, Tube
from iaiep.checks import CheckResult, CheckStatus
from iaiep.designation import Policy
from iaiep.ekm import design_basis
from iaiep.ekm.design_basis import DesignBasis
from iaiep.ekm.model import EkmRecord, Status
from iaiep.rules.engine import ConstraintResult, Evaluation, evaluate_rules, inputs
from iaiep.rules.model import Rule, RulePackage

LENGTH_TOL_MM = 0.05
RELATIVE_TOL = 1e-4  # volumes of exact solids
MASS_RELATIVE_TOL = 0.002  # plate masses: mitre slivers are not in the plan volume
FOLDED_RELATIVE_TOL = 0.002  # folded plates: the fold wedges overlap near a fan's apex, trims are slivers
OPENING_TOL_MM = 0.1  # openings: flat size measured on the model against the planned cut
DRAFT_STATUS = "DRAFT - NOT FOR FABRICATION"


def run_checks(plan: Plan, result: dict[str, Any], out_dir: Path) -> list[CheckResult]:
    if not result.get("ok"):
        return [_check("worker.ran", False, f"worker failed: {result.get('error')}", "worker")]
    checks = [_check("worker.ran", True, "worker completed", "worker")]
    checks += model_checks(plan, result["measurements"], result.get("geometry_signature", {}).get("plates", []))
    checks += bom_checks(plan, result["bom"])
    checks += assembly_checks(plan, result["bom"], result["assemblies"])
    checks += dxf_checks(plan, result["bom"], result["flat_patterns"], out_dir)
    if not result.get("drawings_made", True):
        checks.append(
            CheckResult(
                id="drawings",
                status=CheckStatus.NOT_RUN,
                detail="built without drawings (iaiep-build --drawings): no drawing, PDF or register checks",
                source="worker",
            )
        )
        return checks + native_checks(plan, out_dir / result["files"]["model"])
    checks += [
        CheckResult(id=f"worker.{c['id']}", status=CheckStatus(c["status"]), detail=c["detail"], source="worker")
        for c in result["drawing"]["checks"]
    ]
    drawings = result.get("drawings", [])
    checks += register_checks(plan, result["assemblies"], drawings, out_dir)
    main_scale = drawings[0].get("scale") if drawings else None
    checks += pdf_checks(plan, [(out_dir / d["pdf"], len(d.get("sheets", [])) or 1) for d in drawings], main_scale)
    children = expected_children(plan, result["assemblies"])
    pages = {d["page"]: (d["number"], children.get(_scope(d), set())) for d in drawings}
    pages |= {s["page"]: (d["number"], set()) for d in drawings for s in d.get("sheets", [])[1:]}
    checks += native_checks(plan, out_dir / result["files"]["model"], pages)
    return checks


# --- model against plan -------------------------------------------------------------------------------


def model_checks(plan: Plan, m: dict[str, Any], signature: Sequence[Sequence[Any]]) -> list[CheckResult]:
    src = "model vs plan"
    found = {
        name
        for key in ("panels", "bent_plates", "folded_plates", "profiles", "fittings", "bought_in")
        for name in m.get(key, {})
    }
    planned = {p.name for p in plan.parts}
    checks = [
        _check("model.solids_valid", m["solids_valid"], "all solids valid" if m["solids_valid"] else "invalid", src),
        _check(
            "model.no_interference",
            not m["interferences"],
            f"interferences: {m['interferences'][:6]}" if m["interferences"] else "no part overlaps another",
            src,
        ),
        _check(
            "model.keep_out_free",
            not m["inside_hopper"],
            f"parts in keep-out regions: {m['inside_hopper'][:6]}"
            if m["inside_hopper"]
            else f"keep-out regions free ({', '.join(r.id for r in plan.regions) or 'none'})",
            src,
        ),
        _check(
            "model.part_set",
            found == planned,
            f"{len(found)} parts in the model, {len(planned)} in the plan"
            + (f"; differ: {sorted(found ^ planned)[:6]}" if found != planned else ""),
            src,
        ),
    ]
    measured = {row[0]: row for row in signature}  # name, volume, area, bounding box
    mitred = {c.target for c in plan.cuts if c.point is not None}

    plates = [p for p in plan.parts if isinstance(p, Plate) and p.flat_pattern]
    wrong, worst = [], 0.0
    for p in plates:
        got = m["panels"].get(p.name)
        if got is None:
            continue
        contour = pg.flat_contour(p.outline, p.extrude)
        w, h = pg.flat_size(contour)
        deviation = max(abs(got["flat_size_mm"][0] - w), abs(got["flat_size_mm"][1] - h))
        area_ok = abs(got["flat_area_m2"] - pg.polygon_area(contour) / 1e6) <= 1e-5
        if p.name not in mitred and p.name in measured:
            deviation = max(deviation, _box_deviation(measured[p.name][3], pg.box(p)))
        worst = max(worst, deviation)
        if deviation > LENGTH_TOL_MM or not area_ok:
            wrong.append(f"{p.name}: flat {got['flat_size_mm']}, plan {w:.2f} x {h:.2f}")
    if plates:
        detail = f"{len(plates)} plates: flat size, area and position as planned; largest difference {worst:.3f} mm"
        checks.append(_check("model.plates", not wrong, detail + (f"; wrong: {wrong[:4]}" if wrong else ""), src))

    checks += _opening_checks(plan, m.get("openings", {}))

    others = [q for q in plan.parts if not (isinstance(q, Plate) and q.flat_pattern)]
    for role in dict.fromkeys(q.role for q in others):
        group = [q for q in others if q.role == role]
        wrong, worst = [], 0.0
        for q in group:
            row = measured.get(q.name)
            if row is None:
                continue
            # A part trimmed by a plane (mitre, a flush trim) is smaller than its planned box there.
            deviation = 0.0 if q.name in mitred else _box_deviation(row[3], pg.box(q))
            expected = pg.volume(q, plan.cuts)
            tol = FOLDED_RELATIVE_TOL if isinstance(q, FoldedPlate) else RELATIVE_TOL
            volume_ok = abs(row[1] - expected) <= max(tol * expected, 1.0)
            worst = max(worst, deviation)
            if deviation > LENGTH_TOL_MM or not volume_ok:
                wrong.append(f"{q.name}: box off by {deviation:.2f} mm, volume {row[1]:.0f} (plan {expected:.0f})")
        label = role.replace("_", " ")
        detail = f"{len(group)} {label} parts: position, size and volume as planned; largest difference {worst:.3f} mm"
        checks.append(
            _check(f"model.{_slug(role)}", not wrong, detail + (f"; wrong: {wrong[:4]}" if wrong else ""), src)
        )
    checks += _instrument_protection_checks(plan)
    return checks


def _instrument_protection_checks(plan: Plan) -> list[CheckResult]:
    """An instrument rod that is data in the nozzle item must have a shield in the same vessel zone."""
    rods = [p for p in plan.parts if isinstance(p, Tube) and p.role == "instrument rod"]
    if not rods:
        return []
    shields = [p for p in plan.parts if isinstance(p, Plate) and p.role == "shield plate"]
    wrong = [rod.name for rod in rods if not any(shield.zone == rod.zone for shield in shields)]
    ok = not wrong
    detail = (
        f"{len(rods)} instrument rods have a protective shield in the same zone"
        if ok
        else f"instrument rods without a protective shield: {wrong}"
    )
    return [_check("model.instrument_rod_protected", ok, detail, "model vs plan")]


def _opening_checks(plan: Plan, measured: dict[str, list[dict[str, Any]]]) -> list[CheckResult]:
    """Every prism cut (opening) of a flat-pattern plate is in the model with the planned size: the cut's outline
    is carried along its direction onto the plate's outline face and measured in the flat-pattern axes."""
    plates = {p.name: p for p in plan.parts if isinstance(p, Plate) and p.flat_pattern}
    cuts = [c for c in plan.cuts if c.outline is not None and c.extrude is not None and c.target in plates]
    if not cuts and not measured:
        return []
    wrong = []
    for c in cuts:
        plate = plates[c.target]
        assert c.outline is not None and c.extrude is not None
        n = pg.face_axes(plate.extrude)
        normal = _unit3(plate.extrude)
        plane = _dot3(normal, plate.outline[0])
        on_face = [
            _add3(p, _scale3(c.extrude, (plane - _dot3(normal, p)) / _dot3(normal, c.extrude))) for p in c.outline
        ]
        us, vs = [_dot3(p, n[0]) for p in on_face], [_dot3(p, n[1]) for p in on_face]
        size = (max(us) - min(us), max(vs) - min(vs))
        found = [o["size_mm"] for o in measured.get(c.target, [])]
        if not any(abs(f[0] - size[0]) <= OPENING_TOL_MM and abs(f[1] - size[1]) <= OPENING_TOL_MM for f in found):
            wrong.append(f"{c.target}: planned {size[0]:.1f} x {size[1]:.1f}, model {found}")
    count = sum(len(v) for v in measured.values())
    ok = not wrong and count == len(cuts)
    detail = f"{len(cuts)} openings planned, {count} in the model" + (f"; wrong: {wrong[:4]}" if wrong else "")
    return [_check("model.openings", ok, detail, "model vs plan")]


def _dot3(a: Sequence[float], b: Sequence[float]) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _add3(a: Sequence[float], b: Sequence[float]) -> tuple[float, float, float]:
    return a[0] + b[0], a[1] + b[1], a[2] + b[2]


def _scale3(a: Sequence[float], k: float) -> tuple[float, float, float]:
    return a[0] * k, a[1] * k, a[2] * k


def _unit3(a: Sequence[float]) -> tuple[float, float, float]:
    n = _dot3(a, a) ** 0.5
    return a[0] / n, a[1] / n, a[2] / n


def _box_deviation(a: Sequence[float], b: pg.Box) -> float:
    return max(abs(x - y) for x, y in zip(a, b, strict=True))


# --- outputs --------------------------------------------------------------------------------------------


def bom_checks(plan: Plan, bom: list[dict[str, Any]]) -> list[CheckResult]:
    src = "bom vs plan"
    groups: dict[str, tuple[list[Any], list[dict[str, Any]]]] = {
        "plates": (
            [
                p
                for p in plan.parts
                if (isinstance(p, Plate) and p.flat_pattern) or isinstance(p, BentPlate | FoldedPlate)
            ],
            [i for i in bom if i["kind"] == "plate"],
        ),
        "members": (
            [p for p in plan.parts if isinstance(p, Profile | Tube)],
            [i for i in bom if i["kind"] not in ("plate", "fitting", "bought_in")],
        ),
        "fittings": (
            [p for p in plan.parts if isinstance(p, Plate) and not p.flat_pattern],
            [i for i in bom if i["kind"] == "fitting"],
        ),
        "bought_in": ([p for p in plan.parts if isinstance(p, BoughtIn)], [i for i in bom if i["kind"] == "bought_in"]),
    }
    listed = [u for i in bom for u in i.get("part_uuids", [])]
    planned = [str(p.uuid) for p in plan.parts]
    missing = sorted(set(planned) - set(listed))
    ok = sorted(listed) == sorted(planned)
    detail = f"all {len(planned)} part UUIDs listed once" if ok else f"{len(missing)} missing; listed {len(listed)}"
    checks = [_check("bom.identities", ok, detail, src)]
    for name, (parts, items) in groups.items():
        if not parts and not items:
            continue
        count = sum(i["quantity"] for i in items)
        mass = sum(i["total_mass_kg"] for i in items)
        expected = sum(pg.mass_kg(p, plan.cuts) for p in parts)
        label = name.replace("_", "-")
        checks.append(
            _check(f"bom.{name}_count", count == len(parts), f"{count} {label} in the BOM, {len(parts)} planned", src)
        )
        checks.append(
            _check(
                f"bom.{name}_mass",
                abs(mass - expected) <= max(MASS_RELATIVE_TOL * expected, 0.1),
                f"BOM {mass:.1f} kg, plan {expected:.1f} kg",
                src,
            )
        )
    return checks


def assembly_checks(plan: Plan, bom: list[dict[str, Any]], listed: dict[str, Any]) -> list[CheckResult]:
    """Recomputes the grouping from the plan and the part marks of the BOM, independent of the worker's grouping:
    sub-assemblies are identical when their direct parts and, recursively, their nested sub-assemblies are."""
    src = "sub-assemblies vs plan"
    mark = {n: i["mark"] for i in bom for n in i.get("parts") or i["panels"]}
    unit = {i["mark"]: i["unit_mass_kg"] for i in bom}
    direct = {a.id: Counter(mark[p.name] for p in plan.parts if p.assembly == a.id) for a in plan.assemblies}
    parent = {a.id: a.parent for a in plan.assemblies}
    children = {a: [c for c, p in parent.items() if p == a] for a in parent}

    def key(a: str) -> tuple[Any, ...]:
        nested = Counter(key(c) for c in children[a])
        return tuple(sorted(direct[a].items())), tuple(sorted(nested.items(), key=repr))

    def mass(a: str) -> float:
        return float(sum(unit[m] * q for m, q in direct[a].items()) + sum(mass(c) for c in children[a]))

    item_of = {a: item["mark"] for item in listed["items"] for a in item["assemblies"]}
    problems = []
    seen = [a for item in listed["items"] for a in item["assemblies"]]
    if sorted(seen) != sorted(direct):
        problems.append(f"listed {sorted(seen)}, planned {sorted(direct)}")
    masses_ok = True
    for item in listed["items"]:
        parts = Counter({p["mark"]: p["quantity"] for p in item["parts"]})
        nested = Counter({c["mark"]: c["quantity"] for c in item.get("children", [])})
        for a in item["assemblies"]:
            if direct.get(a) != parts:
                problems.append(f"{item['mark']}: {a} has other parts")
            if Counter(item_of.get(c) for c in children.get(a, [])) != nested:
                problems.append(f"{item['mark']}: {a} has other sub-assemblies")
            masses_ok &= a in direct and abs(mass(a) - item["unit_mass_kg"]) <= 0.05
        if item["quantity"] != len(item["assemblies"]):
            problems.append(f"{item['mark']}: quantity {item['quantity']} for {len(item['assemblies'])}")
        top = sum(1 for a in item["assemblies"] if parent.get(a) is None)
        if item.get("top_level_quantity", item["quantity"]) != top:
            problems.append(
                f"{item['mark']}: {item.get('top_level_quantity')} on the general arrangement, {top} planned"
            )
        masses_ok &= abs(item["unit_mass_kg"] * item["quantity"] - item["total_mass_kg"]) <= 0.1
    groups = {key(a) for a in direct}
    if len(groups) != len(listed["items"]):
        problems.append(f"{len(listed['items'])} items for {len(groups)} different sub-assemblies")
    loose = Counter(mark[p.name] for p in plan.parts if p.assembly is None)
    if Counter({x["mark"]: x["quantity"] for x in listed["loose"]}) != loose:
        problems.append(f"loose parts listed {listed['loose']}, planned {dict(loose)}")
    total = sum(mass(a) for a, p in parent.items() if p is None) + sum(x["total_mass_kg"] for x in listed["loose"])
    bom_total = sum(i["total_mass_kg"] for i in bom)
    nested_count = sum(1 for p in parent.values() if p is not None)
    return [
        _check(
            "bom.assemblies",
            not problems,
            "; ".join(problems)
            or f"{len(direct)} sub-assemblies ({nested_count} nested) in {len(groups)} items, "
            f"{sum(loose.values())} parts loose",
            src,
        ),
        _check(
            "bom.assemblies_mass",
            masses_ok and abs(total - bom_total) <= max(MASS_RELATIVE_TOL * bom_total, 0.1),
            f"general arrangement {total:.1f} kg, BOM {bom_total:.1f} kg"
            + ("" if masses_ok else "; item masses differ"),
            src,
        ),
    ]


def expected_children(plan: Plan, listed: dict[str, Any]) -> dict[str | None, set[str]]:
    """The drawing numbers each scope's parts list must show (its direct sub-assemblies), by scope: ``None`` for the
    record (general arrangement), else the sub-assembly ID."""
    number = {a: item["drawing_number"] for item in listed["items"] for a in item["assemblies"]}
    out: dict[str | None, set[str]] = {None: set(), **{a.id: set() for a in plan.assemblies}}
    for a in plan.assemblies:
        out.setdefault(a.parent, set()).add(number.get(a.id, f"? ({a.id})"))
    return out


def register_checks(
    plan: Plan, listed: dict[str, Any], drawings: list[dict[str, Any]], out_dir: Path
) -> list[CheckResult]:
    """One general arrangement for the record and one drawing per sub-assembly item, every sub-assembly in exactly
    one drawing, unique numbers, every PDF present (ADR-0016 D-15, D-16); each drawing's parts list shows the drawing
    numbers of its scope's direct sub-assemblies, recomputed from the plan. A sub-assembly with its own drawing
    number (a subsystem in a system's arrangement, ADR-0022) is drawn elsewhere, with everything nested in it: it is
    in none of these drawings."""
    src = "drawings vs plan"
    problems = []
    ga = [d for d in drawings if d["scope"] == "record"]
    planned_number = plan.drawing.title_block.get("drawing_number")
    if len(ga) != 1 or ga[0]["number"] != planned_number:
        problems.append(f"general arrangement {[d['number'] for d in ga]}, planned {planned_number}")
    numbers = [d["number"] for d in drawings]
    if len(numbers) != len(set(numbers)):
        problems.append("drawing numbers are not unique")
    covered = Counter(a for d in drawings if d["scope"] != "record" for a in d["assemblies"])
    elsewhere = drawn_elsewhere(plan)
    problems += [
        f"{a.id} is in {covered[a.id]} drawings"
        for a in plan.assemblies
        if covered[a.id] != (0 if a.id in elsewhere else 1)
    ]
    item_number = {a: item["drawing_number"] for item in listed["items"] for a in item["assemblies"]}
    for d in drawings:
        if d["scope"] != "record" and (
            d["scope"] not in d["assemblies"] or any(item_number.get(a) != d["number"] for a in d["assemblies"])
        ):
            problems.append(f"{d['number']}: scope {d['scope']} does not match its sub-assembly item")
    problems += [f"{d['pdf']} missing" for d in drawings if not (out_dir / d["pdf"]).is_file()]
    children = expected_children(plan, listed)
    known = set(numbers) | {a.drawing_number for a in plan.assemblies if a.drawing_number}
    wrong = []
    for d in drawings:
        shown = {n for n in d["parts_list"] if n in known or n.startswith("? (")}
        want = children.get(_scope(d), set())
        if shown != want:
            wrong.append(f"{d['number']}: shows {sorted(shown)}, direct sub-assemblies {sorted(want)}")
    nested = sum(1 for a in plan.assemblies if a.parent is not None)
    return [
        _check(
            "drawing.register",
            bool(drawings) and not problems,
            "; ".join(problems)
            or f"{len(drawings)} drawings: 1 general arrangement, {len(drawings) - 1} sub-assembly drawings covering "
            f"{len(plan.assemblies) - len(elsewhere)} sub-assemblies once each"
            + (f"; {len(elsewhere)} drawn elsewhere" if elsewhere else ""),
            src,
        ),
        _check(
            "drawing.parts_lists",
            bool(drawings) and not wrong,
            "; ".join(wrong) or f"every parts list shows its direct sub-assemblies ({nested} nested)",
            src,
        ),
    ]


def drawn_elsewhere(plan: Plan) -> set[str]:
    """Sub-assemblies with their own drawing number, and everything nested in them."""
    parent = {a.id: a.parent for a in plan.assemblies}
    own = {a.id for a in plan.assemblies if a.drawing_number}
    found = set()
    for a in parent:
        p: str | None = a
        while p is not None and p not in own:
            p = parent.get(p)
        if p is not None:
            found.add(a)
    return found


def _scope(drawing: Mapping[str, Any]) -> str | None:
    return None if drawing["scope"] == "record" else str(drawing["scope"])


def dxf_checks(
    plan: Plan, bom: list[dict[str, Any]], patterns: list[dict[str, Any]], out_dir: Path
) -> list[CheckResult]:
    """Each flat-pattern DXF has closed outlines only: the plate contour, of the BOM size, and one per opening. A bent
    plate's DXF has one circle per hole and one bend line per bend, and its size is the developed size the platform
    calculates itself (ADR-0017)."""
    openings: dict[str, int] = {}
    for c in plan.cuts:
        if c.outline is not None:
            openings[c.target] = openings.get(c.target, 0) + 1
    bent = {p.name: p for p in plan.parts if isinstance(p, BentPlate)}
    folded = {p.name: p for p in plan.parts if isinstance(p, FoldedPlate)}
    items = {i["mark"]: i for i in bom if i["kind"] == "plate"}
    checks = []
    for pattern in patterns:
        item = items[pattern["mark"]]
        check_id = f"dxf.{pattern['mark']}"
        try:
            doc = readfile(out_dir / pattern["file"])
        except (OSError, DXFError) as exc:
            checks.append(_check(check_id, False, f"cannot read {pattern['file']}: {exc}", "dxf"))
            continue
        space = doc.modelspace()
        outlines = [e for e in space.query("POLYLINE") if isinstance(e, Polyline) and e.dxf.layer == "CUT"]
        circles = [e for e in space.query("CIRCLE") if e.dxf.layer == "CUT"]
        bends = [e for e in space.query("LINE") if e.dxf.layer == "BEND"]
        folds = [folded[n] for n in item["panels"] if n in folded]
        if folds:
            checks.append(_folded_dxf_check(check_id, pattern["file"], item, folds, outlines, circles, bends))
            continue
        parts = [bent[n] for n in item["panels"] if n in bent]
        holes = {openings.get(panel, 0) for panel in item["panels"]}
        if len(holes) != 1 or (parts and len(parts) != len(item["panels"])):
            checks.append(_check(check_id, False, f"plates of {pattern['mark']} have different openings", "dxf"))
            continue
        want = 1 + holes.pop()
        want_circles = {sum(h.diameter_mm is not None for h in p.holes) for p in parts} or {0}
        slots = {sum(h.size_mm is not None for h in p.holes) for p in parts} or {0}
        if len(slots) != 1:
            checks.append(_check(check_id, False, f"plates of {pattern['mark']} differ in slots", "dxf"))
            continue
        want += slots.pop()
        want_bends = {len(p.bends_deg) for p in parts} or {0}
        if len(want_circles) != 1 or len(want_bends) != 1:
            checks.append(_check(check_id, False, f"plates of {pattern['mark']} differ in holes or bends", "dxf"))
            continue
        n_circles, n_bends = want_circles.pop(), want_bends.pop()
        if len(outlines) != want or not all(o.is_closed for o in outlines):
            checks.append(_check(check_id, False, f"expected {want} closed CUT outlines, found {len(outlines)}", "dxf"))
            continue
        if len(circles) != n_circles or len(bends) != n_bends:
            detail = f"expected {n_circles} holes and {n_bends} bend lines, found {len(circles)} and {len(bends)}"
            checks.append(_check(check_id, False, detail, "dxf"))
            continue
        sizes = []
        for o in outlines:
            xs, ys = [v.dxf.location.x for v in o.vertices], [v.dxf.location.y for v in o.vertices]
            sizes.append((max(xs) - min(xs), max(ys) - min(ys)))
        w, h = max(sizes, key=lambda s: s[0] * s[1])
        ew, eh = item["flat_size_mm"]
        ok = abs(w - ew) <= 0.1 and abs(h - eh) <= 0.1
        if parts:
            pw, ph = pg.developed_size(parts[0])
            ok &= abs(w - pw) <= 0.1 and abs(h - ph) <= 0.1
        detail = f"{pattern['file']}: {w:.1f} x {h:.1f} mm (BOM {ew} x {eh})" + (
            f", {want - 1} openings or slots" if want > 1 else ""
        )
        if parts:
            detail += f", {n_circles} holes, {n_bends} bend lines"
            if n_bends:
                detail += f", developed with K = {parts[0].k_factor:g}"
        checks.append(_check(check_id, ok, detail, "dxf"))
    return checks


def _folded_dxf_check(
    check_id: str,
    file: str,
    item: dict[str, Any],
    parts: list[FoldedPlate],
    outlines: list[Any],
    circles: list[Any],
    bends: list[Any],
) -> CheckResult:
    """A folded plate's DXF: one closed outline of the size of the flat pattern the platform unfolded, no holes, and
    one fold line per fold (ADR-0023)."""
    if len(parts) != len(item["panels"]) or len({len(p.fold_lines) for p in parts}) != 1:
        return _check(check_id, False, "plates of one item differ in kind or folds", "dxf")
    if len(outlines) != 1 or not outlines[0].is_closed or circles:
        return _check(check_id, False, f"expected 1 closed CUT outline and no holes, found {len(outlines)}", "dxf")
    xs = [v.dxf.location.x for v in outlines[0].vertices]
    ys = [v.dxf.location.y for v in outlines[0].vertices]
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    pw, ph = pg.flat_size(parts[0].flat_outline)
    ok = abs(w - pw) <= 0.1 and abs(h - ph) <= 0.1 and len(bends) == len(parts[0].fold_lines)
    detail = f"{file}: {w:.1f} x {h:.1f} mm (unfolded {pw:.1f} x {ph:.1f}), {len(bends)} fold lines"
    return _check(check_id, ok, detail, "dxf")


def pdf_checks(plan: Plan, pdfs: Sequence[tuple[Path, int]], main_scale: str | None = None) -> list[CheckResult]:
    """Every PDF (with its number of sheets) has one page per sheet and carries the status marking on each; the first
    (the general arrangement) every planned dimension and the label and scale of every section and detail, as text
    (ADR-0016 D-4, D-5). A section without its own scale is drawn at ``main_scale`` (as "1:50")."""
    texts, pages = {}, {}
    for path, _ in pdfs:
        try:
            reader = PdfReader(path)
            pages[path.name] = [" ".join((page.extract_text() or "").split()) for page in reader.pages]
        except (OSError, ValueError) as exc:
            return [_check("pdf.readable", False, f"cannot read {path.name}: {exc}", "pdf")]
        texts[path.name] = " ".join(pages[path.name])
    if not texts:
        return [_check("pdf.readable", False, "no drawing PDF", "pdf")]
    unmarked = [
        f"{name} page {i}" for name, p in pages.items() for i, text in enumerate(p, 1) if DRAFT_STATUS not in text
    ]
    wrong_count = [
        f"{path.name}: {len(pages[path.name])} pages, {n} sheets" for path, n in pdfs if len(pages[path.name]) != n
    ]
    sheets = sum(n for _, n in pdfs)
    checks = [
        _check(
            "pdf.status_marking",
            not unmarked,
            f"missing on {unmarked}"
            if unmarked
            else f"'{DRAFT_STATUS}' on all {sheets} sheets of {len(texts)} drawings",
            "pdf",
        ),
        _check("pdf.sheets", not wrong_count, "; ".join(wrong_count) or "one page per sheet", "pdf"),
    ]
    ga = texts[pdfs[0][0].name]
    words = set(ga.split())
    missing = [f"{d.name} {d.expected_mm:.0f}" for d in plan.drawing.dimensions if f"{d.expected_mm:.0f}" not in words]
    if plan.drawing.dimensions:
        detail = f"missing: {missing}" if missing else f"all {len(plan.drawing.dimensions)} dimensions present"
        checks.append(_check("pdf.dimensions", not missing, detail, "pdf"))
    labels = [
        (f"SECTION {s.letter}-{s.letter}", f"1:{s.scale_denominator}" if s.scale_denominator else main_scale)
        for s in plan.drawing.sections
    ]
    labels += [(f"DETAIL {d.letter}", f"1:{d.scale_denominator}") for d in plan.drawing.details]
    if labels:
        absent = [label for label, scale in labels if f"{label} SCALE {scale}" not in ga]
        detail = f"missing: {absent}" if absent else f"all {len(labels)} sections and details labelled with their scale"
        checks.append(_check("pdf.views", not absent, detail, "pdf"))
    return checks


def native_checks(plan: Plan, path: Path, pages: Mapping[str, tuple[str, set[str]]] | None = None) -> list[CheckResult]:
    """The native model opens in FreeCAD showing every part (not hidden) with a fitted camera, and each drawing page
    (``pages``: page name to its drawing number and the drawing numbers its parts list must show) carries its number
    in the title block and those numbers in its parts list. (The PDF cannot show that: TechDraw exports the title
    block and the text of SVG symbols, such as the parts list, as outlines; ADR-0001 finding 17.) A build without
    drawings is saved from the GUI too (findings 12, 22), so the same checks apply without pages."""
    src = "native model"
    try:
        with zipfile.ZipFile(path) as fcstd:
            document = fcstd.read("Document.xml").decode("utf-8")
            gui = fcstd.read("GuiDocument.xml").decode("utf-8")
    except (OSError, KeyError, zipfile.BadZipFile) as exc:
        return [_check("native.gui_document", False, f"{path.name} has no readable GUI document: {exc}", src)]
    stored = set(re.findall(r'name="IaiepUuid"[^>]*>\s*<String value="([0-9a-f-]+)"', document))
    unstored = [p.name for p in plan.parts if str(p.uuid) not in stored]
    identities = _check(
        "native.identities",
        not unstored,
        f"no UUID stored: {unstored[:6]}" if unstored else f"all {len(plan.parts)} part UUIDs stored",
        src,
    )
    hidden = []
    for part in plan.parts:
        start = gui.find(f'<ViewProvider name="{part.name.replace("-", "_")}"')
        block = gui[start : gui.find("</ViewProvider>", start)] if start >= 0 else ""
        if not re.search(r'name="Visibility"[^>]*>\s*<Bool value="true"', block):
            hidden.append(part.name)
    camera = re.search(r"height ([0-9.]+)", gui)
    fitted = camera is not None and float(camera.group(1)) > 100.0
    wrong = []
    for page, (number, listed) in (pages or {}).items():
        prefix = page.removesuffix("Drawing")
        template = _object_data(document, prefix + "Template")
        if f'<Item key="drawing_number" value="{html.escape(number)}"/>' not in template:
            wrong.append(f"{page}: title block is not {number}")
        parts_list = html.unescape(_object_data(document, prefix + "PartsListAndNotes"))
        absent = sorted(n for n in listed if f">{n}<" not in parts_list)
        if absent:
            wrong.append(f"{page}: parts list lacks {absent}")
    numbers = [
        _check(
            "native.drawing_pages",
            not wrong,
            "; ".join(wrong) or f"{len(pages or {})} pages with their drawing numbers and parts lists",
            src,
        )
    ]
    return [
        *(numbers if pages else []),
        _check("native.parts_visible", not hidden, f"hidden: {hidden[:6]}" if hidden else "all parts visible", src),
        _check("native.camera_fitted", fitted, f"camera height {camera.group(1) if camera else '?'} mm", src),
        identities,
    ]


def _object_data(document: str, name: str) -> str:
    """The stored properties of the object ``name`` in Document.xml (empty if absent)."""
    start = document.find(f'<Object name="{name}">')
    return document[start : document.find("</Object>", start)] if start >= 0 else ""


# --- design -----------------------------------------------------------------------------------------------


def rule_checks(
    ekm: EkmRecord,
    evaluation: Evaluation,
    packages: Mapping[str, RulePackage],
    measured: Mapping[str, float] | None = None,
) -> list[CheckResult]:
    """Every constraint of the EKM's rule packages; with ``measured`` values (named like the EKM parameters they
    replace), the constraints that use them are evaluated again on the measured values. A pass is reported as
    unapproved when the rule is not approved or one of its inputs is only assumed."""
    used = [packages[p] for p in ekm.rule_packages]
    checks = [_constraint(c, ekm, used, "rule", "") for c in evaluation.constraints]
    if measured:
        again = evaluate_rules(used, {**ekm.values(), **measured}, ekm.functions())
        for c in again.constraints:
            rule = _rule(used, c.rule)
            if rule is not None and inputs(rule) & set(measured):
                checks.append(_constraint(c, ekm, used, "rule (measured)", ".measured"))
    checks.append(assumed_values(ekm))
    checks.append(structural_sizing(ekm))
    return checks


def assumed_values(ekm: EkmRecord) -> CheckResult:
    assumed = sorted(n for n, p in ekm.parameters.items() if p.status is Status.ASSUMED)
    if not assumed:
        return CheckResult(id="design.assumed_values", status=CheckStatus.PASS, detail="none", source="EKM record")
    detail = "; ".join(f"{n} ({ekm.parameters[n].source})" for n in assumed) + " - NOT ESTABLISHED"
    return CheckResult(
        id="design.assumed_values",
        status=CheckStatus.PASS,
        detail=detail,
        source="EKM record",
        criterion_approved=False,
    )


def structural_sizing(ekm: EkmRecord) -> CheckResult:
    """Structural inputs are geometry until an approved strength-sizing rule produces them.

    This check is deliberately platform-wide and does not infer that a thickness or profile is adequate. It keeps
    build reports honest until pressure, temperature, load cases and code/safety factors exist.
    """
    del ekm
    detail = (
        "NOT SIZED: plate thicknesses, rolled profiles, stiffeners and support/bracing selections are inputs; "
        "there is no strength-sizing rule."
    )
    return CheckResult(
        id="design.structural_sizing",
        status=CheckStatus.NOT_RUN,
        detail=detail,
        source="E-02/E-03 engineering owner; no approved strength-sizing rules",
    )


def designation_check(ekm: EkmRecord, policies: Mapping[str, Policy]) -> CheckResult:
    """The record's designations use the codes of its designation policy; a draft policy is never a plain pass."""
    src = "designation policy"
    found = ekm.all_designations()
    if not found:
        return CheckResult(id="design.designations", status=CheckStatus.PASS, detail="no designations", source=src)
    policy = policies.get(ekm.designation_policy or "")
    if policy is None:
        detail = f"policy {ekm.designation_policy!r} not found" if ekm.designation_policy else "no policy named"
        return _check("design.designations", False, detail, src)
    errors = [e for _, aspect, d in found for e in policy.errors(aspect, d)]
    if errors:
        return _check("design.designations", False, "; ".join(errors[:6]), src)
    detail = f"{len(found)} designations use the codes of {policy.id}"
    if policy.status == "draft":
        return CheckResult(
            id="design.designations",
            status=CheckStatus.PASS,
            detail=f"{detail} (DRAFT policy, placeholder codes, E-06 open)",
            source=src,
            criterion_approved=False,
        )
    return CheckResult(
        id="design.designations", status=CheckStatus.PASS, detail=detail, source=src, criterion_approved=True
    )


def _constraint(
    c: ConstraintResult, ekm: EkmRecord, packages: list[RulePackage], source: str, suffix: str
) -> CheckResult:
    rule = _rule(packages, c.rule)
    assumed = sorted(
        n
        for n in (inputs(rule) if rule else set())
        if n in ekm.parameters and ekm.parameters[n].status is Status.ASSUMED
    )
    detail = c.detail
    if not c.approved:
        detail += f"; rule NOT APPROVED (source: {c.source})"
    if assumed:
        detail += f"; inputs only assumed: {', '.join(assumed)}"
    status = CheckStatus.PASS if c.passed else CheckStatus.FAIL
    return CheckResult(
        id=f"rule.{c.rule}{suffix}",
        status=status,
        detail=detail,
        source=source,
        criterion_approved=c.approved and not assumed,
    )


def _rule(packages: list[RulePackage], ref: str) -> Rule | None:
    for package in packages:
        for rule in package.rules:
            if rule.ref == ref:
                return rule
    return None


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def _check(check_id: str, ok: bool, detail: str, source: str) -> CheckResult:
    return CheckResult(id=check_id, status=CheckStatus.PASS if ok else CheckStatus.FAIL, detail=detail, source=source)


def selection_checks(ekm: EkmRecord, bases: Mapping[str, DesignBasis]) -> list[CheckResult]:
    """Each catalogue selection of the record (ADR-0031): its values must be one row of the table."""
    checks = []
    for s in ekm.selections:
        check_id = f"design.selection.{s.table}"
        try:
            columns, rows, specified = design_basis.table(bases, ekm, s.table)
        except ValueError as exc:
            checks.append(_check(check_id, False, str(exc), "design basis"))
            continue
        unknown = [c for c in s.columns.values() if c not in columns]
        missing = [p for p in s.columns if p not in ekm.parameters or ekm.parameters[p].value is None]
        if unknown or missing:
            detail = "; ".join([*(f"no column {c}" for c in unknown), *(f"no value {p}" for p in missing)])
            checks.append(_check(check_id, False, detail, "design basis"))
            continue
        values = {c: ekm.parameters[p].value for p, c in s.columns.items()}
        shown = ", ".join(f"{p} = {ekm.parameters[p].value}" for p in s.columns)
        row = design_basis.matching_row(columns, rows, values)
        detail = f"{shown}: {'a row' if row else 'NOT a row'} of {s.table}"
        status = CheckStatus.PASS if row is not None else CheckStatus.FAIL
        source = f"design basis table {s.table}"
        checks.append(
            CheckResult(id=check_id, status=status, detail=detail, source=source, criterion_approved=specified)
        )
    return checks


# Construction bookkeeping that may be written as a number in element arguments (ADR-0032): frame axes, a wall edge
# or bent-plate leg index. Reference positions may be zero (the frame's origin, a centred row, no inner radius).
BOOKKEEPING = frozenset({"x_axis", "y_axis", "direction", "normal", "edge", "leg"})
ZERO_ALLOWED = frozenset({"origin", "at", "across_mm", "inner_radius_mm"})
EXPRESSION_CONSTANTS = frozenset({0, 1, 2, 0.5})  # halving, doubling, counting; list indices are always allowed


def hidden_values(ekm: EkmRecord) -> list[str]:
    """Design values written as numbers in element arguments, component placements or inside expressions, where
    a named parameter belongs (``element:path = value``). Empty when every design value has a name."""
    found: list[str] = []
    for e in ekm.elements:
        found += [f"{e.id}:{p}" for p in _literals(e.args, "")]
    for c in ekm.components:
        placement = {k: v for k, v in c.placement.model_dump().items() if k not in ("element", "part", "face")}
        found += [f"{c.id}:placement.{p}" for p in _literals(placement, "")]
    return found


def hidden_values_check(ekm: EkmRecord) -> CheckResult:
    """ADR-0032: a design value without a name cannot be traced, changed by a change request or overridden by a
    company value, so the record fails until it is named."""
    found = hidden_values(ekm)
    detail = "every design value is a named parameter" if not found else "; ".join(found[:8])
    if len(found) > 8:
        detail += f"; and {len(found) - 8} more"
    status = CheckStatus.PASS if not found else CheckStatus.FAIL
    return CheckResult(id="design.hidden_values", status=status, detail=detail, source="EKM record")


def _literals(value: Any, path: str) -> list[str]:
    key = path.rsplit(".", 1)[-1]
    if isinstance(value, dict):
        return [p for k, v in value.items() for p in _literals(v, f"{path}.{k}" if path else k)]
    if isinstance(value, list):
        if value and all(_number(v) for v in value):
            return [] if _allowed(key, value) else [f"{path} = {value}"]
        return [p for v in value for p in _literals(v, path)]
    if _number(value):
        return [] if _allowed(key, [value]) else [f"{path} = {value}"]
    if isinstance(value, str) and value.startswith("="):
        return [f"{path}: {c} in {value}" for c in _expression_constants(value[1:])]
    return []


def _allowed(key: str, values: list[Any]) -> bool:
    return key in BOOKKEEPING or (key in ZERO_ALLOWED and all(v == 0 for v in values))


def _expression_constants(expression: str) -> list[float]:
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError:
        return []
    indices = {id(n) for s in ast.walk(tree) if isinstance(s, ast.Subscript) for n in ast.walk(s.slice)}
    found: list[float] = []
    for n in ast.walk(tree):
        number = isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool)
        if number and id(n) not in indices and n.value not in EXPRESSION_CONSTANTS:  # type: ignore[attr-defined]
            found.append(n.value)  # type: ignore[attr-defined]
    return found


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)
