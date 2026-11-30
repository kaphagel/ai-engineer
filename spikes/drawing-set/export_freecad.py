"""Spike for plan step 2.1: export the spike's pages from the GUI binary (offscreen). Lists TechDrawGui's export
functions and tries a multi-page export. Throw-away code; never pumps the event loop (ADR-0001 finding 9)."""

import os
import sys

from PySide import QtCore

out = "/tmp/s/out"
state = {}


def log(m):
    sys.__stderr__.write(f"[spike] {m}\n")
    sys.__stderr__.flush()


def start():
    import FreeCAD as App
    import TechDrawGui

    log("TechDrawGui: " + ", ".join(n for n in dir(TechDrawGui) if not n.startswith("_")))
    doc = App.openDocument(os.path.join(out, "spike.FCStd"))
    pages = [o for o in doc.Objects if o.isDerivedFrom("TechDraw::DrawPage")]
    views = [v for p in pages for v in p.Views if v.isDerivedFrom("TechDraw::DrawViewPart")]
    state.update(doc=doc, pages=pages, views=views, i=0)
    timer = QtCore.QTimer()
    timer.timeout.connect(poll)
    state["timer"] = timer
    nxt()


def nxt():
    v = state["views"][state["i"]]
    log(f"computing {v.Name}")
    v.recompute()
    state["timer"].start(500)


def poll():
    v = state["views"][state["i"]]
    if not v.getVisibleEdges():
        return
    state["timer"].stop()
    state["i"] += 1
    if state["i"] < len(state["views"]):
        QtCore.QTimer.singleShot(0, nxt)
    else:
        QtCore.QTimer.singleShot(0, export)


def export():
    import TechDrawGui

    try:
        for p in state["pages"]:
            for o in p.Views:
                o.recompute()
            p.ViewObject.show()
        QtCore.QTimer.singleShot(1500, export2)
    except Exception as exc:
        log(f"error {exc}")
        os._exit(1)


def export2():
    import TechDrawGui

    for p in state["pages"]:
        path = os.path.join(out, f"{p.Name}.pdf")
        TechDrawGui.exportPageAsPdf(p, path)
        log(f"{path} {os.path.getsize(path)}")
    os._exit(0)


QtCore.QTimer.singleShot(0, start)
