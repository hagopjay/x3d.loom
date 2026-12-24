"""One X3D file that is a whole piece of engineering: a hand-crank gearbox, made by three CAD programs.

    python gearbox.py [--truck PATH_TO_x3d-truck]     writes scenes/gearbox.x3d and the doors out of it in doors/

  OpenCASCADE   housing with its 54 inner teeth, sun, three planets, bolt, nut      blue
  monsterTruck  carrier disc, rope drum, three pins                                 orange
  OpenSCAD      crank arm and knob, with their sliders                              green

The scene holds the exact shape of every part, the motion (interpolators routed into CADPart), the masses and hinges, the
requirements and how each was checked, and an exploded view on a click. Nothing here is for construction.
"""
import argparse
import json
import math
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from build123d import (Box, Color, Compound, Cylinder, Pos, RegularPolygon, Rot, Shape, Solid,  # noqa: E402
                       export_step, extrude)
from supercad import exact, scad  # noqa: E402
from supercad.gear import Planetary  # noqa: E402

G = Planetary()
CRANK = 60.0                       # mm, crank radius
PLACED = {"crank": (0, 0, 42.5), "knob": (CRANK, 0, 50.8)}      # where each OpenSCAD part stands in the assembly
HAND = 50.0                        # N, one hand on the knob
SHAFT, FLAT = 5.5, 4.5             # mm, input shaft radius and its flat. The first design had 5 and 4: too weak, see strength.py
DENSITY = {"PA12": 1.01e-6, "steel": 7.85e-6}       # kg/mm3
MAKER = {"OpenCASCADE": "0.146 0.490 0.878", "monsterTruck": "0.957 0.447 0.188", "OpenSCAD": "0 0.722 0.580"}
LIFT = {"housing": 0, "sun": 34, "planet0": 34, "planet1": 34, "planet2": 34, "carrier": 62, "pin0": 84, "pin1": 84, "pin2": 84,
        "drum": 104, "crank": 128, "bolt": 92, "knob": 160, "nut": 178}
INPUT = ("sun", "crank", "knob", "bolt", "nut")
OUTPUT = ("carrier", "drum", "pin0", "pin1", "pin2")
PLANETS = ("planet0", "planet1", "planet2")


def occ_parts():
    """The toothed parts, and the two fasteners."""
    w, ring = G.width, G.ring_rest()
    housing = Pos(0, 0, -5) * Cylinder(48, 5 + w + 0.6, align=_up())
    housing += [Rot(0, 0, a) * Pos(52, 0, -5) * Cylinder(7, 6, align=_up()) for a in range(30, 360, 60)]
    housing -= [Rot(0, 0, a) * Pos(53, 0, -6) * Cylinder(2.7, 8, align=_up()) for a in range(30, 360, 60)]
    housing -= G.ring.solid(w + 3, ring, -0.6)
    housing -= Pos(0, 0, -6) * Cylinder(SHAFT + 0.2, 8, align=_up())
    shaft = Pos(0, 0, -5) * Cylinder(SHAFT, 59.5, align=_up())
    shaft -= Pos(FLAT + 5, 0, 42.5) * Box(10, 20, 30, align=(_mid(), _mid(), _low()))
    sun = shaft + G.sun.solid(w)
    out = {"housing": housing, "sun": sun}
    for k, (place, spin) in enumerate(G.pose(0.0)[1]):
        gear = G.planet.solid(w, spin) - Pos(0, 0, -1) * Cylinder(4.15, w + 2, align=_up())
        out[f"planet{k}"] = Pos(G.arm * math.cos(place), G.arm * math.sin(place), 0) * gear
    hexa = lambda flats, h: extrude(RegularPolygon(flats / 2, 6, major_radius=False), h)
    out["bolt"] = Pos(CRANK, 0, 38.4) * hexa(10, 4) + Pos(CRANK, 0, 42.4) * Cylinder(3, 34, align=_up())
    out["nut"] = Pos(CRANK, 0, 71.2) * (hexa(10, 5) - Cylinder(3.0, 20))
    return {k: _one(v) for k, v in out.items()}


