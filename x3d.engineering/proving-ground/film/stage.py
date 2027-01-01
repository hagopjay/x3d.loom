"""Pictures of the film:  python film/stage.py SET PART OF DATA OUT [frame numbers for stills]

The moving things are the scenes/*.x3d files, opened by our Blender add-on and moved by the motion recorded in them. Masts, columns, ropes,
people and lights are scenery added here."""
import importlib.util
import math
import os
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import plan  # noqa: E402

SET, PART, OF, DATA, OUT = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), Path(sys.argv[4]), Path(sys.argv[5])
ONLY = [int(x) for x in sys.argv[6:]]
bpy.ops.wm.read_factory_settings(use_empty=True)
src = Path(os.environ.get("X3D_BLENDER_IO", Path.home() / "r/x3d-blender-io")) / "source"
spec = importlib.util.spec_from_file_location("x3d_blender_io", src / "__init__.py", submodule_search_locations=[str(src)])
addon = sys.modules["x3d_blender_io"] = importlib.util.module_from_spec(spec)
spec.loader.exec_module(addon)
addon.register()

YUP = Matrix.Rotation(math.pi / 2, 4, "X")
UP = lambda x, y, z: Vector((x, -z, y))
lin = lambda h: [(int(h[i:i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4)]
MATS = {}


def mat(name, colour, rough=.42, metal=0.0, alpha=1.0, glow=0.0):
    if name in MATS:
        return MATS[name]
    m = MATS[name] = bpy.data.materials.new(name)
    m.use_nodes = True
    n = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs
    n["Base Color"].default_value = (*(lin(colour) if isinstance(colour, str) else colour), 1)
    n["Roughness"].default_value, n["Metallic"].default_value, n["Alpha"].default_value = rough, metal, alpha
    if glow:
        n["Emission Color"].default_value, n["Emission Strength"].default_value = (*lin(colour), 1), glow
    return m


BLUE, ORANGE, GREEN, YELLOW = "257de0", "f47230", "00b894", "ffbf2b"
GREY, DARK, PALE, STEEL = "c9ced6", "3b414d", "eef0f4", "9aa3b0"


def add(o, m=None, parent=None):
    if o.name not in bpy.context.collection.objects:
        bpy.context.collection.objects.link(o)
    if m:
        o.data.materials.clear()
        o.data.materials.append(m)
    if parent:
        o.parent = parent
    return o


def mesh(name, v, f, m=None, smooth=False):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(map(float, x)) for x in v], [], [tuple(map(int, x)) for x in f])
    if smooth:
        me.shade_smooth()
    return add(bpy.data.objects.new(name, me), m)


def box(p, size, m, name="box"):
    """Centre and size with y up, as in the X3D files."""
    x, y, z = (s / 2 for s in size)
    v = [UP(p[0] + a * x, p[1] + b * y, p[2] + c * z) for a in (-1, 1) for b in (-1, 1) for c in (-1, 1)]
    return mesh(name, v, [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)], m)


ROD = None


def rod(m, r=.03):
    """A unit rod to be stretched between two points by `span`."""
    global ROD
    if ROD is None:
        a = np.linspace(0, 2 * math.pi, 14, endpoint=False)
        ROD = np.concatenate([np.stack([np.cos(a), np.sin(a), 0 * a + z], 1) for z in (0, 1)])
    n = 14
    o = mesh("rod", ROD, [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)] + [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))], m)
    o.data.shade_smooth()
    o.data.set_sharp_from_angle(angle=.9)
    o["r"] = r
    return o


def span(o, a, b):
    a, b = Vector(a), Vector(b)
    d = b - a
    o.matrix_world = Matrix.Translation(a) @ (d.to_track_quat("Z", "Y").to_matrix().to_4x4()) @ Matrix.Diagonal((o["r"], o["r"], max(d.length, 1e-5), 1))


def ball(p, r, m):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=r, location=UP(*p))
    o = bpy.context.object
    o.data.materials.append(m)
    o.data.shade_smooth()
    return o


