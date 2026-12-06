"""TechDraw helpers shared by templates: sheet, title block, views, dimensions and drawing checks.

Run in freecadcmd (no GUI). The PDF is exported separately by export_pdf.py in the GUI binary.

ADR-0001 findings applied here: views are computed in background threads and must be awaited
before export, and an export that reports success is not proof of a correct drawing, so the
drawing is checked explicitly.
"""

import math
import os
import sys
import time

import FreeCAD as App

from iaiep_worker import layout as lay


def log(message):
    """Progress log. The GUI binary redirects print() to its report view, so write to the real stderr."""
    sys.__stderr__.write(f"[iaiep-worker] {message}\n")
    sys.__stderr__.flush()


POINT_TOLERANCE = 0.5  # mm, model units
EXACT_TOLERANCE = 0.01  # a view vertex this close to the model point is the point itself
DIMENSION_TOLERANCE = 0.01  # mm

# Title block fields that must contain a value.
REQUIRED_TITLE_FIELDS = (
    "title",
    "drawing_number",
    "revision_index",
    "date_of_issue",
    "document_status",
    "document_type",
    "creator",
    "scale",
    "general_tolerances",
    "part_material",
    "sheet_number",
    "language_code",
)


# Characters that fit in a title block field of FreeCAD's ISO 5457 "advanced" templates at their text size (measured on
# the exported PDF); longer text runs into the next field.
FIELD_CHARACTERS = {"drawing_number": 22}


def template_path(sheet):
    return os.path.join(App.getResourceDir(), f"Mod/TechDraw/Templates/ISO/{sheet}_Landscape_ISO5457_advanced.svg")


def create_page(doc, sheet, prefix=""):
    """A drawing page named ``<prefix>Drawing`` (the general arrangement has no prefix)."""
    template = doc.addObject("TechDraw::DrawSVGTemplate", prefix + "Template")
    template.Template = template_path(sheet)
    page = doc.addObject("TechDraw::DrawPage", prefix + "Drawing")
    page.Template = template
    page.ProjectionType = "First angle"
    return page, template


def fill_title_block(template, fields):
    """Set every editable field explicitly. Returns check results."""
    defaults = dict(template.EditableTexts)
    texts = dict(defaults)
    unknown = sorted(set(fields) - set(defaults))
    texts.update({k: v for k, v in fields.items() if k in defaults})
    template.EditableTexts = texts
    filled = dict(template.EditableTexts)
    checks = [
        _check(
            "title_block.fields_known", not unknown, f"unknown fields: {unknown}" if unknown else "all fields known"
        ),
    ]
    unset = sorted(k for k in defaults if k not in fields)
    checks.append(_check("title_block.all_fields_set", not unset, f"not set: {unset}" if unset else "all fields set"))
    empty = sorted(k for k in REQUIRED_TITLE_FIELDS if not str(filled.get(k, "")).strip())
    checks.append(
        _check("title_block.required_filled", not empty, f"empty: {empty}" if empty else "all required filled")
    )
    mismatch = sorted(k for k, v in fields.items() if k in filled and filled[k] != v)
    checks.append(_check("title_block.matches_metadata", not mismatch, f"mismatch: {mismatch}" if mismatch else "ok"))
    long = sorted(f"{k} ({len(filled[k])} > {n})" for k, n in FIELD_CHARACTERS.items() if len(filled.get(k, "")) > n)
    checks.append(_check("title_block.fits", not long, f"too long: {long}" if long else "all fields fit"))
    return checks


def add_view(doc, page, name, sources, direction, x_direction, scale, x, y):
    view = doc.addObject("TechDraw::DrawViewPart", name)
    page.addView(view)
    view.Source = sources
    view.Direction = App.Vector(*direction)
    view.XDirection = App.Vector(*x_direction)
    view.ScaleType = "Custom"
    view.Scale = scale
    view.X, view.Y = x, y
    return view