def _up():
    from build123d import Align
    return Align.CENTER, Align.CENTER, Align.MIN


def _mid():
    from build123d import Align
    return Align.CENTER


def _low():
    from build123d import Align
    return Align.MIN


def _one(shape):
    s = shape.solids()
    assert len(s) == 1, f"{len(s)} pieces where one part was meant"
    return s[0].wrapped


def truck_parts(exe):
    """Built in Rust, handed over as X3D, read here. No STEP file and no mesh in between."""
    with tempfile.TemporaryDirectory() as d:
        subprocess.run([exe, "build", d], check=True, capture_output=True)
        return {n: exact.load(Path(d) / f"{n}.x3d")[0].shape for n in ("carrier", "drum", "pin0", "pin1", "pin2")}


def scad_parts():
    """Built from their programs, then set in place."""
    out, recipes = {}, {}
    for n, at in PLACED.items():
        text = (HERE / "parts" / f"{n}.scad").read_text()
        shape, receipt = scad.solidify(text)
        assert not receipt["faceted_operations"]
        out[n] = (Pos(*at) * Solid(exact.explore(shape, exact.TopAbs_SOLID)[0])).wrapped
        recipes[n] = text
    return out, recipes


def all_parts(exe):
    a, (c, recipes) = occ_parts(), scad_parts()
    b = truck_parts(exe)
    made = {n: "OpenCASCADE" for n in a} | {n: "monsterTruck" for n in b} | {n: "OpenSCAD" for n in c}
    shapes = a | b | c
    return {n: shapes[n] for n in LIFT}, made, recipes


def stuff(name):
    return "steel" if name.startswith("pin") or name in ("bolt", "nut") else "PA12"


# ---------------------------------------------------------------- the scene
E = ET.Element


def add(parent, tag, **a):
    return ET.SubElement(parent, tag, {k: str(v) for k, v in a.items()})


def look(maker):
    a = E("Appearance")
    add(a, "PhysicalMaterial", baseColor=MAKER[maker], metallic=0.15, roughness=0.42)
    return a


def upright(v):
    """CAD draws with z up, X3D stands with y up. The same turn is on the Millimetres transform."""
    return v[0], v[2], -v[1]


def aim(eye, at, up=(0, 1, 0)):
    """The axis and angle that turn an X3D camera at `eye` towards `at`."""
    import numpy as np
    b = np.subtract(eye, at) / np.linalg.norm(np.subtract(eye, at))
    r = np.cross(up, b) / np.linalg.norm(np.cross(up, b))
    m = np.column_stack([r, np.cross(b, r), b])
    t = math.acos(max(-1.0, min(1.0, (np.trace(m) - 1) / 2)))
    w = np.array([m[2, 1] - m[1, 2], m[0, 2] - m[2, 0], m[1, 0] - m[0, 1]]) / (2 * math.sin(t))
    return dict(position=" ".join(f"{v:.5g}" for v in eye), orientation=" ".join(f"{v:.6f}" for v in (*w, t)),
                centerOfRotation=" ".join(f"{v:.5g}" for v in at))


def routes(parent, clock, field, kind, keys, values, target, name):
    add(parent, kind, DEF=name, key=" ".join(f"{k:.10g}" for k in keys), keyValue=" ".join(values))
    return [dict(fromNode=clock, fromField="fraction_changed", toNode=name, toField="set_fraction"),
            dict(fromNode=name, fromField="value_changed", toNode=target, toField=f"set_{field}")]


def turning(turns, steps_per_turn=4):
    """Keys for a steady turn. Each step is a quarter turn, because a rotation between two keys takes the short way."""
    n = max(1, round(abs(turns) * steps_per_turn))
    return [i / n for i in range(n + 1)], [f"0 0 1 {2 * math.pi * turns * i / n:.15g}" for i in range(n + 1)]