def piece(name):
    from exam.scene import read, rot
    for b in read(HERE.parent / "scenes" / f"{name}.x3d").bodies:
        v, f = [], []
        for s in b.shapes:
            if s.kind == "sphere":
                a = np.linspace(0, 2 * math.pi, 40, endpoint=False)
                n = len(v)
                v += [[s.size[0] * math.sin(p) * math.cos(q), s.size[0] * math.cos(p), s.size[0] * math.sin(p) * math.sin(q)] for p in np.linspace(0, math.pi, 21) for q in a]
                f += [[n + i * 40 + j, n + i * 40 + (j + 1) % 40, n + (i + 1) * 40 + (j + 1) % 40, n + (i + 1) * 40 + j] for i in range(20) for j in range(40)]
            else:
                n = len(v)
                h = np.array(s.size) / 2
                v += [list(np.add(s.p, rot(s.q, h * [i, j, k]))) for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)]
                f += [[n + i for i in q] for q in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3))]
        mesh(b.name, v, f)["x3d_def"] = b.name


def bring(name, colours, light=False):
    """Open the X3D file, keep what it draws, and hand back its named parts. colours: name -> material, longest beginning wins."""
    if light:                                    # thousands of pieces: the add-on would make an object of each, so read them here
        piece(name)
    else:
        bpy.ops.import_scene.x3d(filepath=str(HERE.parent / "scenes" / f"{name}.x3d"))
    z = np.load(DATA / f"{name}.npz") if (DATA / f"{name}.npz").exists() else None
    names = list(z["names"])
    top = {}
    for o in list(bpy.data.objects):
        if o.parent is None and o.get("x3d_def") in names:
            top[o["x3d_def"]] = o
    keep = {c for o in top.values() for c in (o, *o.children_recursive)} | {C}
    for o in list(bpy.data.objects):
        if o not in keep:
            bpy.data.objects.remove(o)
    for n, o in top.items():
        k = max((c for c in colours if n.startswith(c)), key=len, default=None)
        for c in (o, *o.children_recursive):
            c.animation_data_clear()
            if c.rigid_body:
                bpy.context.view_layer.objects.active = c
                bpy.ops.rigidbody.object_remove()
            if c.type == "MESH":
                c.data.materials.clear()
                c.data.materials.append(colours[k] if k is not None else mat("grey", GREY))
                c.data.shade_smooth()
                c.data.set_sharp_from_angle(angle=.6)
        o.rotation_mode = "QUATERNION"
    return top, z["t"], z["P"], names


def pose(o, p, extra=None):
    q = Quaternion((p[6], p[3], p[4], p[5]))
    M = YUP @ Matrix.Translation(Vector(p[:3])) @ q.to_matrix().to_4x4()
    o.matrix_world = (extra @ M) if extra is not None else M


def at(t, T, P):
    """Pose between two recorded moments."""
    k = int(np.clip(np.searchsorted(T, t) - 1, 0, len(T) - 2))
    u = float(np.clip((t - T[k]) / (T[k + 1] - T[k]), 0, 1))
    a, b = P[k].astype(float), P[k + 1].astype(float).copy()
    b[:, 3:] *= np.where((a[:, 3:] * b[:, 3:]).sum(1) < 0, -1, 1)[:, None]
    c = a + u * (b - a)
    c[:, 3:] /= np.linalg.norm(c[:, 3:], axis=1, keepdims=True)
    return c


# ------------------------------------------------------------------------------------------------------------------ light and camera
sc = bpy.context.scene
W = sc.world = bpy.data.worlds.new("w")
W.use_nodes = True
bg = next(n for n in W.node_tree.nodes if n.type == "BACKGROUND")
bg.inputs[0].default_value, bg.inputs[1].default_value = (.72, .82, .95, 1), .55
sky, pick, path_ = (W.node_tree.nodes.new(k) for k in ("ShaderNodeBackground", "ShaderNodeMixShader", "ShaderNodeLightPath"))
sky.inputs[0].default_value = (.78, .87, .97, 1)
end_ = next(n for n in W.node_tree.nodes if n.type == "OUTPUT_WORLD")
for a, b in ((path_.outputs["Is Camera Ray"], pick.inputs[0]), (bg.outputs[0], pick.inputs[1]), (sky.outputs[0], pick.inputs[2]), (pick.outputs[0], end_.inputs[0])):
    W.node_tree.links.new(a, b)


def floor(y=0.0, size=4000, colour=(.55, .58, .63)):
    bpy.ops.mesh.primitive_plane_add(size=size, location=(0, 0, y))
    bpy.context.object.data.materials.append(mat("floor", colour, .75))


