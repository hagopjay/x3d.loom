# Receipt: 216 dancers out of Blender (24 Dec 2026)

- **Add-on:** x3d-blender-io branch `feat/hanim-dancers` (stacked on `feat/export-bake` and `feat/export-renderable-only`).
- **Scene:** `stepping-worlds-2.blend`, Blender 5.3.1 as the bpy wheel: 216 armatures that play 68 cyclic actions on 35
  bodies, 14 planets, node sky. The file (33 MB of X3D) is not in this repository.
- **Export:** one operator call, X3D 4.0, `node_colors=IMAGE`, `use_bake_sky`, `armature_animation=MOTION`,
  `use_key_reduction`: 129 s on 4 cores, valid against x3d-4.0.xsd.
- **`dance_check.py`:** reads the file and three broken copies of it; result in `stepping-worlds-2.json`.
- **Players:** X_ITE 16.9.3 in headless Chromium, joint rotations read twice 2.5 s apart: 216 of 216 people moved
  (68 of 216 with the motions shared by USE). three.js 0.187 with the page's own reader: 216 people drawn.
- **Not measured:** a real graphics card, other X3D browsers, how smooth 216 people play in X_ITE.

    python3 dance_check.py stepping-worlds-2.x3d