def add_section(doc, page, name, base, sources, section, scale, x, y):
    """Section view cut from ``base`` (ADR-0016 D-5). The plane's normal is also the view direction; XDirection must be
    set explicitly, else TechDraw cannot build the section's coordinate system when it is parallel to the normal."""
    view = doc.addObject("TechDraw::DrawViewSection", name)
    page.addView(view)
    view.BaseView = base
    view.Source = sources
    view.SectionNormal = App.Vector(*section["normal"])
    view.Direction = App.Vector(*section["normal"])
    view.SectionOrigin = App.Vector(*section["point"])
    view.XDirection = App.Vector(*section["x_direction"])
    view.SectionSymbol = section["letter"]
    view.ScaleType = "Custom"
    view.Scale = scale
    view.X, view.Y = x, y
    return view


def add_detail(doc, page, name, base, sources, detail, scale, x, y):
    """Detail view of ``base`` (computed) around a model point: the anchor is in the base view's own coordinates,
    relative to the projection of its geometric centre (as for dimension points, ``find_vertex``)."""
    view = doc.addObject("TechDraw::DrawViewDetail", name)
    page.addView(view)
    view.BaseView = base
    view.Source = sources
    centre = base.projectPoint(base.getGeometricCenter())
    view.AnchorPoint = base.projectPoint(App.Vector(*detail["centre"])) - centre
    view.Radius = detail["radius_mm"]
    view.Reference = detail["letter"]
    view.ScaleType = "Custom"
    view.Scale = scale
    view.X, view.Y = x, y
    return view


def wait_for_views(doc, views, timeout=120.0):
    """Recompute until every view has visible edges (freecadcmd, no GUI). Returns False on timeout."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        doc.recompute()
        if all(_safe_edges(v) for v in views):
            return True
        time.sleep(0.2)
    return False


def view_vertices(view):
    count = len(view.getVisibleVertexes()) + len(view.getHiddenVertexes())
    return [(i, view.getVertexByIndex(i).Point) for i in range(count)]


def find_vertex(view, point):
    """Name of the view vertex at the projection of a 3D model point (cosmetic if hidden), or None."""
    centre = view.projectPoint(view.getGeometricCenter())
    target = view.projectPoint(App.Vector(*point)) - centre
    best = None
    for index, p in view_vertices(view):
        distance = math.hypot(p.x - target.x, p.y - target.y)
        if best is None or distance < best[0]:
            best = (distance, index)
    if best is not None and best[0] <= EXACT_TOLERANCE:
        return f"Vertex{best[1]}"
    # The point is hidden behind other parts, or only near another corner: add a cosmetic vertex there.
    # Cosmetic vertices use the same view coordinates and are appended to the vertex list.
    index = len(view_vertices(view))
    view.makeCosmeticVertex(target)
    view.recompute()
    p = view.getVertexBySelection(f"Vertex{index}").Point
    if math.hypot(p.x - target.x, p.y - target.y) > POINT_TOLERANCE:
        return None
    return f"Vertex{index}"


def disable_face_detection():
    """Skip TechDraw's face finding: it only serves hatching (not used) and adds a background thread
    per view when the GUI is up. Also set in the image (configure_freecad.py)."""
    App.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General").SetBool("HandleFaces", False)


def use_millimetres(doc=None):
    """Show all lengths in mm. The default unit schema switches to metres for large values.

    FreeCAD 1.x also stores a unit system per document, which the GUI applies when it opens the file.
    """
    index = App.Units.listSchemas().index("MmMin")
    App.Units.setSchema(index)
    App.ParamGet("User parameter:BaseApp/Preferences/Units").SetInt("UserSchema", index)
    if doc is not None and "UnitSystem" in doc.PropertiesList:
        doc.UnitSystem = doc.getEnumerationsOfProperty("UnitSystem")[index]


def add_distance(doc, page, view, name, kind, point_a, point_b, expected, offset):
    """Dimension between two model points; returns a check result.

    `offset` is the distance of the dimension line from the view centre (paper mm), perpendicular to
    the measured direction; along it, the text is centred between the two points.
    """
    vertices = [find_vertex(view, point_a), find_vertex(view, point_b)]
    if None in vertices:
        return _check(f"dimension.{name}", False, f"vertices not found in view {view.Name}: {vertices}")
    dim = doc.addObject("TechDraw::DrawViewDimension", f"Dim_{name}")
    dim.Type = kind
    dim.References2D = [(view, vertices[0]), (view, vertices[1])]
    dim.MeasureType = "Projected"
    dim.FormatSpec = "%.0f"
    page.addView(dim)
    a, b = (view.getVertexBySelection(v).Point for v in vertices)
    s = view.Scale
    if kind == "DistanceY":
        dim.X, dim.Y = offset, (a.y + b.y) / 2 * s
    else:
        dim.X, dim.Y = (a.x + b.x) / 2 * s, offset
    doc.recompute()
    value = dim.getRawValue()
    ok = abs(value - expected) <= DIMENSION_TOLERANCE
    return _check(f"dimension.{name}", ok, f"{value:.3f} mm (expected {expected:.3f})", value=round(value, 3))


def add_text(doc, page, name, lines, x, y, size):
    note = doc.addObject("TechDraw::DrawViewAnnotation", name)
    page.addView(note)
    note.Text = lines
    note.TextSize = size
    note.X, note.Y = x, y
    return note


def view_rect(view):
    """The paper rectangle (mm) of a computed view's vertices, or None if it has none."""
    points = [p for _, p in view_vertices(view)]
    if not points:
        return None
    s, x, y = view.Scale, _mm(view.X), _mm(view.Y)
    return lay.Rect(
        x + min(p.x for p in points) * s,
        y + min(p.y for p in points) * s,
        x + max(p.x for p in points) * s,
        y + max(p.y for p in points) * s,
    )


