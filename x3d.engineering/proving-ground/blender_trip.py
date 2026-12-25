"""Open scenes in Blender with our X3D add-on, save them again, for the exam to be marked on the copy.

Blender keeps the motion and forgets the questions, so they are put back into the copy, word for word. The names are kept too.

    X3D_BLENDER_IO=~/x3d-blender-io python blender_trip.py FOLDER scenes/wrench.x3d ...
    python -m exam FOLDER/*.x3d --engine replay"""
import importlib.util
import os
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import bpy

src = Path(os.environ.get("X3D_BLENDER_IO", Path.home() / "x3d-blender-io")) / "source"
spec = importlib.util.spec_from_file_location("x3d_blender_io", src / "__init__.py", submodule_search_locations=[str(src)])
addon = sys.modules["x3d_blender_io"] = importlib.util.module_from_spec(spec)
spec.loader.exec_module(addon)
bpy.ops.wm.read_factory_settings(use_empty=True)
addon.register()
out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
for f in map(Path, sys.argv[2:]):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.render.fps = 60
    bpy.ops.import_scene.x3d(filepath=str(f.resolve()))
    top = [o for o in bpy.data.objects if o.parent is None and o.get("x3d_def")]
    for o in bpy.data.objects:
        o.name = "part"
    for o in top:
        o.name = o["x3d_def"]
    copy = out / f.name
    bpy.ops.export_scene.x3d(filepath=str(copy.resolve()), use_animation=True, animation_step=1, name_decorations=False)
    exam = next(n for n in ET.parse(f).getroot().iter("MetadataSet") if n.get("name") == "exam")
    words = "\n<WorldInfo>" + ET.tostring(exam, encoding="unicode") + "</WorldInfo>"
    copy.write_text(re.sub(r"(<Scene[^>]*>)", lambda m: m.group(1) + words, copy.read_text(), count=1))
    print("saved", out / f.name, flush=True)
