"""Second worker phase: export every sheet (drawing page) of the saved model as its own PDF (ADR-0016 D-1, D-15);
the platform merges the sheets of a drawing into one PDF. Without drawings (ADR-0001 finding 22) it only saves the
model again from the GUI, so that the native file opens showing the model (finding 12).

Runs in the FreeCAD GUI binary with QT_QPA_PLATFORM=offscreen, because PDF export exists only in
TechDrawGui (ADR-0001). Adds the export check to $IAIEP_JOB_DIR/out/result.json and saves the model
again, now including its GUI document.

The image must have FreeCAD's notification area disabled (configure_freecad.py); otherwise the GUI
deadlocks intermittently (ADR-0001, finding 9). In addition, as a precaution, this script never pumps
the event loop from Python: it works from timers in Qt's own event loop.

Opening the model already computes every view (TechDraw runs each view's hidden-line removal in a
background thread when the GUI is up). The script waits for these views and recomputes, one at a
time, only those whose geometry does not match the signature the headless phase recorded; it
exports a page only when all its views match (ADR-0001, finding 21).
"""

import json
import os
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide import QtCore

from iaiep_worker import drawing as dw

VIEW_TIMEOUT_S = float(os.environ.get("IAIEP_VIEW_TIMEOUT_S", "300"))  # each view (ADR-0001, finding 20)
POLL_MS = 500
SETTLE_MS = 1000

OUT_DIR = os.path.join(os.environ.get("IAIEP_JOB_DIR", "/job"), "out")
RESULT_PATH = os.path.join(OUT_DIR, "result.json")
_state = {}


def _log(message):
    sys.__stderr__.write(f"[iaiep-worker] export: {message}\n")
    sys.__stderr__.flush()


def _finish(check):
    with open(RESULT_PATH, encoding="utf-8") as fh:
        result = json.load(fh)
    result["drawing"]["checks"].append(check)
    with open(RESULT_PATH, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2, sort_keys=True)
    _log(check)
    os._exit(0 if check["status"] == "pass" else 1)


def _fail(exc):
    _log(traceback.format_exc())
    _finish({"id": "export.pdf", "status": "fail", "detail": f"{type(exc).__name__}: {exc}"})


def _start():
    try:
        import FreeCAD as App

        dw.disable_face_detection()
        with open(RESULT_PATH, encoding="utf-8") as fh:
            result = json.load(fh)
        doc = App.openDocument(os.path.join(OUT_DIR, result["files"]["model"]))
        if not result.get("drawings_made", True):
            _save_from_gui(doc)
            _log("model saved from the GUI (no drawings)")
            os._exit(0)
        dw.use_millimetres(doc)  # dimension text is rendered at export
        pages = [
            (doc.getObject(s["page"]), os.path.join(OUT_DIR, s["pdf"])) for d in result["drawings"] for s in d["sheets"]
        ]
        views = [v for page, _ in pages for v in page.Views if v.isDerivedFrom("TechDraw::DrawViewPart")]
        _state.update(doc=doc, pages=pages, page_index=0, index=0, ready=True, exported=[], views=views)
        _state["expected"] = result.get("view_signatures", {})
        # Opening the document already started computing every view (DrawPage::onDocumentRestored).
        _state["deadline"] = time.time() + VIEW_TIMEOUT_S
        timer = QtCore.QTimer()
        timer.timeout.connect(_wait_for_opened_views)
        _state["timer"] = timer
        timer.start(POLL_MS)
    except Exception as exc:
        _fail(exc)


def _matches(view):
    """The view has exactly the geometry the headless phase computed and checked."""
    return dw.same_geometry(dw.view_signature(view), _state["expected"].get(view.Name))


def _wait_for_opened_views():
    """Wait for the views computed on opening; recompute, one at a time, only those that do not match."""
    try:
        pending = [v for v in _state["views"] if not _matches(v)]
        if pending and time.time() < _state["deadline"]:
            return
        _state["timer"].stop()
        _state["timer"].timeout.disconnect(_wait_for_opened_views)
        _state["timer"].timeout.connect(_poll)
        _log(f"{len(_state['views']) - len(pending)} of {len(_state['views'])} views computed on opening")
        for view in pending:
            _log(f"recomputing {view.Name}: {dw.view_signature(view)}, expected {_state['expected'].get(view.Name)}")
        _state["views"], _state["checked"] = pending, _state["views"]
        if pending:
            _compute_next_view()
        else:
            QtCore.QTimer.singleShot(0, _show_page)
    except Exception as exc:
        _fail(exc)


def _compute_next_view():
    """Start the hidden-line computation of the next view (one background thread at a time)."""
    view = _state["views"][_state["index"]]
    _log(f"computing {view.Name}")
    _state["deadline"] = time.time() + VIEW_TIMEOUT_S
    view.recompute()
    _state["timer"].start(POLL_MS)


