"""The light gearbox through Blender to OpenUSD, for Omniverse and film tools. `usd_report.py` then says what arrived.
    python blender/to_usd.py ADDON_SOURCE gearbox-light.x3d gearbox.usdc"""
import importlib.util
import pathlib
import sys

import bpy

bpy.ops.wm.read_factory_settings(use_empty=True)
src = pathlib.Path(sys.argv[1])
spec = importlib.util.spec_from_file_location("x3d_blender_io", src / "__init__.py", submodule_search_locations=[str(src)])
addon = sys.modules["x3d_blender_io"] = importlib.util.module_from_spec(spec)
spec.loader.exec_module(addon)
addon.register()
bpy.ops.import_scene.x3d(filepath=sys.argv[2])
sc = bpy.context.scene
bpy.ops.wm.usd_export(filepath=sys.argv[3], export_animation=True, export_custom_properties=False, export_lights=False, export_cameras=False)
