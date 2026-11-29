"""Spike P0-3: nested product structure from FreeCAD's own STEP export (FreeCAD 1.1.4, OCCT 7.8.1).

Runs inside the worker image (FreeCAD's ``freecadcmd``):

    freecadcmd structure_freecad.py   (arguments in /tmp/s: in.step, identity.json; writes /tmp/s/out.step)

Reads the worker's flat STEP file, puts every part into an ``App::Part`` per owner (element or component) under
one ``App::Part`` for the record, exports AP242DIS and reads the result back to compare names and volumes.
Pythonocc's XDE document cannot be created in this image (Standard_NullObject in TDocStd_Document), so the
structure is built with FreeCAD objects. Throw-away code (ADR-0008, P0-3).
"""

import json
import sys

import FreeCAD as App
import Import
import Part

S = "/tmp/s"


def log(*args):
    print(*args, file=sys.stderr, flush=True)


def leaves(path):
    """{label: shape} of every solid-bearing feature after importing a STEP file."""
    doc = App.newDocument("Read")
    Import.insert(path, doc.Name)
    out = {}
    for obj in doc.Objects:
        if obj.TypeId == "Part::Feature" and obj.Shape.Solids:
            out[obj.Label] = (obj.Shape.copy(), [p.Label for p in obj.InListRecursive if p.TypeId == "App::Part"])
    return doc, out


identity = json.load(open(f"{S}/identity.json", encoding="utf-8"))
_, parts = leaves(f"{S}/in.step")
log("parts read:", len(parts))

doc = App.newDocument("Structured")
root = doc.addObject("App::Part", "Record")
root.Label = identity["record"]["id"]
for owner in identity["owners"]:
    group = doc.addObject("App::Part", "Owner_" + owner["id"])
    group.Label = owner["designation"] or owner["id"]  # distinct from the part names (a door's part is "door_end")
    root.addObject(group)
    for p in owner["parts"]:
        feature = doc.addObject("Part::Feature", "P_" + p["name"].replace("-", "_"))
        feature.Label = p["name"]
        feature.Shape = parts[p["name"]][0]
        group.addObject(feature)
doc.recompute()
Part.setStaticValue("write.step.schema", "AP242DIS")
Import.export([root], f"{S}/out.step")
log("written")

_, back = leaves(f"{S}/out.step")
worst = max(abs(back[n][0].Volume - parts[n][0].Volume) / parts[n][0].Volume for n in parts if n in back)
first = identity["owners"][0]["parts"][0]["name"]
print(
    json.dumps(
        {
            "parts_in": len(parts),
            "parts_back": len(back),
            "missing": sorted(set(parts) - set(back))[:5],
            "example_path": back[first][1] if first in back else None,
            "worst_relative_volume_difference": worst,
        }
    ),
    flush=True,
)
