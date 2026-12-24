#!/usr/bin/env python3
"""python blender/film.py still|frames OUT [--from A --to B] : the trampoline tower losing its ropes, rendered in Blender (Cycles, CPU)."""
import argparse, math, sys
from pathlib import Path
HERE = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(HERE), str(HERE / "blender")]
import bpy, numpy as np  # noqa: E402
from mathutils import Vector  # noqa: E402
import x3d_forge as F  # noqa: E402
from forge import cases as C, engines as E  # noqa: E402

CUTS = ["L3", "L4", "D4", "D5", "X3", "X4", "V4", "D6"]; FPS = 30


def show(seconds=14.0): return C.tower("soft", seconds=seconds, substeps=16, spare=1, feet="pinned", jumper=75.0, cut=[(4 + 1.1 * i, c) for i, c in enumerate(CUTS)])


def stage(sc, r):
    bpy.ops.wm.read_factory_settings(use_empty=True); F.register(); O = F.build(sc); F.bake(sc, r.pose, r.tension()); s = bpy.context.scene; s.rigidbody_world.enabled = False              # the motion is baked; do not solve it again behind the picture
    fl = O["floor"]; m = F.material("Stage", (.105, .115, .14), .55); fl.data.materials.clear(); fl.data.materials.append(m); fl.scale = (30, 30, 1)
    for o in s.objects:
        if o.forge.is_rope: o.forge.radius = .011
    for c in sc["cables"]:                                                                    # a little thicker, so the film reads at phone size
        for f in O[c["id"]].animation_data.action.layers[0].strips[0].channelbags[0].fcurves:
            if f.data_path == "scale" and f.array_index < 2: xy = np.empty(2 * len(f.keyframe_points)); f.keyframe_points.foreach_get("co", xy); xy[1::2] *= 1.6 if c["group"] != "J" else 1.2; f.keyframe_points.foreach_set("co", xy)
    w = bpy.data.worlds.new("w"); s.world = w; w.use_nodes = True; w.node_tree.nodes["Background"].inputs[0].default_value = (.006, .0075, .011, 1); w.node_tree.nodes["Background"].inputs[1].default_value = 1
    def area(p, to, power, size, col): l = bpy.data.lights.new("l", "AREA"); l.energy = power; l.size = size; l.color = col; o = bpy.data.objects.new("l", l); s.collection.objects.link(o); o.location = p; o.rotation_euler = (Vector(to) - Vector(p)).to_track_quat("-Z", "Y").to_euler()
    sun = bpy.data.lights.new("fill", "SUN"); sun.energy = .35; sun.angle = .5; o = bpy.data.objects.new("fill", sun); s.collection.objects.link(o); o.rotation_euler = (.5, .3, 0)
    area((-4, -4.5, 6.5), (0, 0, 1.6), 620, 2.5, (1, .95, .88)); area((5, -1.5, 3.2), (0, 0, 2), 230, 2, (.62, .78, 1)); area((1.5, 5.5, 5), (0, 0, 2), 520, 2.5, (.85, .92, 1))
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); s.collection.objects.link(cam); s.camera = cam; cam.data.lens = 40
    for f in range(1, len(r.pose) + 1, 12): a = math.radians(-100 + 32 * f / len(r.pose)); cam.location = (9.4 * math.cos(a), 9.4 * math.sin(a), 2.3); cam.rotation_euler = (Vector((0, 0, 1.95)) - cam.location).to_track_quat("-Z", "Y").to_euler(); cam.keyframe_insert("location", frame=f); cam.keyframe_insert("rotation_euler", frame=f)
    s.render.engine = "CYCLES"; s.cycles.device = "CPU"; s.cycles.samples = 12; s.cycles.use_denoising = True; s.cycles.max_bounces = 2; s.cycles.use_adaptive_sampling = True; s.render.use_persistent_data = True; s.render.resolution_x, s.render.resolution_y = 854, 480; s.view_settings.view_transform = "AgX"; s.view_settings.look = "AgX - Medium High Contrast"; s.render.image_settings.file_format = "JPEG"; s.render.image_settings.quality = 95; return s


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("what"); a.add_argument("out"); a.add_argument("--from", dest="a", type=int, default=0); a.add_argument("--to", dest="b", type=int, default=0); a.add_argument("--threads", type=int, default=0); a = a.parse_args(); out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    sc = show(); r = E.run("box3d", sc); s = stage(sc, r); step = round(60 / FPS); frames = [30, 560] if a.what == "still" else range(a.a, min(a.b or 10 ** 9, len(r.pose) // step))
    if a.threads: s.render.threads_mode = "FIXED"; s.render.threads = a.threads
    for f in frames:
        p = out / (f"still{f:04d}.jpg" if a.what == "still" else f"f{f:04d}.jpg")
        if p.exists() and a.what != "still": continue
        s.frame_set(f if a.what == "still" else 1 + f * step); s.render.filepath = str(p); bpy.ops.render.render(write_still=True)