def meta_set(parent, name, facts):
    s = add(parent, "MetadataSet", containerField="metadata" if parent.tag != "MetadataSet" else "value", name=name, reference="super-cad/1")
    for k, v in facts.items():
        if isinstance(v, dict):
            meta_set(s, k, v)
        elif isinstance(v, bool):
            add(s, "MetadataBoolean", containerField="value", name=k, value=str(v).lower())
        elif isinstance(v, (int, float)):
            add(s, "MetadataDouble", containerField="value", name=k, value=exact.num(v))
        elif v is not None:
            add(s, "MetadataString", containerField="value", name=k, value=json.dumps(v, ensure_ascii=False))
    return s


def build_scene(shapes, made, recipes, proof=None):
    root = exact.scene([], "Hand-crank planetary gearbox: exact shape, motion, masses and proof in one X3D file")
    head, sc = root.find("head"), root.find("Scene")
    for c, l in (("RigidBodyPhysics", 2), ("PointingDeviceSensor", 1)):
        head.insert(3, E("component", name=c, level=str(l)))
    add(head, "meta", name="warning", content="Worked example, not for construction. No licensed engineer has reviewed it.")
    mm = sc.find("Transform")
    mm.set("rotation", f"1 0 0 {-math.pi / 2!r}")
    sc.remove(mm)
    add(sc, "Background", DEF="Sky", skyColor="0.93 0.95 0.97")
    add(sc, "Viewpoint", DEF="Whole", description="Whole gearbox", fieldOfView="0.7", **aim(upright((0.12, -0.21, 0.17)), upright((0, 0, 0.02))))
    add(sc, "Viewpoint", DEF="Exploded", description="Room for the exploded view", fieldOfView="0.7", **aim(upright((0.30, -0.42, 0.26)), upright((0, 0, 0.09))))
    add(sc, "Viewpoint", DEF="Gears", description="The gears through the windows", fieldOfView="0.5", **aim((0, 0.24, 0.02), (0, 0.01, 0)))
    add(sc, "DirectionalLight", DEF="Key", direction="-0.4 -0.8 -0.5", intensity="1.4")
    add(sc, "DirectionalLight", DEF="Fill", direction="0.7 -0.3 -0.3", intensity="0.5")
    sc.append(mm)
    asm = mm.find("CADAssembly")
    asm.set("DEF", "Gearbox")
    asm.set("name", "Gearbox")
    if proof:
        meta_set(asm, "engineering", proof)
    for name in ("InputShaft", "OutputCarrier"):
        add(asm, "Transform", DEF=name)
    group = {t.get("DEF"): t for t in asm.findall("Transform")}
    add(group["InputShaft"], "TouchSensor", DEF="CrankTouch", description="Click the crank: take the gearbox apart")
    masses = {}
    wires = []
    spin = {p: G.pose(0.0)[1][k][0] for k, p in enumerate(PLANETS)}
    for n, shape in shapes.items():
        part = exact.part_node(shape, n, appearance=lambda i, f, m=made[n]: look(m))
        m = exact.measure(shape)
        masses[n] = m["volume"] * DENSITY[stuff(n)]
        ms = part.find("MetadataSet")
        for k, v in (("madeBy", made[n]), ("material", stuff(n))):
            add(ms, "MetadataString", containerField="value", name=k, value=f'"{v}"')
        add(ms, "MetadataDouble", containerField="value", name="massKg", value=exact.num(masses[n]))
        if n in recipes:
            add(ms, "MetadataString", containerField="value", name="recipeLanguage", value='"OpenSCAD 2021.01"')
            add(ms, "MetadataString", containerField="value", name="recipe", value=" ".join(json.dumps(x, ensure_ascii=False) for x in recipes[n].splitlines()))
            add(ms, "MetadataDouble", containerField="value", name="recipePlacedAt", value=" ".join(map(str, PLACED[n])))
        (asm if n == "housing" else group["InputShaft"] if n in INPUT else group["OutputCarrier"]).append(part)
        if n in PLANETS:
            part.set("center", exact.nums((G.arm * math.cos(spin[n]), G.arm * math.sin(spin[n]), 0)))
        if LIFT[n]:
            z = LIFT[n]
            wires += routes(sc, "Apart", "translation", "PositionInterpolator", [0, 0.25, 0.75, 1], ["0 0 0", f"0 0 {z}", f"0 0 {z}", "0 0 0"], n, f"Lift_{n}")
    # one cycle: the crank goes round `ratio` times, the drum once
    add(sc, "TimeSensor", DEF="Crank", cycleInterval="16", loop="true")
    add(sc, "TimeSensor", DEF="Apart", cycleInterval="12")
    k, v = turning(G.ratio)
    wires += routes(sc, "Crank", "rotation", "OrientationInterpolator", k, v, "InputShaft", "TurnInput")
    k, v = turning(1)
    wires += routes(sc, "Crank", "rotation", "OrientationInterpolator", k, v, "OutputCarrier", "TurnOutput")
    k, v = turning(-(G.ratio - 1) * G.zs / G.zp)           # a planet's spin as its carrier sees it
    for p in PLANETS:
        if p == PLANETS[0]:
            wires += routes(sc, "Crank", "rotation", "OrientationInterpolator", k, v, p, "TurnPlanet")
        else:
            wires.append(dict(fromNode="TurnPlanet", fromField="value_changed", toNode=p, toField="set_rotation"))
    wires.append(dict(fromNode="CrankTouch", fromField="touchTime", toNode="Apart", toField="set_startTime"))
    # the same machine for a physics engine: metres, kilograms, hinges about the shaft
    body = add(sc, "RigidBodyCollection", DEF="Machine", autoDisable="false", enabled="false", gravity="0 -9.81 0")
    groups = {"InputBody": INPUT, "OutputBody": OUTPUT} | {f"{p}Body": (p,) for p in PLANETS}
    inert = {}
    for b, names in groups.items():
        inert[b] = mass_of(shapes, names)
        i = inert[b]
        add(body, "RigidBody", DEF=b, containerField="bodies", mass=f"{i['mass']:.9g}", centerOfMass=exact.nums(upright(i["centre"])),
            inertia=" ".join(f"{x:.9g}" for r in stood_up(i["inertia"]) for x in r), position="0 0 0")
    for b in groups:
        a = (0, 0, 0) if b in ("InputBody", "OutputBody") else tuple(x / 1000 for x in map(float, _center(asm, b[:-4])))
        j = add(body, "SingleAxisHingeJoint", DEF=b.replace("Body", "Hinge"), containerField="joints", anchorPoint=exact.nums(upright(a)), axis="0 1 0")
        add(j, "RigidBody", USE=b, containerField="body1")
        add(j, "RigidBody", USE="OutputBody" if b not in ("InputBody", "OutputBody") else "InputBody" if b == "OutputBody" else "OutputBody", containerField="body2")
    for w in wires:
        add(sc, "ROUTE", **w)
    return root, masses, inert