def _poll():
    try:
        view = _state["views"][_state["index"]]
        done = _matches(view)
        if not done and time.time() < _state["deadline"]:
            return
        _state["timer"].stop()
        _state["ready"] = _state["ready"] and done
        _state["index"] += 1
        if done and _state["index"] < len(_state["views"]):
            QtCore.QTimer.singleShot(0, _compute_next_view)
        else:
            QtCore.QTimer.singleShot(0, _show_page)
    except Exception as exc:
        _fail(exc)


def _show_page():
    try:
        page, _ = _state["pages"][_state["page_index"]]
        # Recompute only the dimensions and annotations; a document recompute would start the views again.
        views = _state["checked"]
        for obj in page.Views:
            if obj not in views:
                obj.recompute()
        page.ViewObject.show()
        _log(f"page {page.Name} shown")
        QtCore.QTimer.singleShot(SETTLE_MS, _export)
    except Exception as exc:
        _fail(exc)


def _export():
    try:
        import TechDrawGui

        page, path = _state["pages"][_state["page_index"]]
        views = [v for v in page.Views if v in _state["checked"]]
        # Exporting a page whose views are not computed silently gives a wrong PDF (ADR-0001); each view must also
        # have exactly the geometry the headless phase checked (finding 21).
        ready = _state["ready"] and all(_matches(v) for v in views)
        if ready:
            TechDrawGui.exportPageAsPdf(page, path)
        size = os.path.getsize(path) if os.path.exists(path) else 0
        _state["exported"].append((os.path.basename(path), size, ready))
        _log(f"{os.path.basename(path)}: {size} bytes, views ready: {ready}")
        page.ViewObject.hide()
        _state["page_index"] += 1
        if _state["page_index"] < len(_state["pages"]):
            QtCore.QTimer.singleShot(0, _show_page)
            return
        # Save again from the GUI, so that the file also contains the GUI document, like a file saved
        # by a user: it opens on the 3D model in an isometric view that fits the model, and the drawing
        # opens on double-click. (Saved by freecadcmd alone, the 3D camera showed a 4 mm field of view.)
        _save_from_gui(_state["doc"])
        bad = [
            f"{name} ({size} bytes, views ready: {ok})"
            for name, size, ok in _state["exported"]
            if not ok or size <= 1000
        ]
        detail = f"not exported: {bad}" if bad else f"{len(_state['exported'])} PDFs exported"
        _finish({"id": "export.pdf", "status": "fail" if bad else "pass", "detail": detail})
    except Exception as exc:
        _fail(exc)


def _save_from_gui(doc):
    _show_model(doc)
    _set_isometric_camera(doc)
    doc.save()


def _show_model(doc):
    """Make every solid visible in the 3D view (they were saved hidden after the GUI opened the file)."""
    for obj in doc.Objects:
        if obj.isDerivedFrom("Part::Feature"):
            obj.Visibility = True
            obj.ViewObject.show()


def _set_isometric_camera(doc):
    """Isometric camera fitted to the model. Set explicitly: fitAll() needs a rendered scene."""
    import FreeCAD as App
    import FreeCADGui as Gui

    views = Gui.getDocument(doc.Name).mdiViewsOfType("Gui::View3DInventor")
    shapes = [o.Shape for o in doc.Objects if o.isDerivedFrom("Part::Feature") and not o.Shape.isNull()]
    if not views or not shapes:
        return
    box = shapes[0].BoundBox
    for shape in shapes[1:]:
        box.add(shape.BoundBox)
    centre, size = box.Center, box.DiagonalLength
    towards_viewer = App.Vector(1, -1, 1).normalize()
    right = App.Vector(0, 0, 1).cross(towards_viewer).normalize()
    up = towards_viewer.cross(right)
    rotation = App.Rotation(
        App.Matrix(
            right.x, up.x, towards_viewer.x, 0, right.y, up.y, towards_viewer.y, 0, right.z, up.z, towards_viewer.z, 0
        )
    )
    axis, position = rotation.Axis, centre + towards_viewer * (2 * size)
    views[0].setCamera(
        "#Inventor V2.1 ascii\nOrthographicCamera {\n viewportMapping ADJUST_CAMERA\n"
        f" position {position.x:.3f} {position.y:.3f} {position.z:.3f}\n"
        f" orientation {axis.x:.6f} {axis.y:.6f} {axis.z:.6f} {rotation.Angle:.6f}\n"
        f" nearDistance {size:.3f}\n farDistance {3 * size:.3f}\n aspectRatio 1\n"
        f" focalDistance {2 * size:.3f}\n height {1.1 * size:.3f}\n}}\n"
    )


QtCore.QTimer.singleShot(0, _start)