def sun(d=(-.45, -1, -.5), e=2.3, angle=.06):
    l = bpy.data.lights.new("sun", "SUN")
    l.energy, l.angle = e, angle
    o = add(bpy.data.objects.new("sun", l))
    o.rotation_euler = UP(*d).to_track_quat("-Z", "Y").to_euler()


cam = bpy.data.cameras.new("c")
C = add(bpy.data.objects.new("c", cam))
sc.camera, cam.lens, cam.clip_end = C, 45, 9000


def look(eye, to, lens=45, roll=0.0):
    C.location = UP(*eye)
    q = (UP(*to) - UP(*eye)).to_track_quat("-Z", "Y")
    C.rotation_euler = (q.to_matrix() @ Matrix.Rotation(roll, 3, "Z")).to_euler()
    cam.lens = lens


mix = lambda a, b, u: tuple(np.add(a, np.multiply(np.subtract(b, a), u)))
r = sc.render
r.engine, sc.cycles.device, sc.cycles.samples = "CYCLES", "CPU", 4
sc.cycles.use_denoising, sc.cycles.denoising_quality, sc.cycles.denoising_prefilter = True, "FAST", "NONE"
sc.cycles.max_bounces, sc.cycles.transparent_max_bounces = 3, 4
r.resolution_x, r.resolution_y, r.threads_mode, r.threads = 854, 480, "FIXED", 2
r.use_persistent_data, r.image_settings.file_format, r.image_settings.quality = True, "JPEG", 93
sc.view_settings.view_transform = "Standard"


# ------------------------------------------------------------------------------------------------------------------ the sets
def balls():
    c = {"cycloid-track": mat("t1", PALE, .5), "circle-track": mat("t2", GREY, .5)}
    c.update({f"{k}-ball{i}": mat(f"b{i}", h, .25) for k in ("cycloid", "circle") for i, h in enumerate((YELLOW, ORANGE, BLUE, GREEN))})
    top, T, P, names = bring("tautochrone", c, True)
    floor(-.35)
    sun()
    extra = []
    posts = mat("post", STEEL, .4, .6)
    for z0 in (0, -2.4):
        for a in (.86, .42):
            x, y = (2 * a + math.sin(2 * a), 1 - math.cos(2 * a)) if not z0 else (4 * math.sin(a), 4 - 4 * math.cos(a))
            x, y = x + .17 * math.sin(a), y - .17 * math.cos(a)
            for i in range(4):
                for s in (-1, 1):
                    late = rod(posts, .022)
                    span(late, UP(s * x, -.35, z0 - .5 * i), UP(s * x, y, z0 - .5 * i))
                    if z0:
                        extra.append(late)
    line = box((0, -.33, -1.95), (.035, .02, 5.0), mat("line", "d62839", .5, glow=.4))
    del line

    def show(s):
        p = at(s["t"], T, P)
        for i, n in enumerate(names):
            pose(top[n], p[i])
            hide = n.startswith("circle") and not s["set"]
            for q in (top[n], *top[n].children_recursive):
                q.hide_render = hide
        for q in extra:
            q.hide_render = not s["set"]
        a = -.55 + 1.0 * s["cam"]
        back = 1.0 if s["set"] else 0
        look((8.6 * math.sin(a) * .8, 4.3 + .6 * back, 7.4 + .6 * back), (0, .55, -.9 - .9 * back), 40)
    return show


def wrench():
    top, T, P, names = bring("wrench", {"wrench": mat("w", ORANGE, .3)})
    floor(-.4)
    sun()
    arrow = rod(mat("L", BLUE, .3), .012)
    span(arrow, UP(0, .62, 0), UP(0, 1.68, 0))
    bpy.ops.mesh.primitive_cone_add(radius1=.04, depth=.11, location=UP(0, 1.73, 0))
    bpy.context.object.data.materials.append(MATS["L"])
    ends = [ball((0, 0, 0), .052, mat("red", "d62839", .3)), ball((0, 0, 0), .052, mat("grn", GREEN, .3))]
    from exam.scene import rot

    def show(s):
        p = at(s["t"], T, P)
        pose(top["wrench"], p[names.index("wrench")])
        q = p[0]
        for o, x in zip(ends, (-.3, .3)):
            o.location = UP(*(q[:3] + rot(q[3:], np.array([x, -.0705, 0]))))
        a = .3 + .8 * s["cam"]
        look((2.35 * math.sin(a), 2.05, 2.35 * math.cos(a)), (0, 1.13, 0), 45)
    return show


