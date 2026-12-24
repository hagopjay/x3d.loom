# SPDX-License-Identifier: GPL-3.0-or-later
"""X3D Forge for Blender 5: ropes that only pull, a tensegrity tower, and a choice of physics engine for Blender's rigid bodies.

Build with ordinary Rigid Body objects, add ropes between them, press Solve. The scene goes to the engine you picked (MuJoCo, Box3D,
Rapier, Bullet, Jolt), and the motion comes back as keyframes, so it renders, scrubs and exports like any animation. Blender's own
rigid body solver has no rope that goes slack; this gives it one.

Install: Preferences > Add-ons > Install from Disk, then set the forge folder and a Python that has the engines."""
bl_info = {"name": "X3D Forge physics", "author": "HagopJay and Claude", "version": (1, 0, 0), "blender": (5, 0, 0), "location": "3D View > Sidebar > Forge", "description": "Ropes, tensegrity and a choice of physics engine for rigid bodies", "category": "Physics"}
import json, os, subprocess, sys, tempfile
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

ENGINES = [("box3d", "Box3D", "Fast and repeatable. The first choice for games, stacks and rope towers"), ("mujoco-rk4", "MuJoCo, RK4", "The most exact here for swinging and springs. Slower"), ("mujoco", "MuJoCo", "Robotics and cables"), ("rapier", "Rapier", "Good at everything at 16 inner steps"), ("bullet", "Bullet", "Blender's own engine family, with ropes added"), ("jolt", "Jolt", "Games. Stiff ropes shiver")]
RAMP = [(0, (.18, .20, .26)), (.15, (.15, .49, .88)), (.4, (0, .72, .58)), (.7, (.98, .80, .16)), (1.0, (.95, .30, .10))]
OF = {"box": "BOX", "sphere": "SPHERE", "capsule": "CAPSULE", "cylinder": "CYLINDER"}

# The forge is y up with a body's long axis along y; Blender is z up with it along z. The same turn does both.
def pv(v): return [v[0], v[2], -v[1]]
def bv(v): return Vector((v[0], -v[2], v[1]))
def pq(q): return [q.x, q.z, -q.y, q.w]
def bq(q): return Quaternion((q[3], q[0], -q[2], q[1]))


def linear(c): return [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c]


def colours(x):
    x = np.clip(x, 0, 1); return np.stack([np.interp(x, [r[0] for r in RAMP], [linear(r[1])[k] for r in RAMP]) for k in range(3)], -1)


def material(name, colour=None, rough=.4, metal=0.0):
    m = bpy.data.materials.get(name)
    if m: return m
    m = bpy.data.materials.new(name); t = m.node_tree; b = next(n for n in t.nodes if n.type == "BSDF_PRINCIPLED"); b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal
    if colour: b.inputs["Base Color"].default_value = (*linear(colour), 1)
    else: i = t.nodes.new("ShaderNodeObjectInfo"); t.links.new(i.outputs["Color"], b.inputs["Base Color"]); t.links.new(i.outputs["Color"], b.inputs["Emission Color"]); b.inputs["Emission Strength"].default_value = .25         # each rope wears its own tension
    return m


def shape_mesh(kind, size, name):
    import bmesh
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    if kind == "box": bmesh.ops.create_cube(bm, size=1, matrix=Matrix.Diagonal((size[0], size[2], size[1], 1)))
    elif kind == "sphere": bmesh.ops.create_uvsphere(bm, u_segments=40, v_segments=20, radius=size[0])
    else:
        r, L = size; bmesh.ops.create_cone(bm, cap_ends=True, segments=28, radius1=r, radius2=r, depth=L)
        if kind == "capsule":
            for s in (-1, 1): bmesh.ops.create_uvsphere(bm, u_segments=28, v_segments=14, radius=r, matrix=Matrix.Translation((0, 0, s * L / 2)))
    bm.to_mesh(me); bm.free()
    if kind != "box": me.shade_smooth() if hasattr(me, "shade_smooth") else [setattr(p, "use_smooth", True) for p in me.polygons]
    return me