def stood_up(J):
    p, s = (0, 2, 1), (1, 1, -1)
    return [[s[a] * s[b] * J[p[a]][p[b]] for b in range(3)] for a in range(3)]


def _center(asm, name):
    return next(p for p in asm.iter("CADPart") if p.get("DEF") == name).get("center").split()


def mass_of(shapes, names):
    """Mass, centre and inertia about the centre, in kg and m, from the exact solids."""
    m = [(exact.measure(shapes[n]), DENSITY[stuff(n)]) for n in names]
    total = sum(a["volume"] * d for a, d in m)
    c = [sum(a["centre"][i] * a["volume"] * d for a, d in m) / total for i in range(3)]
    J = [[0.0] * 3 for _ in range(3)]
    for a, d in m:
        i, w = a["inertia"], a["volume"] * d
        own = [[i[0], i[3], i[4]], [i[3], i[1], i[5]], [i[4], i[5], i[2]]]
        r = [a["centre"][k] - c[k] for k in range(3)]
        for p in range(3):
            for q in range(3):
                J[p][q] += own[p][q] * d + w * ((sum(x * x for x in r) if p == q else 0.0) - r[p] * r[q])
    return {"mass": total, "centre": [x / 1000 for x in c], "inertia": [[x * 1e-6 for x in r] for r in J]}