def dominoes():
    c = {"floor": mat("floor", (.55, .58, .63), .75)}
    c.update({f"small{i}": mat(f"s{i % 2}", (ORANGE, YELLOW)[i % 2], .35) for i in range(24)})
    c.update({f"big{i}": mat(f"g{i % 2}", (BLUE, GREEN)[i % 2], .35) for i in range(24)})
    top, T, P, names = bring("dominoes", c)
    floor(-.21)
    sun()
    from exam.scene import rot
    tip = {}
    for tag, k in (("small", 1), ("big", 4)):    # where the wave is at each moment, as a straight line
        w = []
        for i in range(3, 22):
            up = rot(P[:, names.index(f"{tag}{i}"), 3:], np.array([0, 1.0, 0]))[:, 1]
            w.append((T[np.argmax(up < math.cos(.17))], i * .275 * k))
        tip[tag] = np.polyfit(*zip(*w), 1)

    def show(s):
        if not s["split"]:
            p = at(s["t"], T, P)
            for i, n in enumerate(names):
                pose(top[n], p[i])
            x = max(2.6, float(np.polyval(tip["big"], s["t"])))
            look((x - 4.5, 4.4, 12.5), (x + .6, .75, 0), 34)
            return None
        views = []
        for k, tag in ((1, "small"), (4, "big")):
            p = at(s["t"] * (.5 if k == 1 else 1), T, P)
            for i, n in enumerate(names):
                pose(top[n], p[i])
            x = max(.3 * k, float(np.polyval(tip[tag], s["t"] * (.5 if k == 1 else 1))))
            z = 3.0 if k == 1 else -1.5
            views.append(((x - .55 * k, .8 * k, z + 2.0 * k), (x + .02 * k, .2 * k, z), tag))
            if k == 1:
                small = p
        return [(small, views[0]), (p, views[1])]

    def half(state):
        p, (eye, to, tag) = state
        for i, n in enumerate(names):
            pose(top[n], p[i])
            for q in (top[n], *top[n].children_recursive):
                q.hide_render = n.startswith("big" if tag == "small" else "small")
        look(eye, to, 40)

    show.half = half
    show.clear = lambda: [setattr(q, "hide_render", False) for o in top.values() for q in (o, *o.children_recursive)]
    return show


def arch():
    z = np.load(DATA / "arch.npz")
    bpy.ops.import_scene.x3d(filepath=str(HERE.parent / "scenes" / "arch-falls.x3d"))
    parts = {o["x3d_def"]: o for o in bpy.data.objects if o.parent is None and str(o.get("x3d_def", "")).startswith("stone") and o["x3d_def"][5:].isdigit()}
    keep = {q for o in parts.values() for q in (o, *o.children_recursive)} | {C}
    for o in list(bpy.data.objects):
        if o not in keep:
            bpy.data.objects.remove(o)
    for n, o in parts.items():
        i = int(n[5:])
        o.rotation_mode = "QUATERNION"
        for q in (o, *o.children_recursive):
            q.animation_data_clear()
            if q.rigid_body:
                bpy.context.view_layer.objects.active = q
                bpy.ops.rigidbody.object_remove()
            if q.type == "MESH":
                q.data.materials.clear()
                q.data.materials.append(mat("key", ORANGE, .7) if i == 6 else mat(f"st{i % 2}", ("d9c9a8", "c9b48d")[i % 2], .85))
                b = q.modifiers.new("b", "BEVEL")
                b.width, b.segments = .02, 2
    table = box((0, -.11, 0), (9, .22, 3.2), mat("table", DARK, .5))
    floor(-2.2)
    sun((-.35, -1, -.65))
    pivot = ball((0, -.35, 0), .28, mat("piv", STEEL, .3, .7))
    leg = box((0, -1.35, 0), (.5, 1.8, .9), mat("leg", GREY, .5))
    del pivot, leg
    pts = 14
    tube = [rod(mat("red", "e01e37", .4, glow=.6), .035) for _ in range(pts - 1)]
    dots = [ball((0, 0, 0), .06, MATS["red"]) for _ in range(pts)]

    def show(s):
        t = s["t"]
        lean = min(t * .5, 60)
        R = YUP @ Matrix.Rotation(-math.radians(lean), 4, "Z") @ YUP.inverted()
        p = at(t, z["t"], z["P"])
        for n, o in parts.items():
            pose(o, p[int(n[5:]) + 1], R)
        table.matrix_world = R
        k = int(np.argmin(abs(z["at"] - lean)))
        L = z["line"][k]
        on = bool(s["line"]) and lean <= z["limit"] + .02
        q = [R @ UP(x, y, .47) for x, y in L]
        for i, o in enumerate(tube):
            o.hide_render = not on
            span(o, q[i], q[i + 1])
        for i, o in enumerate(dots):
            edge = z["share"][k][i]
            o.hide_render = not (on and (edge < .02 or edge > .98) and lean > 12.6)
            o.location = q[i]
        a = -.35 + .7 * s["cam"]
        look((7.9 * math.sin(a), 2.0, 7.9 * math.cos(a)), (.2, .85, 0), 45)
    return show