# ---------------------------------------------------------------------------------------------------- the neutral scene, in and out
def build(sc, coll=None):
    """Make a neutral scene into ordinary Blender objects. Returns {id: object}."""
    s = bpy.context.scene; coll = coll or bpy.data.collections.new(sc["name"])
    if coll.name not in s.collection.children: s.collection.children.link(coll)
    if s.rigidbody_world is None: bpy.ops.rigidbody.world_add()
    if s.rigidbody_world.collection is None: s.rigidbody_world.collection = bpy.data.collections.new("RigidBodyWorld")
    s.render.fps = round(1 / sc["h"]); s.gravity = bv((0, sc["gravity"], 0)); O = {}; look = {"box": ("Forge wood", (.62, .47, .33), .6, 0), "sphere": ("Forge ball", (.95, .45, .19), .35, 0)}
    for b in sc["bodies"]:
        o = bpy.data.objects.new(b["id"], shape_mesh(b["shape"], b["size"], b["id"])); coll.objects.link(o); O[b["id"]] = o; o.rotation_mode = "QUATERNION"; o.location = bv(b["p"]); o.rotation_quaternion = bq(b["q"])
        n = ("Forge floor", (.80, .82, .85), .7, 0) if b["fixed"] else look.get(b["shape"], ("Forge metal", (.80, .82, .85), .28, .9)); o.data.materials.append(material(*n)); s.rigidbody_world.collection.objects.link(o); r = o.rigid_body
        r.type = "PASSIVE" if b["fixed"] else "ACTIVE"; r.mass = max(b["mass"], .001); r.collision_shape = OF[b["shape"]]; r.friction = min(1, b["friction"]); r.restitution = b["bounce"]; r.linear_damping = r.angular_damping = 0; r.use_deactivation = False; r.use_margin = True; r.collision_margin = 0; o.forge.true_friction = b["friction"]; o.forge.ghost = bool(b.get("ghost")); o.forge.size = b["size"] + [0] * (3 - len(b["size"])); o.forge.v = b["v"]; o.forge.w = b["w"]
    s.rigidbody_world.substeps_per_frame = sc["substeps"] * 4; s.rigidbody_world.solver_iterations = 50
    for j in sc["joints"]:
        w = Vector(bv(j["pa"])) if j["a"] is None else O[j["a"]].location + O[j["a"]].rotation_quaternion @ bv(j["pa"]); o = bpy.data.objects.new(j["id"], None); coll.objects.link(o); o.empty_display_size = .06; o.location = w; bpy.context.view_layer.objects.active = o
        if s.rigidbody_world.constraints is None: s.rigidbody_world.constraints = bpy.data.collections.new("RigidBodyConstraints")
        s.rigidbody_world.constraints.objects.link(o); c = o.rigid_body_constraint; c.type = "POINT" if j["type"] == "ball" else "HINGE"; c.object1 = O.get(j["a"]) or O.get("floor") or anchor(coll, w); c.object2 = O[j["b"]]
        if j["type"] == "hinge": o.rotation_mode = "QUATERNION"; ax = bv(j["axis"]); ax = ax if j["a"] is None else O[j["a"]].rotation_quaternion @ ax; o.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(ax)
        o["forge_joint"] = json.dumps(j)
    cuts = {e["cut"]: e["t"] for e in sc["events"]}
    for c in sc["cables"]: O[c["id"]] = rope(c["id"], O.get(c["a"]), O.get(c["b"]), bv(c["pa"]), bv(c["pb"]), c["rest"], c["k"], c["c"], c["group"], cuts.get(c["id"], -1), coll)
    s.frame_start = 1; s.frame_end = sc["steps"] + 1; s.forge.inner = sc["substeps"]; return O


def anchor(coll, w):
    """A Blender joint needs two bodies, so a joint to the world gets a small still one. `collect` reads it as the world again."""
    o = bpy.data.objects.new("Forge anchor", shape_mesh("box", (.04, .04, .04), "Forge anchor")); o["forge_anchor"] = True; coll.objects.link(o); o.location = w; bpy.context.scene.rigidbody_world.collection.objects.link(o); o.rigid_body.type = "PASSIVE"; o.rigid_body.collision_shape = "BOX"; o.rigid_body.collision_collections = [i == 19 for i in range(20)]; return o


def rope(name, a, b, pa, pb, rest, k, c, group="", cut_at=-1.0, coll=None, radius=.007):
    me = bpy.data.meshes.get("Forge rope") or shape_mesh("cylinder", (1.0, 1.0), "Forge rope"); o = bpy.data.objects.new(name, me); (coll or bpy.context.collection).objects.link(o)
    if not me.materials: me.materials.append(material("Forge tension", None, .5))
    f = o.forge; f.is_rope = True; f.a, f.b, f.pa, f.pb, f.rest, f.k, f.c, f.group, f.cut_at, f.radius = a, b, pa, pb, rest, k, c, group, cut_at, radius; o.color = (*colours(np.array([.15]))[0], 1); o.rotation_mode = "QUATERNION"; lay(o); return o


