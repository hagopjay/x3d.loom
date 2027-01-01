"""Blender's side of the bargain. Our X3D add-on brings in the triangles of a gearbox with every part still named; people move
and paint the parts; this writes down only what they changed, so `supercad/carry.py` can put it on the exact file.

    remember()            right after import: how everything stood
    changes()             later: what is different now, part by part, and what cannot be carried
A slider of a part's recipe is a custom property on its object, written `recipe.NAME`, for example `recipe.grooves` = 8."""
import hashlib

import bpy
import mathutils
import numpy as np

KEY = "super_cad_before"


def _mesh(o):
    v = np.empty(len(o.data.vertices) * 3, np.float32)
    o.data.vertices.foreach_get("co", v)
    return hashlib.sha256(v.tobytes()).hexdigest()


def _look(o):
    m = o.active_material
    n = m and m.node_tree and next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if not n:
        return None
    i = n.inputs
    glow = i["Emission Strength"].default_value
    return {"baseColor": list(i["Base Color"].default_value)[:3], "metallic": i["Metallic"].default_value, "roughness": i["Roughness"].default_value,
            "transparency": 1 - i["Alpha"].default_value, "emissiveColor": [c * glow for c in list(i["Emission Color"].default_value)[:3]]}


def _state(o):
    return {"place": [v for row in o.matrix_local for v in row], "look": _look(o), "mesh": _mesh(o)}


def parts():
    return {o["x3d_def"]: o for o in bpy.data.objects if o.type == "MESH" and "x3d_cad" in o}


def remember():
    for o in parts().values():
        o[KEY] = _state(o)


def changes():
    out, refused = {}, []
    for name, o in parts().items():
        was, now, e = o[KEY].to_dict(), _state(o), {}
        if max(abs(a - b) for a, b in zip(was["place"], now["place"], strict=True)) > 1e-6:
            at, turn, size = o.matrix_local.decompose()
            if max(abs(s - 1) for s in size) > 1e-5:
                refused.append({"part": name, "why": f"stretched by {', '.join(f'{s:.3g}' for s in size)}: that is a different part, so change its dimensions instead"})
            axis, angle = turn.to_axis_angle()
            before = mathutils.Matrix([was["place"][i:i + 4] for i in (0, 4, 8, 12)]).decompose()
            if (at - before[0]).length > 1e-6:
                e["translation"] = list(at)
            if turn.rotation_difference(before[1]).angle > 1e-6:
                e["rotation"] = [*axis, angle]
        if was["mesh"] != now["mesh"]:
            refused.append({"part": name, "why": "its triangles were edited by hand: the exact shape has no triangles to move"})
        if now["look"] and any(np.max(np.abs(np.subtract(now["look"][k], was["look"][k]))) > 1e-6 for k in now["look"]):
            e["look"] = now["look"]
        dial = {k.split(".", 1)[1]: v for k, v in o.items() if k.startswith("recipe.")}
        if dial:
            e["recipe"] = dial
        if e:
            out[name] = e
    return {"parts": out, "refused": refused}