def crane():
    c = {f"{n}-{p}": mat(f"{n}-{p}", (h if p == "panel" else DARK), .45) for n, h in (("plain", ORANGE), ("shaped", GREEN), ("mistuned", BLUE)) for p in ("panel", "trolley")}
    top, T, P, names = bring("crane", c)
    floor(0)
    sun((-.5, -1, -.45))
    st, conc = mat("jib", YELLOW, .4), mat("conc", "d5d8dd", .8)
    ropes = {}
    for k, n in enumerate(("plain", "shaped", "mistuned")):
        z = -7.0 * k
        for y, dz in ((24.45, -.45), (24.45, .45), (25.55, 0)):
            span(rod(st, .07), UP(-7, y, z + dz), UP(18.5, y, z + dz))
        for i in range(24):
            x = -7 + i * 25.5 / 24
            w = 25.5 / 24
            for dz in (-.45, .45):
                span(rod(st, .04), UP(x, 24.45, z + dz), UP(x + w / 2, 25.55, z))
                span(rod(st, .04), UP(x + w / 2, 25.55, z), UP(x + w, 24.45, z + dz))
        for dx in (-.55, .55):
            for dz in (-.55, .55):
                span(rod(st, .08), UP(-4 + dx, 0, z + dz), UP(-4 + dx, 26.6, z + dz))
        for i in range(17):
            y = i * 1.5
            for a, b in (((-.55, -.55), (.55, -.55)), ((-.55, .55), (.55, .55)), ((-.55, -.55), (-.55, .55)), ((.55, -.55), (.55, .55))):
                s_ = 1 if i % 2 else -1
                span(rod(st, .035), UP(-4 + a[0] * s_, y, z + a[1] * s_), UP(-4 + b[0] * s_, y + 1.5, z + b[1] * s_))
        box((-6.2, 23.9, z), (1.6, 1.3, 1.2), mat("weight", GREY, .7))
        ropes[n] = [rod(mat("rope", DARK, .4), .035) for _ in range(2)]
        for y in (0, 3.2):                       # the storey the panel is meant for
            box((14, y + .1, z), (5.0, .2, 4.2), conc)
        for x in (11.7, 16.3):
            for dz in (-1.9, 1.9):
                box((x, 1.7, z + dz), (.3, 3.0, .3), conc)
        for x in (14 - 1.75, 14 + 1.75):         # posts either side of the place it must go
            box((x, 5.0, z), (.12, 3.6, .12), mat("mark", "d62839", .5))
    from exam.scene import rot

    def show(s):
        p = at(s["t"], T, P)
        for i, n in enumerate(names):
            pose(top[n], p[i])
        for n, (a, b) in ropes.items():
            h, q = p[names.index(f"{n}-trolley")][:3], p[names.index(f"{n}-panel")]
            for o, x in ((a, -1.3), (b, 1.3)):
                span(o, UP(*(h - [0, .1, 0])), UP(*(q[:3] + rot(q[3:], np.array([x, 1.2, 0])))))
        u = s["cam"]
        look(mix((-3, 14, 38), (24, 11.5, 17), u), mix((6.5, 12.3, -6), (13.4, 7.6, -7), u), 34)
    return show


