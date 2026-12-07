# Spike: tessellate every solid of a built model and export it as glTF (freecadcmd has no GUI meshes).
import FreeCAD, Import, Part, time
d = FreeCAD.openDocument("/tmp/s/in.FCStd")
objs = [o for o in d.Objects if o.TypeId == "Part::Feature" and o.Shape.Solids]
t = time.time()
for o in objs:
    s = o.Shape
    s.tessellate(0.5)   # stores the triangulation on the shape (linear deflection 0.5 mm)
print("meshed in", round(time.time() - t, 1), "s")
Import.export(objs, "/tmp/s/esp.glb")
print("exported", len(objs), "in", round(time.time() - t, 1), "s")
