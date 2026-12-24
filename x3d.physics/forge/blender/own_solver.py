#!/usr/bin/env python3
"""python blender/own_solver.py: Blender's own rigid body world on the two cases it can express, against the same answers and limits.

The towers and the bungee cannot be put to it: its springs also push, and act along fixed axes instead of along the rope."""
import json, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(HERE), str(HERE / "blender")]
import bpy, numpy as np  # noqa: E402
import bench, x3d_forge as F  # noqa: E402
from forge import cases as C, engines as E  # noqa: E402

out = []
for case, inner in (("chain", 4), ("chain", 16), ("crates", 4), ("crates", 16)):
    mk, judge = C.CASES[case]; sc = mk(substeps=inner); bpy.ops.wm.read_factory_settings(use_empty=True); F.register(); O = F.build(sc); s = bpy.context.scene; s.rigidbody_world.substeps_per_frame = inner; s.rigidbody_world.solver_iterations = 50; s.rigidbody_world.point_cache.frame_end = s.frame_end + 5
    bpy.context.view_layer.update(); pose = []; t = time.time()
    for f in range(1, sc["steps"] + 2):
        s.frame_set(f); pose.append([[*F.pv(M.translation), *F.pq(M.to_quaternion())] for M in (O[b["id"]].matrix_world for b in sc["bodies"])])
    ms = 1000 * (time.time() - t) / len(pose); P = np.array(pose); r = E.run("box3d", mk(substeps=inner)); r.pose = P[:len(r.pose)] if len(r.pose) == len(P) else P[1:len(r.pose) + 1]; m = {k: float(v) for k, v in judge(r).items()}; out.append(dict(case=case, engine="blender", version=bpy.app.version_string, inner_steps=inner, measured=m, fails=bench.verdict(case, m), ms_per_frame=round(ms, 3))); print(out[-1], flush=True); F.unregister()
json.dump(out, open(HERE / "results/blender-own.json", "w"), indent=1)