def tower():
    c = {"table": mat("table", DARK, .5), "bare": mat("bare", ORANGE, .4), "held": mat("held", BLUE, .4), "mass": mat("mass", YELLOW, .2, .7)}
    top, T, P, names = bring("tower", c)
    floor(-.35)
    sun()
    box((0, -.24, 0), (7.5, .2, 3.6), mat("base", GREY, .6))
    col = {}
    for tag in ("bare", "held"):
        col[tag] = [[rod(mat("col", STEEL, .35, .7), .018) for _ in range(4)] for _ in range(10)]
    frame = [rod(MATS["col"], .022) for _ in range(4)] + [rod(MATS["col"], .022) for _ in range(2)]
    hang = rod(mat("hang", DARK, .4), .012)

    def show(s):
        p = at(s["t"], T, P)
        for i, n in enumerate(names):
            pose(top[n], p[i])
        g = p[names.index("table")][0]
        for tag, x0 in (("bare", -1.1), ("held", 1.1)):
            low = np.array([x0 + g, 0, 0])
            for i in range(10):
                hi = p[names.index(f"{tag}{i + 1}")][:3]
                for k, (dx, dz) in enumerate(((-.36, -.36), (.36, -.36), (-.36, .36), (.36, .36))):
                    span(col[tag][i][k], UP(*(low + [dx, 0, dz])), UP(*(hi + [dx, 0, dz])))
                low = hi
        h, m = p[names.index("held10")][:3], p[names.index("mass")][:3]
        hook = h + [0, .78, 0]
        for k, (dx, dz) in enumerate(((-.36, -.36), (.36, -.36), (-.36, .36), (.36, .36))):
            span(frame[k], UP(*(h + [dx, 0, dz])), UP(*(hook + [0, 0, dz])))
        span(frame[4], UP(*(hook + [0, 0, -.38])), UP(*(hook + [0, 0, .38])))
        frame[5].hide_render = True
        span(hang, UP(*hook), UP(*m))
        a = -.42 + .7 * s["cam"]
        look((10.8 * math.sin(a), 3.2, 10.8 * math.cos(a)), (0, 2.5, 0), 40)
    return show


def bridge():
    z = np.load(DATA / "bridge.npz")
    m = mat("steel", BLUE, .38, .15)
    O = {}
    water = mat("water", "7fb4e6", .15)
    floor(-3.2, colour=lin("9cc7ef"))
    del water
    for s in (-1, 1):
        box((s * 27.5, -1.6, 0), (16, 3.2, 30), mat("bank", "b9c7a4", .9))
        box((s * 27.4, 3.65, 0), (14.9, 7.3, 6.2), mat("abut", "d5d8dd", .85))
    sun((-.5, -1, -.55))
    rng = np.random.default_rng(4)
    crowd = []
    for i in range(46):
        x, w = rng.uniform(-18.5, 18.5), rng.uniform(-2.4, 2.4)
        q = mat(f"p{i % 5}", (ORANGE, YELLOW, GREEN, PALE, DARK)[i % 5], .6)
        b = rod(q, .24)
        span(b, UP(x, 7.5, w), UP(x, 8.75, w))
        crowd += [b, ball((x, 8.98, w), .2, mat("skin", "c98f6b", .6))]
    rail = [rod(mat("rail", DARK, .4), .05) for _ in range(2)]
    for o, w in zip(rail, (-2.95, 2.95)):
        span(o, UP(-20, 8.5, w), UP(20, 8.5, w))
    for x in np.linspace(-20, 20, 21):
        for w in (-2.95, 2.95):
            o = rod(MATS["rail"], .035)
            span(o, UP(x, 7.5, w), UP(x, 8.5, w))
            rail.append(o)

    def show(s):
        i = int(round(s["it"]))
        for k, o in list(O.items()):
            if k != i:
                bpy.data.meshes.remove(o.data)
                del O[k]
        if i not in O:
            v, f = z[f"v{i}"], z[f"f{i}"]
            O[i] = mesh("b", np.stack([v[:, 0], -v[:, 2], v[:, 1]], 1), f, m, True)
        for o in crowd + rail:
            o.hide_render = not s["crowd"]
        a = -.62 + .95 * s["cam"]
        look((47 * math.sin(a), 11.5 - 5 * s["cam"], 47 * math.cos(a)), (0, 3.6, 0), 38)
    return show