# ---------------------------------------------------------------- the doors out
def triangles(shape, tol=0.02, angle=0.12):
    v, t = Shape.cast(shape).tessellate(tol, angle)
    return [(p.X, p.Y, p.Z) for p in v], t


def light(root, shapes):
    """The same scene with triangles in place of exact faces, for viewers and importers that only know triangles."""
    r = ET.fromstring(ET.tostring(root))
    for p in r.iter("CADPart"):
        ap = next(p.iter("Appearance"))
        for f in p.findall("CADFace"):
            p.remove(f)
        v, t = triangles(shapes[p.get("name")])
        sh = add(add(p, "CADFace", name=p.get("name") + "_skin"), "Shape", containerField="shape")
        sh.append(ap)
        g = add(sh, "IndexedFaceSet", solid="true", creaseAngle="0.5", coordIndex=" ".join(f"{a} {b} {c} -1" for a, b, c in t))
        add(g, "Coordinate", point=" ".join(f"{x:.6g}" for q in v for x in q))
    return r


def urdf(inert):
    """The machine for robot tools. A gear mesh becomes a joint that mimics the crank."""
    r = E("robot", name="gearbox")
    base = add(r, "link", name="housing")
    del base
    for b, i in inert.items():
        ln = add(r, "link", name=b)
        q = add(ln, "inertial")
        add(q, "origin", xyz=exact.nums(i["centre"]), rpy="0 0 0")
        add(q, "mass", value=f"{i['mass']:.9g}")
        J = i["inertia"]
        add(q, "inertia", ixx=f"{J[0][0]:.9g}", iyy=f"{J[1][1]:.9g}", izz=f"{J[2][2]:.9g}", ixy=f"{J[0][1]:.9g}", ixz=f"{J[0][2]:.9g}", iyz=f"{J[1][2]:.9g}")
    for b in inert:
        planet = b not in ("InputBody", "OutputBody")
        j = add(r, "joint", name=b.replace("Body", ""), type="continuous")
        add(j, "parent", link="OutputBody" if planet else "housing")
        add(j, "child", link=b)
        add(j, "axis", xyz="0 0 1")
        if b != "InputBody":
            add(j, "mimic", joint="Input", multiplier=exact.num(1 / G.ratio if not planet else -(1 - 1 / G.ratio) * G.zs / G.zp))
    ET.indent(r, " ")
    return ET.tostring(r, encoding="unicode") + "\n"


def write_doors(root, shapes, made, inert, out):
    out.mkdir(exist_ok=True)
    exact.save(light(root, shapes), out / "gearbox-light.x3d")
    kids = []
    for n, s in shapes.items():
        c = Shape.cast(s)
        c.label = n
        c.color = Color(*[float(x) for x in MAKER[made[n]].split()])
        kids.append(c)
    export_step(Compound(label="gearbox", children=kids), str(out / "gearbox.step"))
    (out / "gearbox.urdf").write_text(urdf(inert))
    from build123d import Mesher
    m = Mesher()
    for c in kids:
        m.add_shape(c, linear_deflection=0.02, angular_deflection=0.12)
    m.write(str(out / "gearbox.3mf"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--truck", default="x3d-truck")
    a = ap.parse_args()
    shapes, made, recipes = all_parts(a.truck)
    proof = HERE / "results" / "proof.json"
    root, masses, inert = build_scene(shapes, made, recipes, json.loads(proof.read_text()) if proof.exists() else None)
    (HERE / "scenes").mkdir(exist_ok=True)
    exact.save(root, HERE / "scenes" / "gearbox.x3d")
    write_doors(root, shapes, made, inert, HERE / "doors")
    print(json.dumps({"parts": len(shapes), "faces": sum(len(exact.explore(s, exact.TopAbs_FACE)) for s in shapes.values()),
                      "mass_kg": round(sum(masses.values()), 4)}))
