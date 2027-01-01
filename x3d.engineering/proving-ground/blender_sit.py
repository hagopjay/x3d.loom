"""Blender's own rigid bodies sit the exam too:  python blender_sit.py scenes/wrench.x3d [frames a second] [inner steps]

Blender offers no way to type in a first speed, so a body that starts moving is carried for four frames and let go."""
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from exam.engines import motor  # noqa: E402
from exam.judge import ask, mark  # noqa: E402
from exam.scene import Shape, qmul, read, rot, turn  # noqa: E402

CARRY = 4


def run(sc, fps=120, inner=20):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.fps = fps
    s.gravity = sc.gravity                       # the scene keeps y up; only the camera would mind
    bpy.ops.rigidbody.world_add()
    w = s.rigidbody_world
    w.collection = bpy.data.collections.new("bodies")
    w.substeps_per_frame, w.solver_iterations = inner, 100
    n = int(round(sc.seconds * fps))
    w.point_cache.frame_start, w.point_cache.frame_end = 1, n + CARRY + 2
    s.frame_start, s.frame_end = 1, n + CARRY + 2
    obs, made = [], []
    for b in sc.bodies:
        shapes = b.shapes
        if b.mass and len(shapes) > 1:           # Blender works inertia out from the shape, so the box that has this very inertia stands in
            I = np.array(b.inertia)
            shapes = [Shape("box", np.sqrt(12 * (I.sum() / 2 - I) / b.mass).tolist())]
        for k, x in enumerate(shapes or [Shape("box", [.1, .1, .1])]):
            me = bpy.data.meshes.new(b.name)
            if x.kind == "box":
                h = np.array(x.size) / 2
                v = np.array([[i, j, l] for i in (-1, 1) for j in (-1, 1) for l in (-1, 1)]) * h
                f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
            elif x.kind == "hull":
                v, f = np.array(x.size), x.faces
            else:
                a = np.linspace(0, 2 * math.pi, 48, endpoint=False)
                if x.kind == "sphere":
                    v = np.concatenate([[[x.size[0] * math.sin(p) * math.cos(q), x.size[0] * math.cos(p), x.size[0] * math.sin(p) * math.sin(q)] for q in a] for p in np.linspace(0, math.pi, 24)])
                else:
                    v = np.concatenate([[[x.size[0] * math.cos(q), y, x.size[0] * math.sin(q)] for q in a] for y in (-x.size[1] / 2, x.size[1] / 2)])
                f = []
            me.from_pydata(v.tolist(), [], f)
            o = bpy.data.objects.new(b.name, me)
            w.collection.objects.link(o)
            s.collection.objects.link(o)
            q = qmul(b.q, x.q)
            o.rotation_mode = "QUATERNION"
            o.location = np.add(b.p, rot(b.q, x.p))
            o.rotation_quaternion = (q[3], *q[:3])
            r = o.rigid_body
            r.type = "ACTIVE" if b.mass else "PASSIVE"
            r.collision_shape = {"box": "BOX", "sphere": "SPHERE", "cylinder": "CYLINDER", "hull": "CONVEX_HULL"}[x.kind] if x.kind != "cylinder" else "CONVEX_HULL"
            r.friction, r.restitution = sc.friction ** .5, 0      # Bullet multiplies the pair
            r.use_margin, r.collision_margin = True, 0.0
            r.linear_damping = r.angular_damping = 0
            r.use_deactivation = False
            if not b.shapes:
                r.collision_collections = [False] * 19 + [True]
            if b.path is not None:
                r.kinematic = True
                for fr in range(1, n + CARRY + 2):
                    o.location = motor(b, max(0, fr - CARRY) / fps)
                    o.keyframe_insert("location", frame=fr)
            if b.mass:
                r.mass = b.mass
                for fr in range(1, CARRY + 2):
                    dt = (fr - CARRY) / fps
                    o.location = np.add(b.p, np.multiply(b.v, dt))
                    W = np.linalg.norm(b.w)
                    qq = qmul(turn(np.array(b.w) / W, W * dt), b.q) if W else np.array(b.q)
                    o.rotation_quaternion = (qq[3], *qq[:3])
                    o.keyframe_insert("location", frame=fr)
                    o.keyframe_insert("rotation_quaternion", frame=fr)
                r.kinematic = True
                r.keyframe_insert("kinematic", frame=1)
                r.keyframe_insert("kinematic", frame=CARRY)
                r.kinematic = False
                r.keyframe_insert("kinematic", frame=CARRY + 1)
                obs.append(o)
            elif k == 0:
                obs.append(None)
            if k == 0:
                made.append(o)
    index = {b.name: i for i, b in enumerate(sc.bodies)}
    for j in sc.joints:
        e = bpy.data.objects.new("joint", None)
        s.collection.objects.link(e)
        e.location = j.at
        bpy.context.view_layer.objects.active = e
        e.select_set(True)
        bpy.ops.rigidbody.constraint_add(type="POINT")
        c = e.rigid_body_constraint
        c.object1, c.object2 = made[index[j.a]], made[index[j.b]]
        c.disable_collisions = True
    P = np.array([[[*b.p, *b.q] for b in sc.bodies]] * (n + 1), float)
    for i, b in enumerate(sc.bodies):
        if b.path is not None:
            P[:, i, :3] = [motor(b, k / fps) for k in range(n + 1)]
    dep = bpy.context.evaluated_depsgraph_get()
    for fr in range(1, n + CARRY + 1):
        s.frame_set(fr)
        if fr >= CARRY:
            for i, o in enumerate(obs):
                if o:
                    p, q, _ = o.evaluated_get(dep).matrix_world.decompose()
                    P[fr - CARRY, i] = [*p, q.x, q.y, q.z, q.w]
    return np.arange(n + 1) / fps, P


if __name__ == "__main__":
    f, fps, inner = sys.argv[1], int((sys.argv + [0, 0])[2] or 120), int((sys.argv + [0, 0, 0])[3] or 20)
    sc = read(f)
    t, P = run(sc, fps, inner)
    print(json.dumps([{"file": Path(f).name, "engine": "blender", "step": 1 / fps / inner, "question": e.name, "measured": g, "expected": e.expected, "tolerance": e.tolerance, "unit": e.unit, "rule": e.rule, "pass": mark(e, g)} for e, g in ask(sc, t, P)]))