def flood():
    from stations.flood import TOWN
    z = np.load(DATA / "flood.npz")
    H, solid = z["h"], z["solid"]
    nz, nx = solid.shape
    dx = 50 / nx
    floor(-.3)
    box((25, -.15, 0), (50, .3, 20.6), mat("bed", "b8ab8c", .95))
    box((25, 1.0, -10.45), (50, 2.6, .3), mat("wall", "a9a08a", .9))
    box((-.15, 1.7, 0), (.3, 4, 21), MATS["wall"])
    for i, (a, b, c, d) in enumerate(TOWN):
        h = (3.4, 4.6, 3.8, 4.2, 3.2, 4.8, 3.6, 4.4)[i]
        box(((a + b) / 2, h / 2, (c + d) / 2), (b - a, h, d - c), mat(f"h{i % 3}", ("f0e2c8", "f6d7b8", "e9e4da")[i % 3], .8))
        w, e = (b - a) / 2 + .15, (d - c) / 2 + .15
        x, q = (a + b) / 2, (c + d) / 2
        v = [UP(x - w, h, q - e), UP(x + w, h, q - e), UP(x + w, h, q + e), UP(x - w, h, q + e), UP(x - w, h + 1.1, q), UP(x + w, h + 1.1, q)]
        mesh("roof", v, [(0, 1, 5, 4), (2, 3, 4, 5), (0, 4, 3), (1, 2, 5), (3, 2, 1, 0)], mat("roof", ORANGE, .7))
    sun((-.6, -1, -.35), 2.6)
    X, Z = np.meshgrid((np.arange(nx) + .5) * dx, (np.arange(nz) + .5) * dx - 10)
    idx = np.arange(nx * nz).reshape(nz, nx)
    f = np.stack([idx[:-1, :-1], idx[1:, :-1], idx[1:, 1:], idx[:-1, 1:]], -1)
    bad = solid[:-1, :-1] & solid[1:, 1:] & solid[1:, :-1] & solid[:-1, 1:]
    f = f[~bad]
    o = mesh("water", np.stack([X.ravel(), -Z.ravel(), 0 * X.ravel()], 1), f, None, True)
    m = mat("sea", BLUE, .12)
    nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    vc = nt.nodes.new("ShaderNodeVertexColor")
    vc.layer_name = "c"
    nt.links.new(vc.outputs[0], bsdf.inputs["Base Color"])
    o.data.materials.append(m)
    layer = o.data.color_attributes.new("c", "FLOAT_COLOR", "POINT")
    front = mesh("front", np.zeros((2 * nx, 3)), [(i, i + 1, nx + i + 1, nx + i) for i in range(nx - 1)], mat("cut", "1c63b8", .4))
    deep, shallow, foam = (np.array(lin(c)) for c in ("1558ad", "6fb6ee", "ffffff"))
    from scipy.ndimage import distance_transform_edt
    near = distance_transform_edt(solid, return_distances=False, return_indices=True)

    def show(s):
        k = min(len(H) - 1, int(round(s["t"] * 24)))
        h = H[k].astype(float)
        h = np.where(solid, h[tuple(near)], h)
        co = np.stack([X, -Z, h], -1).reshape(-1, 3)
        o.data.vertices.foreach_set("co", co.ravel().astype(np.float32))
        gz, gx = np.gradient(h, dx)
        u = np.clip(h / 3, 0, 1)[..., None]
        w = np.clip((np.hypot(gx, gz) - .12) / .5, 0, 1)[..., None]
        c = (shallow + (deep - shallow) * u) * (1 - w) + foam * w
        layer.data.foreach_set("color", np.concatenate([c, np.ones_like(u)], -1).ravel().astype(np.float32))
        o.data.update()
        e = np.stack([np.r_[X[-1], X[-1]], np.full(2 * nx, -10.0), np.r_[h[-1], 0 * h[-1]]], 1)
        front.data.vertices.foreach_set("co", e.ravel().astype(np.float32))
        front.data.update()
        look(mix((8, 17, 33), (47, 13, 27), s["cam"]), mix((20, 0, 1), (29, .5, -1), s["cam"]), 36)
    return show