def world_point(o, p): return o.matrix_basis @ Vector(p) if o else Vector(p)


def lay(o):
    f = o.forge; A, B = world_point(f.a, f.pa), world_point(f.b, f.pb); d = B - A; o.location = (A + B) / 2; o.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(d if d.length > 1e-9 else Vector((0, 0, 1))); o.scale = (f.radius, f.radius, d.length); return d.length


def collect(scene, seconds, inner):
    """Blender's rigid body world plus the ropes, as a neutral scene. Whatever cannot be said is raised, not dropped."""
    if scene.rigidbody_world is None or scene.rigidbody_world.collection is None: raise ValueError("This scene has no rigid bodies yet")
    fps = scene.render.fps / scene.render.fps_base; sc = {"schema": "x3d.forge-scene/1", "name": scene.name, "gravity": scene.gravity.z if scene.use_gravity else 0.0, "h": 1 / fps, "substeps": inner, "steps": round(seconds * fps), "bodies": [], "joints": [], "cables": [], "events": []}
    if scene.use_gravity and max(abs(scene.gravity.x), abs(scene.gravity.y)) > 1e-6: raise ValueError("Gravity has to point straight down")
    kind = {v: k for k, v in OF.items()}; rest = {}
    for o in scene.rigidbody_world.collection.objects:
        r = o.rigid_body
        if r is None or o.get("forge_anchor"): continue
        if r.collision_shape not in kind: raise ValueError(f"{o.name}: collision shape {r.collision_shape.title()} is not supported. Use Box, Sphere, Capsule or Cylinder")
        f = o.forge; f.start = f.start if f.solved else flat(o.matrix_world); M = unflat(f.start); p, q, sca = M.decompose(); k = kind[r.collision_shape]; rest[o.name] = M
        if any(f.size): n = {"box": 3, "sphere": 1}.get(k, 2); size = list(f.size)[:n]; g = sum(sca) / 3; size = [a * b for a, b in zip(size, (sca.x, sca.z, sca.y))] if k == "box" else [x * g for x in size]
        else: d = [(max(c[i] for c in o.bound_box) - min(c[i] for c in o.bound_box)) * abs(sca[i]) for i in range(3)]; rad = max(d[0], d[1]) / 2; size = {"box": [d[0], d[2], d[1]], "sphere": [max(d) / 2], "capsule": [rad, max(1e-3, d[2] - 2 * rad)], "cylinder": [rad, d[2]]}[k]
        x = {"id": o.name, "shape": k, "size": size, "mass": 0.0 if r.type == "PASSIVE" else r.mass, "p": pv(p), "q": pq(q), "v": list(f.v), "w": list(f.w), "fixed": r.type == "PASSIVE", "friction": f.true_friction if f.true_friction >= 0 else r.friction, "bounce": r.restitution}
        if f.ghost: x["ghost"] = True
        sc["bodies"].append(x)
    ids = set(rest); local = lambda n, w: list(w) if n is None else list(unscaled(rest[n]).inverted() @ w)
    for o in (scene.rigidbody_world.constraints.objects if scene.rigidbody_world.constraints else []):
        c = o.rigid_body_constraint
        if c is None or not c.enabled: continue
        if c.type not in ("POINT", "HINGE"): raise ValueError(f"{o.name}: constraint {c.type.title()} is not supported. Use Point or Hinge, or a Forge rope")
        a, b = (x.name if x and x.name in ids else None for x in (c.object1, c.object2)); by = {x["id"]: x for x in sc["bodies"]}; a = None if a and by[a]["fixed"] else a; b = None if b and by[b]["fixed"] else b
        if b is None: a, b = b, a
        if b is None: raise ValueError(f"{o.name}: a constraint needs at least one moving body")
        w = o.matrix_world.translation; j = {"id": o.name, "type": "ball" if c.type == "POINT" else "hinge", "a": a, "b": b, "pa": pv(local(a, w)), "pb": pv(local(b, w))}
        if c.type == "HINGE": z = o.matrix_world.to_quaternion() @ Vector((0, 0, 1)); j["axis"] = pv(z if a is None else rest[a].to_quaternion().inverted() @ z)
        sc["joints"].append(j)
    for o in scene.objects:
        f = o.forge
        if not f.is_rope: continue
        for e in (f.a, f.b):
            if e and e.name not in ids: raise ValueError(f"{o.name}: {e.name} is not a rigid body")
        sc["cables"].append({"id": o.name, "a": f.a.name if f.a else None, "b": f.b.name if f.b else None, "pa": pv(f.pa), "pb": pv(f.pb), "rest": f.rest, "k": f.k, "c": f.c, "group": f.group})
        if f.cut_at >= 0: sc["events"].append({"t": f.cut_at, "cut": o.name})
    sc["events"].sort(key=lambda e: e["t"]); return sc


