"""Spike P0-3: read a post-processed STEP file back with OCCT inside the worker image.

    freecadcmd verify_freecad.py   (in /tmp/s: in.step = reference, identity.json, candidate.step = file to check)

Checks the file with the OCCT STEP reader (load status and check messages), imports it with FreeCAD and compares
part names, structure and volumes with the reference. Throw-away code (ADR-0008, P0-3).
"""

import json
import sys

import FreeCAD as App
import Import
from OCC.Core.IFSelect import IFSelect_RetDone
from OCC.Core.STEPControl import STEPControl_Reader

S = "/tmp/s"


def leaves(path):
    doc = App.newDocument()
    Import.insert(path, doc.Name)
    return {
        o.Label: (o.Shape.Volume, [p.Label for p in o.InListRecursive if p.TypeId == "App::Part"])
        for o in doc.Objects
        if o.TypeId == "Part::Feature" and o.Shape.Solids
    }


reader = STEPControl_Reader()
status = reader.ReadFile(f"{S}/candidate.step")
roots = reader.TransferRoots() if status == IFSelect_RetDone else 0
ref, got = leaves(f"{S}/in.step"), leaves(f"{S}/candidate.step")
worst = max(abs(got[n][0] - v) / v for n, (v, _) in ref.items() if n in got)
print(
    json.dumps(
        {
            "occt_read_status_done": status == IFSelect_RetDone,
            "occt_roots_transferred": roots,
            "parts_reference": len(ref),
            "parts_read": len(got),
            "missing": sorted(set(ref) - set(got))[:5],
            "depth_example": next(iter(got.values()))[1],
            "worst_relative_volume_difference": worst,
        }
    ),
    flush=True,
)
sys.stdout.flush()
