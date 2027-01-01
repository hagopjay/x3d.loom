"""A person at work in Blender, played by a script: paint, move, turn a recipe's slider, and try two things that must be refused.
    python blender/demo.py ADDON_SOURCE gearbox-light.x3d edits.json [picture.png]"""
import importlib.util
import json
import math
import pathlib
import sys

import bpy

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import touch  # noqa: E402

bpy.ops.wm.read_factory_settings(use_empty=True)
src = pathlib.Path(sys.argv[1])
spec = importlib.util.spec_from_file_location("x3d_blender_io", src / "__init__.py", submodule_search_locations=[str(src)])
addon = sys.modules["x3d_blender_io"] = importlib.util.module_from_spec(spec)
spec.loader.exec_module(addon)
addon.register()
bpy.ops.import_scene.x3d(filepath=sys.argv[2])
touch.remember()
part = touch.parts()


def paint(name, colour, metallic=0.0, roughness=0.4, alpha=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    n = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs
    n["Base Color"].default_value, n["Metallic"].default_value, n["Roughness"].default_value, n["Alpha"].default_value = (*colour, 1), metallic, roughness, alpha
    part[name].data.materials.clear()
    part[name].data.materials.append(m)


paint("housing", (0.05, 0.3, 0.55), roughness=0.15, alpha=0.35)        # a see-through housing
paint("drum", (0.9, 0.35, 0.03), roughness=0.3)                        # an orange drum
part["housing"].location = (-125, 0, 0)                                # taken off and set down beside the gears
part["housing"].rotation_mode = "XYZ"
part["housing"].rotation_euler = (0, 0, math.radians(30))
part["knob"]["recipe.grooves"] = 8                                     # another knob: the kernel will cut it, not Blender
part["knob"]["recipe.d"] = 32
part["bolt"].scale = (1, 1, 1.2)                                       # refused: a longer bolt is another bolt
part["pin0"].data.vertices[0].co.x += 1                                # refused: there is no triangle in the exact pin
bpy.context.view_layer.update()
edits = touch.changes()
pathlib.Path(sys.argv[3]).write_text(json.dumps(edits, indent=1) + "\n")
print("EDITS", json.dumps(edits))