def flat(M): return [x for r in M for x in r]
def unflat(v): return Matrix([list(v[i:i + 4]) for i in range(0, 16, 4)])
def unscaled(M): p, q, _ = M.decompose(); return Matrix.LocRotScale(p, q, None)


def curves(o, path, values, step="LINEAR"):
    """Whole curves at once: a keyframe_insert per frame takes minutes on a tower."""
    a = o.animation_data_create().action
    if a is None: a = bpy.data.actions.new(o.name); o.animation_data.action = a
    n = len(values); at = np.arange(1, n + 1, dtype=float)
    for k in range(values.shape[1]):
        c = a.fcurve_ensure_for_datablock(o, path, index=k); c.keyframe_points.clear(); c.keyframe_points.add(n); xy = np.empty(2 * n); xy[0::2] = at; xy[1::2] = values[:, k]; c.keyframe_points.foreach_set("co", xy); c.keyframe_points.foreach_set("interpolation", np.full(n, bpy.types.Keyframe.bl_rna.properties["interpolation"].enum_items[step].value, dtype=np.int32)); c.update()


def bake(sc, pose, tension, full=None):
    """Keyframes for every body and rope. A rope's colour is its tension: dark slack, blue light, green working, orange hard."""
    O = bpy.data.objects; at = {b["id"]: i for i, b in enumerate(sc["bodies"])}; F = len(pose); P = pose[..., :3] @ np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]]); Q = np.stack([pose[..., 6], pose[..., 3], -pose[..., 5], pose[..., 4]], -1)
    for i in range(1, F): Q[i] *= np.where((Q[i] * Q[i - 1]).sum(-1, keepdims=True) < 0, -1, 1)                       # the short way round between frames
    for b in sc["bodies"]:
        if b["fixed"]: continue
        o = O[b["id"]]; o.forge.solved = True; o.rigid_body.kinematic = True; o.rotation_mode = "QUATERNION"; curves(o, "location", P[:, at[b["id"]]]); curves(o, "rotation_quaternion", Q[:, at[b["id"]]])       # animated: other rigid bodies still hit it
    full = full or 1.3 * max(1e-9, float(tension[0].max())) if tension.size else 1; cuts = {e["cut"]: e["t"] for e in sc["events"]}
    turn = lambda q, v: v + 2 * np.cross(q[:, 1:], np.cross(q[:, 1:], v) + q[:, :1] * v)
    for k, c in enumerate(sc["cables"]):
        A, B = (np.tile(np.array(bv(c["p" + s])), (F, 1)) if c[s] is None else P[:, at[c[s]]] + turn(Q[:, at[c[s]]], np.array(bv(c["p" + s]))) for s in "ab"); d = B - A; L = np.linalg.norm(d, axis=1); n = d / np.maximum(L, 1e-9)[:, None]; w = 1 + n[:, 2]; q = np.stack([w, -n[:, 1], n[:, 0], 0 * w], 1); q[w < 1e-9] = [0, 1, 0, 0]; q /= np.linalg.norm(q, axis=1, keepdims=True)
        for i in range(1, F): q[i] *= -1 if q[i] @ q[i - 1] < 0 else 1
        o = O[c["id"]]; r = o.forge.radius * np.where(np.arange(F) * sc["h"] >= cuts.get(c["id"], 1e9), 0, 1); curves(o, "location", (A + B) / 2); curves(o, "rotation_quaternion", q); curves(o, "scale", np.stack([r, r, np.where(r > 0, L, 0)], 1)); curves(o, "color", np.c_[colours(tension[:, k] / full), np.ones(F)])


