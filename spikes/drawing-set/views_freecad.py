"""Spike for plan step 2.1 (ADR-0016 D-1, D-4, D-5): section and detail views, two pages, headless (freecadcmd).
Writes /tmp/s/out/spike.FCStd and prints what TechDraw computed. Throw-away code."""

import os
import sys
import time

import FreeCAD as App
import Part

sys.path.insert(0, "/opt/worker")
from iaiep_worker import drawing as dw  # noqa: E402

V = App.Vector
out = "/tmp/s/out"
os.makedirs(out, exist_ok=True)
doc = App.newDocument("Spike")
dw.use_millimetres(doc)
dw.disable_face_detection()
# A plate with a beam welded on top and a stiffener: something worth cutting.
plate = doc.addObject("Part::Feature", "Plate")
plate.Shape = Part.makeBox(2000, 1000, 10)
beam = doc.addObject("Part::Feature", "Beam")
beam.Shape = Part.makeBox(2000, 100, 160, V(0, 450, 10))
stiff = doc.addObject("Part::Feature", "Stiffener")
stiff.Shape = Part.makeBox(10, 1000, 120, V(995, 0, 10))
sources = [plate, beam, stiff]

page1, t1 = dw.create_page(doc, "A3")
front = dw.add_view(doc, page1, "ViewFront", sources, (0, -1, 0), (1, 0, 0), 0.1, 150, 200)
section = doc.addObject("TechDraw::DrawViewSection", "SectionA")
page1.addView(section)
section.BaseView = front
section.Source = sources
section.SectionNormal = V(1, 0, 0)  # cutting plane x = 500, looking along -x? (normal = direction of view)
section.Direction = V(1, 0, 0)
section.SectionOrigin = V(500, 500, 85)
section.XDirection = V(0, 1, 0)
section.SectionSymbol = "A"
section.ScaleType = "Custom"
section.Scale = 0.2
section.X, section.Y = 330, 200

page2, t2 = dw.create_page(doc, "A3", "S2_")
detail = doc.addObject("TechDraw::DrawViewDetail", "DetailB")
page2.addView(detail)
detail.BaseView = front
detail.Source = sources
detail.AnchorPoint = V(0, 85, 0)  # base view coordinates relative to its centre (model mm, unscaled)?
detail.Radius = 150
detail.Reference = "B"
detail.ScaleType = "Custom"
detail.Scale = 0.5
detail.X, detail.Y = 200, 150
section2 = doc.addObject("TechDraw::DrawViewSection", "SectionC")
page2.addView(section2)  # base view on page 1
section2.BaseView = front
section2.Source = sources
section2.SectionNormal = V(-1, 0, 0)
section2.Direction = V(-1, 0, 0)
section2.SectionOrigin = V(1500, 500, 85)
section2.XDirection = V(0, -1, 0)
section2.SectionSymbol = "C"
section2.ScaleType = "Custom"
section2.Scale = 0.2
section2.X, section2.Y = 330, 150

# Detail of the section, anchored at a model point: projected like the dimension code does (relative to the view's
# geometric centre). The point must be computed after the section exists.
detail2 = doc.addObject("TechDraw::DrawViewDetail", "DetailD")
page2.addView(detail2)
detail2.BaseView = section
detail2.Source = sources
detail2.Radius = 80
detail2.Reference = "D"
detail2.ScaleType = "Custom"
detail2.Scale = 0.5
detail2.X, detail2.Y = 100, 230
views = [front, section, detail, section2]
deadline = time.time() + 120
while time.time() < deadline:
    doc.recompute()
    if all(dw._safe_edges(v) for v in views):
        break
    time.sleep(0.2)
target = V(500, 550, 170)  # top corner of the beam (+y side) in the cut plane
centre = section.projectPoint(section.getGeometricCenter())
anchor = section.projectPoint(target) - centre
print("ANCHOR", anchor, "centre", centre, "geomcentre", section.getGeometricCenter())
detail2.AnchorPoint = anchor
views.append(detail2)
deadline = time.time() + 120
while time.time() < deadline:
    doc.recompute()
    if all(dw._safe_edges(v) for v in views):
        break
    time.sleep(0.2)
for v in views:
    print("VIEW", v.Name, v.TypeId, "edges", len(dw._safe_edges(v)), "state", v.State)
    for p in ("Label", "Caption", "SectionSymbol", "Reference", "Scale", "AnchorPoint", "Radius", "SectionDirection"):
        if p in v.PropertiesList:
            print("   ", p, getattr(v, p))
print("PROPS section", [p for p in section.PropertiesList if p not in front.PropertiesList])
print("PROPS detail", [p for p in detail.PropertiesList if p not in front.PropertiesList])
print("TEMPLATE fields", sorted(t1.EditableTexts)[:40])
doc.saveAs(os.path.join(out, "spike.FCStd"))
print("saved")