def throw():
    dark, blue = mat("dk", DARK, .4), mat("bl", BLUE, .35)
    top, T, P, names = bring("throw-arm", {"floor": mat("fl", (.5, .54, .6), .7), "base": dark, "hoop": mat("hoop", ORANGE, .35), "yaw": dark, "upper": blue, "fore": blue, "hand": dark, "ball": mat("ball", YELLOW, .35)})
    from stations.throw import HOOP, TO
    z = np.load(DATA / "throw.npz")
    floor(-.11)
    sun()
    box((TO[0] + .55, 1.45, 0), (.09, 2.9, .09), mat("pole", STEEL, .4, .6))
    box((TO[0] + .38, TO[1] - .005, 0), (.28, .03, .03), MATS["pole"])
    bpy.ops.mesh.primitive_torus_add(major_radius=HOOP + .016, minor_radius=.02, major_segments=64, minor_segments=12, location=UP(*TO))
    bpy.context.object.data.materials.append(MATS["hoop"])
    bpy.context.object.data.shade_smooth()
    good, miss = mat("good", GREEN, .4, glow=.15), mat("miss", ORANGE, .4, glow=.15)
    me = bpy.data.meshes.new("tiny")
    a = ball((0, -9, 0), .034, good)
    cloud, land = z["cloud"], z["land"][:len(z["cloud"])]
    hit = np.hypot(*land.T) < HOOP - .09
    del me
    objs = []
    for i in range(len(cloud)):
        o = bpy.data.objects.new("c", a.data.copy() if i < 0 else a.data)
        add(o)
        o.material_slots[0].link = "OBJECT"
        o.material_slots[0].material = good if hit[i] else miss
        objs.append(o)
    start = np.linspace(0, 1, len(cloud)) * 5.4
    trail = [ball((0, -9, 0), .022, mat("tr", "f2a900", .5)) for _ in range(40)]
    Z = names.index("ball")

    def show(s):
        p = at(min(s["t"], T[-1]), T, P)
        for i, n in enumerate(names):
            pose(top[n], p[i])
        go = float(z["go"])
        for i, o in enumerate(trail):
            t = go + i * .03
            on = not s["cloud"] and t < s["t"] and t < go + 1.12
            o.hide_render = not on
            if on:
                o.location = UP(*at(t, T, P)[Z][:3])
        clock = s["cloud"] * 7.4
        for i, o in enumerate(objs):
            k = (clock - start[i]) * 24 * 1.6
            on = s["cloud"] > 0 and k >= 0
            o.hide_render = not on
            if on:
                q = cloud[i]
                kk = min(k, len(q) - 1.001)
                x = q[int(kk)] * (1 - kk % 1) + q[int(kk) + 1] * (kk % 1)
                if q[0, 1] and x[1] < 2.6 and kk > 20:             # stays where it came through the level of the hoop
                    x = np.array([TO[0] + land[i, 0], 2.6, land[i, 1]])
                o.location = UP(*x)
        if s["cloud"]:
            top["ball"].hide_render = True
            for q in top["ball"].children_recursive:
                q.hide_render = True
        u = s["cam"]
        a, b = min(1, u / .3), max(0, min(1, (u - .42) / .18))
        b = b * b * (3 - 2 * b)
        e, t_ = mix((.6, 2.4, 7.6), (1.3, 2.9, 8.0), a), mix((2.1, 1.95, 0), (2.15, 2.1, 0), a)
        look(mix(e, (3.75, 4.35, 1.75), b), mix(t_, (4.55, 2.55, 0), b), 38)
    return show


stage = globals()[SET]()
OUT.mkdir(parents=True, exist_ok=True)
todo, seen = [], set()
for n, (_, name, kind, _, _, _, state, _, _) in enumerate(plan.frames()):
    k = plan.key(name, state)
    if kind != "card" and name == SET and k not in seen:
        seen.add(k)
        todo.append((n, k, state))
if ONLY:
    want = {plan.key(f[1], f[6]) for n, f in enumerate(plan.frames()) if n in ONLY}
    todo = [t for t in todo if t[1] in want]
import time  # noqa: E402
t0 = time.time()
for j, (n, k, state) in enumerate(todo):
    f = OUT / f"{k}.jpg"
    if j % OF != PART or (f.exists() and not ONLY):
        continue
    halves = stage(state)
    if halves:
        r.resolution_x = 427
        for side, h in zip("lr", halves):
            stage.half(h)
            r.filepath = str(OUT / f"{k}.{side}.jpg")
            bpy.ops.render.render(write_still=True)
        r.resolution_x = 854
        stage.clear()
        f.write_bytes(b"split")
    else:
        r.filepath = str(f)
        bpy.ops.render.render(write_still=True)
print(SET, PART, "done", len(todo), round(time.time() - t0, 1), "s")
