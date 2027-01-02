#!/usr/bin/env python3
"""Loom Quarter: an invented town quarter, 1.6 km across, as one plain X3D 4.0 file. The scale test of the bridge.

  python3 make_quarter.py OUT.x3d [--blocks 12] [--trees 3200]

It is built to need what the tiler does: a ground too big for one tile, 10 house types and 4 trees used thousands of times
through DEF and USE, mirrored copies, metadata on every building, TouchSensors, Viewpoints. No random module state: the same
arguments give the same bytes.
"""
import math
import sys


def arg(name, default):
    return int(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default


BLOCKS, TREES, PITCH = arg("--blocks", 12), arg("--trees", 3200), 84.0
HALF = BLOCKS * PITCH / 2


def rnd(*k):
    """A repeatable number in 0..1 from integers."""
    h = 2166136261
    for v in k:
        h = ((h ^ (v & 0xFFFFFFFF)) * 16777619) & 0xFFFFFFFF
        h ^= h >> 13
    return (h * 2654435761 & 0xFFFFFFFF) / 2 ** 32


def ground(x, z):
    """Flat under the town, hills around it, in metres."""
    d = max(0.0, max(abs(x), abs(z)) - HALF - 40)
    s = min(1.0, d / 260)
    return s * s * (3 - 2 * s) * (26 + 22 * math.sin(x / 130 + 1) * math.cos(z / 170) + 9 * math.sin((x + z) / 61)) - 0.02


n = lambda *v: " ".join(f"{x:.4g}" for x in v)                                     # noqa: E731
out = []
w = out.append
LOOKS = {"Glass": ("0.10 0.22 0.30", 0.1, 0.12), "GlassWarm": ("0.34 0.20 0.10", 0.2, 0.18), "Stone": ("0.62 0.56 0.46", 0, 0.85),
         "Brick": ("0.42 0.15 0.09", 0, 0.9), "Concrete": ("0.50 0.50 0.48", 0, 0.8), "Copper": ("0.10 0.36 0.28", 0.5, 0.5),
         "Gold": ("0.83 0.55 0.16", 1, 0.25), "White": ("0.80 0.80 0.77", 0, 0.5), "Leaf": ("0.06 0.19 0.05", 0, 0.95),
         "LeafDark": ("0.03 0.11 0.05", 0, 0.95), "Bark": ("0.12 0.07 0.04", 0, 0.95), "Iron": ("0.05 0.05 0.06", 0.8, 0.4),
         "Lamp": ("1 0.85 0.55", 0, 0.5), "Road": ("0.07 0.07 0.08", 0, 0.95)}


def look(name):
    return f'<Appearance USE="A_{name}"/>'


def shape(name, a, geometry):
    return f'<Shape DEF="{name}">{look(a)}{geometry}</Shape>'


def at(x, y, z, body, s="", r=""):
    return f'<Transform translation="{n(x, y, z)}"' + (f' rotation="{r}"' if r else "") + (f' scale="{s}"' if s else "") + f">{body}</Transform>"


def tower(k, sides, height, r0, r1, twist, a, steps=36):
    """An Extrusion that tapers and twists, with floor slabs standing out of it."""
    ring = [(math.cos(-2 * math.pi * i / sides), math.sin(-2 * math.pi * i / sides)) for i in range(sides + 1)]
    ys = [height * i / steps for i in range(steps + 1)]
    rad = lambda y: r0 + (r1 - r0) * (y / height) ** 1.5                             # noqa: E731
    body = (f'<Extrusion solid="true" creaseAngle="0.5" crossSection="{" ".join(n(x, z) for x, z in ring)}" spine="{" ".join(n(0, y, 0) for y in ys)}" '
            f'scale="{" ".join(n(rad(y), rad(y)) for y in ys)}" orientation="{" ".join(n(0, 1, 0, twist * y / height) for y in ys)}"/>')
    slabs = []
    for i in range(1, steps, 2):
        y, g = ys[i], f'<Extrusion DEF="G_{k}_slab" solid="true" crossSection="{" ".join(n(x, z) for x, z in ring)}" spine="0 -0.2 0 0 0.2 0"/>'
        s = f'<Shape DEF="{k}_Slab">{look("White")}{g}</Shape>' if not slabs else f'<Shape USE="{k}_Slab"/>'
        q = rad(y) * 1.035
        slabs.append(at(0, y, 0, s, n(q, 1, q), n(0, 1, 0, twist * y / height)))
    return shape(f"{k}_Body", a, body) + f'<Group DEF="{k}_Slabs">{"".join(slabs)}</Group>'


def house(k, sx, sy, sz, a, roof):
    """A box with rows of window bands and a pitched roof."""
    bands = []
    for i in range(int(sy // 3.2)):
        b = f'<Shape DEF="{k}_Band">{look("Glass")}<Box size="{n(sx + 0.16, 1.3, sz + 0.16)}"/></Shape>' if not i else f'<Shape USE="{k}_Band"/>'
        bands.append(at(0, 1.9 + 3.2 * i, 0, b))
    h, x, z = sx * 0.28, sx / 2 + 0.5, sz / 2 + 0.5
    pts = [(-x, 0, -z), (x, 0, -z), (x, 0, z), (-x, 0, z), (0, h, -z), (0, h, z)]
    faces = "0 3 5 4 -1 2 1 4 5 -1 1 0 4 -1 3 2 5 -1 0 1 2 3 -1"
    return (at(0, sy / 2, 0, shape(f"{k}_Body", a, f'<Box size="{n(sx, sy, sz)}"/>')) + f'<Group DEF="{k}_Bands">{"".join(bands)}</Group>'
            + at(0, sy, 0, shape(f"{k}_Roof", roof, f'<IndexedFaceSet coordIndex="{faces}"><Coordinate point="{" ".join(n(*p) for p in pts)}"/></IndexedFaceSet>')))


def dome(k):
    return (at(0, 5, 0, shape(f"{k}_Drum", "Stone", '<Cylinder radius="15" height="10"/>')) + at(0, 10, 0, shape(f"{k}_Dome", "Copper", '<Sphere radius="14"/>'))
            + at(0, 26.5, 0, shape(f"{k}_Lantern", "Gold", '<Cone bottomRadius="1.6" height="7"/>'))
            + f'<Group DEF="{k}_Columns">' + "".join(at(18 * math.cos(t), 4, 18 * math.sin(t), shape(f"{k}_Column", "White", '<Cylinder radius="0.7" height="8"/>')
                                                        if i == 0 else f'<Shape USE="{k}_Column"/>') for i in range(20) for t in [math.pi * i / 10]) + "</Group>")


TYPES = [("Spire", tower("Spire", 6, 148, 15, 5, 1.6, "Glass"), 148, "offices"), ("Drum", tower("Drum", 24, 92, 16, 13, 0, "GlassWarm"), 92, "hotel"),
         ("Shard", tower("Shard", 3, 176, 19, 4, 0.9, "Glass"), 176, "offices"), ("Quad", tower("Quad", 4, 66, 18, 16, 0.5, "Copper"), 66, "offices"),
         ("RowA", house("RowA", 17, 12.8, 34, "Brick", "Iron"), 12.8, "homes"), ("RowB", house("RowB", 15, 16, 30, "Stone", "Copper"), 16, "homes"),
         ("RowC", house("RowC", 19, 9.6, 26, "White", "Brick"), 9.6, "homes"), ("Hall", house("Hall", 34, 19.2, 42, "Concrete", "Iron"), 19.2, "market"),
         ("Dome", dome("Dome"), 24, "library"), ("Depot", house("Depot", 40, 9.6, 36, "Brick", "Concrete"), 9.6, "workshops")]
w('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE X3D PUBLIC "ISO//Web3D//DTD X3D 4.0//EN" "https://www.web3d.org/specifications/x3d-4.0.dtd">')
w('<X3D profile="Full" version="4.0" xmlns:xsd="http://www.w3.org/2001/XMLSchema-instance" xsd:noNamespaceSchemaLocation="https://www.web3d.org/specifications/x3d-4.0.xsd">')
w('<head><component name="Geospatial" level="1"/><meta name="title" content="Loom Quarter"/><meta name="description" content="An invented town quarter, the scale '
  'test of the X3D to Cesium bridge. Not a real place or plan."/><meta name="generator" content="x3d.loom x3d.cesium/scenes/make_quarter.py"/></head>')
w('<Scene><WorldInfo title="Loom Quarter"/>')
w('<GeoLocation DEF="Site" geoSystem=\'"GD" "WE"\' geoCoords="37.2284 -80.4234 592.4">')
w('<Switch DEF="Looks" whichChoice="-1">')                                         # the palette: declared once, never drawn
for name, (c, m, r) in LOOKS.items():
    glow = ' emissiveColor="1 0.75 0.4"' if name == "Lamp" else ""
    w(f'<Shape><Appearance DEF="A_{name}"><PhysicalMaterial baseColor="{c}" metallic="{m}" roughness="{r}"{glow}/></Appearance></Shape>')
w('</Switch>')
w('<Viewpoint DEF="V_Sky" description="From the south-west" position="-760 420 760" orientation="-0.3933 -0.9049 -0.1629 0.8586" fieldOfView="0.8" centerOfRotation="0 0 0"/>')
w('<Viewpoint DEF="V_Street" description="On the boulevard" position="4 3 330" orientation="0 1 0 0" fieldOfView="0.9" centerOfRotation="0 10 0"/>')
w('<Viewpoint DEF="V_Roofs" description="Over the roofs" position="-180 120 260" orientation="-0.52 -0.83 -0.2 0.72" fieldOfView="0.8"/>')
g, size = 176, 2 * (HALF + 300)
step = size / g
hs, cs = [], []
for j in range(g + 1):
    for i in range(g + 1):
        h = ground(-size / 2 + i * step, -size / 2 + j * step)
        hs.append(f"{h:.2f}")
        t, v = min(1, max(0, h / 50)), rnd(i, j, 5) * 0.03
        cs.append(n(round(0.10 + 0.20 * t + v, 3), round(0.19 + 0.06 * t + v, 3), round(0.07 + 0.10 * t, 3)))
w(f'<Transform translation="{n(-size / 2, 0, -size / 2)}"><Shape DEF="Ground"><Appearance><PhysicalMaterial metallic="0" roughness="1"/></Appearance>'
  f'<ElevationGrid xDimension="{g + 1}" zDimension="{g + 1}" xSpacing="{step:.6f}" zSpacing="{step:.6f}" creaseAngle="3.2" height="{" ".join(hs)}">'
  f'<Color color="{" ".join(cs)}"/></ElevationGrid></Shape></Transform>')
w('<Group DEF="Roads">')
for k in range(BLOCKS + 1):
    p = -HALF + k * PITCH
    for axis in "xz":
        s = f'<Shape DEF="Road_{axis}">{look("Road")}<Box size="{n(2 * HALF + 12, 0.1, 12) if axis == "x" else n(12, 0.1, 2 * HALF + 12)}"/></Shape>' if not k else f'<Shape USE="Road_{axis}"/>'
        w(at(0 if axis == "x" else p, 0.05 if axis == "x" else 0.06, p if axis == "x" else 0, s))
w("</Group>")
made, lots = set(), []
for i in range(BLOCKS):
    for j in range(BLOCKS):
        x, z = -HALF + (i + 0.5) * PITCH, -HALF + (j + 0.5) * PITCH
        r = math.hypot(x, z) / HALF
        name, body, high, use = TYPES[int(rnd(i, j, 1) * 4) if r < 0.45 else 8 if (i, j) in ((2, 2), (BLOCKS - 3, BLOCKS - 3)) else 4 + int(rnd(i, j, 2) * 4) if r < 0.95
                                      else 4 + int(rnd(i, j, 3) * 6) % 6]
        many = [(-19, -18), (19, -18), (-19, 18), (19, 18)] if name.startswith("Row") else [(0, 0)]
        block = []
        for q, (dx, dz) in enumerate(many):
            b = f'<Group USE="{name}"/>' if name in made else f'<Group DEF="{name}">{body}</Group>'
            made.add(name)
            s = 0.85 + 0.3 * rnd(i, j, q, 4)
            block.append(at(dx, 0, dz, b, n(-1 if (i + q) % 5 == 0 else 1, s, 1), n(0, 1, 0, math.pi / 2 * int(rnd(i, j, q, 6) * 4) if len(many) == 1 else 0)))
        b = f"B{i:02d}_{j:02d}"
        w(f'<Transform DEF="{b}" translation="{n(x, 0, z)}"><MetadataSet name="building" reference="invented for this test">'
          f'<MetadataString name="use" value=\'"{use}"\'/><MetadataString name="type" value=\'"{name}"\'/><MetadataDouble name="height_m" value="{high}"/>'
          f'<MetadataInteger name="built" value="{1890 + int(rnd(i, j, 9) * 136)}"/></MetadataSet>'
          f'<TouchSensor DEF="Touch_{b}" description="Block {b}: {use}"/>{"".join(block)}</Transform>')
        lots.append((x, z, name))
trees = [("Oak", at(0, 1.6, 0, shape("Oak_Trunk", "Bark", '<Cylinder radius="0.28" height="3.2"/>')) + at(0, 5, 0, shape("Oak_Crown", "Leaf", '<Sphere radius="2.6"/>'), "1 0.9 1")),
         ("Pine", at(0, 1, 0, shape("Pine_Trunk", "Bark", '<Cylinder radius="0.2" height="2"/>')) + at(0, 4, 0, shape("Pine_Low", "LeafDark", '<Cone bottomRadius="2" height="5"/>'))
          + at(0, 6.6, 0, shape("Pine_Top", "LeafDark", '<Cone bottomRadius="1.3" height="4"/>')))]
w('<Group DEF="Trees">')
for k in range(TREES):
    name, body = trees[0 if rnd(k, 1) < 0.55 else 1]
    if k % 3:                                                      # along the kerbs
        line, along = -HALF + int(rnd(k, 2) * (BLOCKS + 1)) * PITCH + (8 if k % 2 else -8), (rnd(k, 3) * 2 - 1) * HALF
        x, z = (line, along) if k % 4 < 2 else (along, line)
        if abs((min(x, z, key=abs) + HALF) % PITCH - PITCH / 2) > PITCH:
            continue
    else:                                                          # in the hills
        a, d = rnd(k, 4) * 2 * math.pi, HALF + 70 + rnd(k, 5) * 210
        x, z = d * math.cos(a) * 1.15, d * math.sin(a) * 1.15
        if max(abs(x), abs(z)) < HALF + 20:
            continue
    b = f'<Group USE="{name}"/>' if name in made else f'<Group DEF="{name}">{body}</Group>'
    made.add(name)
    s = 0.7 + 0.7 * rnd(k, 6)
    w(at(x, ground(x, z), z, b, n(s, s, s), n(0, 1, 0, rnd(k, 7) * 6.28)))
w('</Group><Group DEF="Lamps">')
lamp = at(0, 2.5, 0, shape("Lamp_Post", "Iron", '<Cylinder radius="0.08" height="5"/>')) + at(0, 5.2, 0, shape("Lamp_Light", "Lamp", '<Sphere radius="0.32"/>'))
for i in range(BLOCKS + 1):
    for j in range(BLOCKS * 2):
        b = '<Group USE="Lamp"/>' if "Lamp" in made else f'<Group DEF="Lamp">{lamp}</Group>'
        made.add("Lamp")
        w(at(-HALF + i * PITCH + 6.8, 0, -HALF + (j + 0.5) * PITCH / 2, b))
w("</Group></GeoLocation></Scene></X3D>")
open(sys.argv[1], "w").write("\n".join(out) + "\n")