def centre_view(view, x, y):
    """Move a computed view so that its geometry is centred on (x, y). TechDraw centres a section on the projection of
    the uncut model, so its visible geometry can lie off-centre (ADR-0001 finding 19)."""
    rect = view_rect(view)
    if rect is not None:
        view.X = _mm(view.X) + x - (rect.x0 + rect.x1) / 2
        view.Y = _mm(view.Y) + y - (rect.y0 + rect.y1) / 2


def view_checks(views, sheet, reserved):
    """Every view has geometry, lies inside the frame and stays clear of the reserved areas."""
    checks = []
    usable = lay.frame(sheet)
    for view in views:
        edges = _safe_edges(view)
        checks.append(_check(f"view.{view.Name}.has_geometry", bool(edges), f"{len(edges)} visible edges"))
        rect = view_rect(view)
        if rect is None:
            checks.append(_check(f"view.{view.Name}.inside_frame", False, "no vertices"))
            continue
        inside = rect.inside(usable)
        clear = not any(rect.overlaps(r) for r in reserved)
        detail = f"x {rect.x0:.1f}..{rect.x1:.1f}, y {rect.y0:.1f}..{rect.y1:.1f} mm"
        checks.append(_check(f"view.{view.Name}.inside_frame", inside, detail))
        checks.append(_check(f"view.{view.Name}.clear_of_title_block_and_lists", clear, detail))
    return checks


def _mm(value):
    """Plain float from a FreeCAD length property (Quantity) or a number."""
    return float(getattr(value, "Value", value))


def view_signature(view):
    """Visible and hidden edge counts and the total visible edge length (model mm) of a computed view. The export
    phase compares the views it renders with the signatures recorded here (ADR-0001 finding 21)."""
    try:
        visible, hidden = view.getVisibleEdges(), view.getHiddenEdges()
    except Exception:
        return None
    return [len(visible), len(hidden), round(sum(e.Length for e in visible), 3)]


def view_signatures(doc):
    return {v.Name: view_signature(v) for v in doc.Objects if v.isDerivedFrom("TechDraw::DrawViewPart")}


def same_geometry(signature, expected, tolerance=0.001):
    """The view has geometry and, if a signature was recorded for it, exactly that geometry."""
    if not signature or not signature[0]:
        return False
    if expected is None:
        return True
    return signature[:2] == expected[:2] and abs(signature[2] - expected[2]) <= tolerance


def _safe_edges(view):
    try:
        return view.getVisibleEdges()
    except Exception:
        return []


def _check(check_id, ok, detail, **extra):
    return {"id": check_id, "status": "pass" if ok else "fail", "detail": detail, **extra}