# ---------------------------------------------------------------------------------------------------- talking to the engines
def forge_python(p):
    root = Path(bpy.path.abspath(p.root)).expanduser(); py = p.python or sys.executable
    if not (root / "forge/__main__.py").exists(): raise ValueError("Set the forge folder in the panel: the one that holds bench.py and forge/")
    return root, py


def solve(sc, engine, p, x3d=None):
    root, py = forge_python(p); d = Path(tempfile.mkdtemp(prefix="forge-")); (d / "in.json").write_text(json.dumps(sc)); out = x3d or str(d / "out.npz")
    r = subprocess.run([py, "-m", "forge", "x3d" if x3d else "solve", str(d / "in.json"), out, engine], cwd=root, capture_output=True, text=True, timeout=900)
    if r.returncode: raise ValueError((r.stderr or r.stdout).strip().splitlines()[-1][:300])
    if x3d: return r.stdout.strip().splitlines()[-1]
    z = np.load(out); return z["pose"], z["tension"], r.stdout.strip().splitlines()[-1]


class ForgeObject(bpy.types.PropertyGroup):
    is_rope: bpy.props.BoolProperty(); a: bpy.props.PointerProperty(type=bpy.types.Object, name="From"); b: bpy.props.PointerProperty(type=bpy.types.Object, name="To")
    pa: bpy.props.FloatVectorProperty(size=3, precision=4); pb: bpy.props.FloatVectorProperty(size=3, precision=4)
    rest: bpy.props.FloatProperty(name="Length", description="Length of the rope with nothing pulling on it", min=.001, default=1, unit="LENGTH", precision=4); k: bpy.props.FloatProperty(name="Stiffness", description="Newtons for each metre of stretch", min=1, default=4e4); c: bpy.props.FloatProperty(name="Damping", description="Newtons for each metre per second", min=0, default=20)
    group: bpy.props.StringProperty(name="Group"); cut_at: bpy.props.FloatProperty(name="Cut at", description="Seconds after the start. Below 0: never", default=-1); radius: bpy.props.FloatProperty(name="Drawn radius", min=.0005, default=.007, unit="LENGTH")
    ghost: bpy.props.BoolProperty(name="No collisions"); true_friction: bpy.props.FloatProperty(default=-1); size: bpy.props.FloatVectorProperty(size=3); v: bpy.props.FloatVectorProperty(size=3); w: bpy.props.FloatVectorProperty(size=3); solved: bpy.props.BoolProperty(); start: bpy.props.FloatVectorProperty(size=16)


class ForgeScene(bpy.types.PropertyGroup):
    root: bpy.props.StringProperty(name="Forge folder", subtype="DIR_PATH", default=os.environ.get("X3D_FORGE", "")); python: bpy.props.StringProperty(name="Python", description="A Python that has the engines installed. Empty: Blender's own", subtype="FILE_PATH", default=os.environ.get("X3D_FORGE_PYTHON", ""))
    engine: bpy.props.EnumProperty(name="Engine", items=ENGINES, default="box3d"); inner: bpy.props.IntProperty(name="Inner steps", description="Physics steps in every frame. Stiff ropes need 16", min=1, max=64, default=16); seconds: bpy.props.FloatProperty(name="Seconds", min=.1, default=6)
    stages: bpy.props.IntProperty(name="Storeys", min=1, max=5, default=3); spare: bpy.props.BoolProperty(name="Spare ropes", description="Twelve more ropes on three storeys. No single cut brings it down", default=True); jumper: bpy.props.FloatProperty(name="Jumper kg", min=0, default=75); report: bpy.props.StringProperty()


class Say:
    bl_options = {"REGISTER", "UNDO"}
    def execute(self, ctx):
        try: self.report({"INFO"}, self.go(ctx, ctx.scene.forge) or "Done"); return {"FINISHED"}
        except (ValueError, subprocess.TimeoutExpired, OSError) as e: self.report({"ERROR"}, str(e)); return {"CANCELLED"}


class FORGE_OT_tower(Say, bpy.types.Operator):
    """Add a balanced tensegrity tower: struts that never touch, held up by ropes"""
    bl_idname, bl_label = "forge.tower", "Add tensegrity tower"
    def go(self, ctx, p):
        root, py = forge_python(p); code = "import sys,json; from forge import cases as C; a=json.loads(sys.argv[1]); print(json.dumps(C.tower('soft',stages=a[0],spare=a[1],jumper=a[2],feet='pinned',substeps=16,seconds=a[3])))"
        r = subprocess.run([py, "-c", code, json.dumps([p.stages, int(p.spare), p.jumper, p.seconds])], cwd=root, capture_output=True, text=True, timeout=300)
        if r.returncode: raise ValueError(r.stderr.strip().splitlines()[-1][:300])
        sc = json.loads(r.stdout.strip().splitlines()[-1]); build(sc); return f"{len(sc['cables'])} ropes, {sum(b['shape'] == 'capsule' for b in sc['bodies'])} struts"


class FORGE_OT_rope(Say, bpy.types.Operator):
    """Stretch a rope between the two selected rigid bodies, from middle to middle. Edit where it holds in the panel"""
    bl_idname, bl_label = "forge.rope", "Rope between two bodies"
    def go(self, ctx, p):
        s = [o for o in ctx.selected_objects if o.rigid_body]
        if len(s) != 2: raise ValueError("Select exactly two rigid bodies")
        a, b = s; o = rope(f"Rope {a.name} {b.name}", a, b, (0, 0, 0), (0, 0, 0), max(.001, (a.location - b.location).length), 4e4, 20); return o.name


class FORGE_OT_solve(Say, bpy.types.Operator):
    """Solve the rigid bodies and ropes with the chosen engine and bring the motion back as keyframes"""
    bl_idname, bl_label = "forge.solve", "Solve and bake"
    def go(self, ctx, p):
        s = ctx.scene; s.frame_set(1); sc = collect(s, p.seconds, p.inner); pose, T, say = solve(sc, p.engine, p); bake(sc, pose, T); s.frame_start, s.frame_end = 1, len(pose); s.frame_set(1); p.report = say; return say


class FORGE_OT_export(Say, bpy.types.Operator):
    """Solve and write an X3D 4.0 file that plays in any X3D viewer and still holds the bodies, joints and ropes"""
    bl_idname, bl_label = "forge.export_x3d", "Solve and export X3D"
    filepath: bpy.props.StringProperty(subtype="FILE_PATH", default="forge.x3d")
    def invoke(self, ctx, e): ctx.window_manager.fileselect_add(self); return {"RUNNING_MODAL"}
    def go(self, ctx, p): ctx.scene.frame_set(1); return solve(collect(ctx.scene, p.seconds, p.inner), p.engine, p, x3d=str(Path(bpy.path.abspath(self.filepath)).with_suffix(".x3d").resolve()))


class FORGE_PT_panel(bpy.types.Panel):
    bl_label, bl_idname, bl_space_type, bl_region_type, bl_category = "Forge physics", "FORGE_PT_panel", "VIEW_3D", "UI", "Forge"
    def draw(self, ctx):
        L, p, o = self.layout, ctx.scene.forge, ctx.object; L.use_property_split = True; b = L.box(); b.label(text="Build")
        for k in ("stages", "spare", "jumper"): b.prop(p, k)
        b.operator("forge.tower", icon="MOD_LATTICE"); b.operator("forge.rope", icon="CURVE_PATH")
        if o and o.forge.is_rope:
            b = L.box(); b.label(text=o.name, icon="CURVE_PATH")
            for k in ("a", "b", "pa", "pb", "rest", "k", "c", "cut_at", "radius"): b.prop(o.forge, k)
        elif o and o.rigid_body: b = L.box(); b.label(text=o.name, icon="RIGID_BODY"); b.prop(o.forge, "v", text="Start speed"); b.prop(o.forge, "ghost")
        b = L.box(); b.label(text="Solve")
        for k in ("engine", "inner", "seconds"): b.prop(p, k)
        b.operator("forge.solve", icon="PLAY"); b.operator("forge.export_x3d", icon="EXPORT")
        if p.report: b.label(text=p.report)
        b = L.box(); b.label(text="Setup"); b.prop(p, "root"); b.prop(p, "python")


CLASSES = (ForgeObject, ForgeScene, FORGE_OT_tower, FORGE_OT_rope, FORGE_OT_solve, FORGE_OT_export, FORGE_PT_panel)


def register():
    for c in CLASSES: bpy.utils.register_class(c)
    bpy.types.Object.forge = bpy.props.PointerProperty(type=ForgeObject); bpy.types.Scene.forge = bpy.props.PointerProperty(type=ForgeScene)


def unregister():
    del bpy.types.Object.forge, bpy.types.Scene.forge
    for c in reversed(CLASSES): bpy.utils.unregister_class(c)
