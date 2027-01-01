"""A physics question as an X3D 4.0 file, and back.

The question is written only in X3D's own RigidBodyPhysics nodes: bodies, colliders, joints, gravity, friction, and a PositionInterpolator
for a body that is moved by a motor. The exam (what must come out, how close, and why) is a MetadataSet on the collection.
A recorded run can be added, so that any viewer plays the answer. Lengths in metres, y is up."""
from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from xml.sax.saxutils import quoteattr

import numpy as np

SCHEMA = "x3d-exam/1"
HEAD = ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE X3D PUBLIC "ISO//Web3D//DTD X3D 4.0//EN" "https://www.web3d.org/specifications/x3d-4.0.dtd">\n'
        '<X3D profile="Interchange" version="4.0" xmlns:xsd="http://www.w3.org/2001/XMLSchema-instance" xsd:noNamespaceSchemaLocation="https://www.web3d.org/specifications/x3d-4.0.xsd">')


@dataclass
class Shape:
    kind: str                                   # box (full sizes) | sphere (radius) | cylinder (radius, height along y) | hull (points)
    size: list
    p: tuple = (0, 0, 0)
    q: tuple = (0, 0, 0, 1)
    faces: list | None = None                   # for a hull: outward polygons


@dataclass
class Body:
    name: str
    shapes: list
    mass: float = 0.0                           # 0 means fixed
    inertia: tuple = (0, 0, 0)                  # about the body's own axes
    p: tuple = (0, 0, 0)
    q: tuple = (0, 0, 0, 1)
    v: tuple = (0, 0, 0)
    w: tuple = (0, 0, 0)
    path: tuple | None = None                   # (times, positions): moved by a motor, whatever pushes back
    colour: str = "0.15 0.49 0.88"
    collide: bool = True


@dataclass
class Joint:
    kind: str                                   # ball | hinge
    a: str
    b: str
    at: tuple
    axis: tuple = (0, 0, 1)


@dataclass
class Exam:
    name: str
    probe: str                                  # see probes.py
    args: list
    expected: float
    tolerance: float                            # absolute, in the unit
    unit: str
    formula: str
    source: str
    rule: str = "within"                        # within | below | above


@dataclass
class Scene:
    name: str
    bodies: list
    joints: list = field(default_factory=list)
    exams: list = field(default_factory=list)
    gravity: tuple = (0, -9.81, 0)
    friction: float = 0.6
    step: float = 0.002
    seconds: float = 2.0
    view: tuple = ((0, 2, 8), (0, 1, 0))
    about: str = ""


# ------------------------------------------------------------------------------------------------------------------ rotations, x y z w
def qmul(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    av, aw, bv, bw = a[..., :3], a[..., 3:], b[..., :3], b[..., 3:]
    return np.concatenate([aw * bv + bw * av + np.cross(av, bv), aw * bw - (av * bv).sum(-1, keepdims=True)], -1)


def rot(q, v):
    q, v = np.asarray(q, float), np.asarray(v, float)
    t = 2 * np.cross(q[..., :3], v)
    return v + q[..., 3:] * t + np.cross(q[..., :3], t)


def turn(axis, angle):
    a = np.asarray(axis, float)
    return tuple(a / np.linalg.norm(a) * math.sin(angle / 2)) + (math.cos(angle / 2),)


def axis_angle(q):
    q = np.asarray(q, float)
    q = q * np.where(q[..., 3:] < 0, -1, 1)
    n = np.linalg.norm(q[..., :3], axis=-1, keepdims=True)
    return np.concatenate([np.where(n > 1e-12, q[..., :3] / np.maximum(n, 1e-300), [0, 1, 0]), 2 * np.arctan2(n, q[..., 3:])], -1)


def box_mass(size, density):
    x, y, z = size
    m = density * x * y * z
    return m, (m * (y * y + z * z) / 12, m * (x * x + z * z) / 12, m * (x * x + y * y) / 12)


# ------------------------------------------------------------------------------------------------------------------ writing
def _r(v):
    return " ".join(repr(float(x)) for x in np.ravel(v))


def _s(v, n=5):
    return " ".join(f"{x:.{n}f}".rstrip("0").rstrip(".") if abs(x) > .5 * 10 ** -n else "0" for x in np.ravel(v))


def _geometry(s):
    if s.kind == "box":
        return f'<Box size="{_r(s.size)}"/>'
    if s.kind == "sphere":
        return f'<Sphere radius="{float(s.size[0])!r}"/>'
    if s.kind == "cylinder":
        return f'<Cylinder radius="{float(s.size[0])!r}" height="{float(s.size[1])!r}"/>'
    index = " ".join(" ".join(map(str, f)) + " -1" for f in s.faces)
    return f'<IndexedFaceSet coordIndex="{index}"><Coordinate point="{_r(s.size)}"/></IndexedFaceSet>'


def _strings(*v):
    return quoteattr(" ".join('"' + str(x).replace("\\", "\\\\").replace('"', '\\"') + '"' for x in v), {'"': "&quot;"})


def viewpoint(eye, to):
    d = np.subtract(to, eye)
    yaw, pitch = math.atan2(-d[0], -d[2]), math.atan2(d[1], math.hypot(d[0], d[2]))
    return axis_angle(qmul(turn((0, 1, 0), yaw), turn((1, 0, 0), pitch)))


def exam_xml(exams, step, seconds, indent="      ", tag="metadata"):
    x = [f'{indent}<MetadataSet containerField="{tag}" name="exam" reference="{SCHEMA}">',
         f'{indent}  <MetadataDouble containerField="value" name="step" reference="s" value="{float(step)!r}"/>',
         f'{indent}  <MetadataDouble containerField="value" name="seconds" reference="s" value="{float(seconds)!r}"/>']
    for e in exams:
        x += [f'{indent}  <MetadataSet containerField="value" name={quoteattr(e.name)} reference="question">',
              f'{indent}    <MetadataString containerField="value" name="probe" value={_strings(e.probe, *e.args)}/>',
              f'{indent}    <MetadataDouble containerField="value" name="expected" reference={quoteattr(e.unit)} value="{float(e.expected)!r}"/>',
              f'{indent}    <MetadataDouble containerField="value" name="tolerance" reference={quoteattr(e.unit)} value="{float(e.tolerance)!r}"/>',
              f'{indent}    <MetadataString containerField="value" name="rule" value={_strings(e.rule)}/>',
              f'{indent}    <MetadataString containerField="value" name="formula" value={_strings(e.formula)}/>',
              f'{indent}    <MetadataString containerField="value" name="source" value={_strings(e.source)}/>', f"{indent}  </MetadataSet>"]
    return x + [f"{indent}</MetadataSet>"]


def write(sc: Scene, path, poses=None, times=None, engine="", keep=60.0, physics=True, extra=()):
    """poses [frames, bodies, 7] at `times` add a playback at `keep` keys a second. The physics nodes are switched off then.
    physics=False leaves them out, for a scene that no rigid body engine could answer; its exam then sits on the WorldInfo. extra: more XML."""
    title = f"{sc.name}: a physics question with its answer inside"
    x = [HEAD, "  <head>", '    <component name="RigidBodyPhysics" level="2"/>', f'    <meta name="title" content={quoteattr(title)}/>',
         f'    <meta name="description" content={quoteattr(sc.about)}/>', '    <meta name="generator" content="x3d.engineering/proving-ground"/>']
    if engine:
        x.append(f'    <meta name="recorded-by" content={quoteattr(engine)}/>')
    eye, to = sc.view
    x += ["  </head>", "  <Scene>"]
    if not physics:
        x += [f"    <WorldInfo title={quoteattr(sc.name)}>", *exam_xml(sc.exams, sc.step, sc.seconds), "    </WorldInfo>"]
    x += [f'    <Viewpoint description="Whole scene" position="{_s(eye)}" orientation="{_s(viewpoint(eye, to))}" centerOfRotation="{_s(to)}"/>',
          '    <NavigationInfo type=\'"EXAMINE" "ANY"\'/>', '    <Background skyColor="0.86 0.9 0.95"/>', '    <DirectionalLight direction="-0.5 -1 -0.6" intensity="0.8" ambientIntensity="0.4"/>']
    routes = []
    P = K = None
    if poses is not None:
        take = np.unique(np.searchsorted(times, np.arange(0, times[-1] + 1e-9, 1 / keep)).clip(0, len(times) - 1))
        P, K = np.asarray(poses)[take], np.asarray(times)[take]
        key = _s(K / K[-1], 6)
        x.append(f'    <TimeSensor DEF="Clock" cycleInterval="{K[-1]:.5f}" loop="true"/>')
    for i, b in enumerate(sc.bodies):
        p, q = (b.p, b.q) if P is None else (P[0, i, :3], P[0, i, 3:])
        x.append(f'    <Transform DEF="{b.name}" translation="{_s(p, 6)}" rotation="{_s(axis_angle(q), 6)}">')
        look = f'<Appearance><Material diffuseColor="{b.colour}" specularColor="0.3 0.3 0.3" shininess="0.4"/></Appearance>'
        for s in b.shapes:
            x.append(f'      <Transform translation="{_r(s.p)}" rotation="{_r(axis_angle(s.q))}"><Shape>{look}{_geometry(s)}</Shape></Transform>')
        x.append("    </Transform>")
        if P is not None and np.ptp(P[:, i], axis=0).max() > 1e-6:
            x.append(f'    <PositionInterpolator DEF="{b.name}-p" key="{key}" keyValue="{_s(P[:, i, :3])}"/>')
            x.append(f'    <OrientationInterpolator DEF="{b.name}-r" key="{key}" keyValue="{_s(axis_angle(P[:, i, 3:]))}"/>')
            routes += [("Clock", "fraction_changed", f"{b.name}-{k}", "set_fraction") for k in "pr"]
            routes += [(f"{b.name}-p", "value_changed", b.name, "translation"), (f"{b.name}-r", "value_changed", b.name, "rotation")]
    x += list(extra)
    x = _physics(sc, x, routes, P is not None) if physics else x
    x += [f'    <ROUTE fromNode="{a}" fromField="{b}" toNode="{c}" toField="{d}"/>' for a, b, c, d in routes] + ["  </Scene>", "</X3D>", ""]
    with open(path, "w") as f:
        f.write("\n".join(x))
    return path


def _physics(sc, x, routes, recorded):
    motors = [b for b in sc.bodies if b.path is not None]
    if motors:
        x.append(f'    <TimeSensor DEF="Motor" cycleInterval="{float(motors[0].path[0][-1])!r}"/>')
    x.append(f'    <RigidBodyCollection DEF="Physics" enabled="{"false" if recorded else "true"}" gravity="{_r(sc.gravity)}">')
    x += exam_xml(sc.exams, sc.step, sc.seconds)
    x.append(f'      <CollisionCollection DEF="Contacts" containerField="collider" bounce="0" frictionCoefficients="{float(sc.friction)!r} {float(sc.friction)!r}">')
    for b in sc.bodies:
        for k, s in enumerate(b.shapes):
            if b.collide:                      # placed in the body's own axes, as RigidBody.geometry asks
                x.append(f'        <CollidableShape DEF="{b.name}-c{k}" containerField="collidables" translation="{_r(s.p)}" rotation="{_r(axis_angle(s.q))}"><Shape containerField="shape">{_geometry(s)}</Shape></CollidableShape>')
    x.append("      </CollisionCollection>")
    for b in sc.bodies:
        fixed = b.mass == 0
        I = np.diag(b.inertia).ravel() if not fixed else np.eye(3).ravel()
        x.append(f'      <RigidBody DEF="{b.name}-body" containerField="bodies" fixed="{str(fixed).lower()}" mass="{float(b.mass or 1.0)!r}" inertia="{_r(I)}" position="{_r(b.p)}" orientation="{_r(axis_angle(b.q))}" linearVelocity="{_r(b.v)}" angularVelocity="{_r(b.w)}">')
        x += [f'        <CollidableShape USE="{b.name}-c{k}" containerField="geometry"/>' for k in range(len(b.shapes)) if b.collide] + ["      </RigidBody>"]
    for k, j in enumerate(sc.joints):
        tag, ax = ("BallJoint", "") if j.kind == "ball" else ("SingleAxisHingeJoint", f' axis="{_r(j.axis)}"')
        x.append(f'      <{tag} DEF="joint{k}" containerField="joints" anchorPoint="{_r(j.at)}"{ax}><RigidBody USE="{j.a}-body" containerField="body1"/><RigidBody USE="{j.b}-body" containerField="body2"/></{tag}>')
    x.append("    </RigidBodyCollection>")
    for b in motors:
        t, pos = np.asarray(b.path[0], float), np.asarray(b.path[1], float)
        x.append(f'    <PositionInterpolator DEF="{b.name}-motor" key="{_r(t / t[-1])}" keyValue="{_r(pos)}"/>')
        routes += [("Motor", "fraction_changed", f"{b.name}-motor", "set_fraction"), (f"{b.name}-motor", "value_changed", f"{b.name}-body", "position")]
    return x


# ------------------------------------------------------------------------------------------------------------------ reading
def _f(n, k, default="0 0 0"):
    return tuple(float(v) for v in n.get(k, default).replace(",", " ").split())


def _q(aa):
    return turn(aa[:3], aa[3]) if np.linalg.norm(aa[:3]) > 0 else (0, 0, 0, 1)


def _mf(text):
    out, cur, inside, esc = [], "", False, False
    for c in text:
        if esc:
            cur, esc = cur + c, False
        elif inside and c == "\\":
            esc = True
        elif c == '"':
            if inside:
                out.append(cur)
            cur, inside = "", not inside
        elif inside:
            cur += c
    return out


def _shape(n):
    g = n.find("Shape")[-1]
    p, q = _f(n, "translation"), _q(_f(n, "rotation", "0 0 1 0"))
    if g.tag == "Box":
        return Shape("box", list(_f(g, "size", "2 2 2")), p, q)
    if g.tag == "Sphere":
        return Shape("sphere", [float(g.get("radius", 1))], p, q)
    if g.tag == "Cylinder":
        return Shape("cylinder", [float(g.get("radius", 1)), float(g.get("height", 2))], p, q)
    if g.tag == "IndexedFaceSet":
        faces, cur = [], []
        for i in map(int, g.get("coordIndex").replace(",", " ").split()):
            if i < 0:
                faces.append(cur)
                cur = []
            else:
                cur.append(i)
        return Shape("hull", np.reshape(_f(g.find("Coordinate"), "point"), (-1, 3)).tolist(), p, q, faces)
    raise ValueError(f"no collider for {g.tag}")


def read_exam(node):
    value = lambda s, n: next(c for c in s if c.get("name") == n).get("value")
    exams = [Exam(c.get("name"), _mf(value(c, "probe"))[0], _mf(value(c, "probe"))[1:], float(value(c, "expected")), float(value(c, "tolerance")),
                  next(d for d in c if d.get("name") == "expected").get("reference"), _mf(value(c, "formula"))[0], _mf(value(c, "source"))[0], _mf(value(c, "rule"))[0])
             for c in node if c.get("reference") == "question"]
    return exams, float(value(node, "step")), float(value(node, "seconds"))


def read(path) -> Scene:
    """Only the standard physics nodes and the exam are read. The drawn shapes and the recorded run are not looked at."""
    root = ET.parse(path).getroot()
    c = root.find(".//RigidBodyCollection")
    named = {n.get("DEF"): n for n in root.iter() if n.get("DEF")}
    exam = next(n for n in c.findall("MetadataSet") if n.get("name") == "exam")
    if exam.get("reference") != SCHEMA:
        raise ValueError(f"exam is {exam.get('reference')}, this reads {SCHEMA}")
    exams, step, seconds = read_exam(exam)
    hits = c.find("CollisionCollection")
    routes = [(r.get("fromNode"), r.get("fromField"), r.get("toNode"), r.get("toField")) for r in root.iter("ROUTE")]
    bodies = []
    for n in c.findall("RigidBody"):
        fixed = n.get("fixed") == "true"
        name = n.get("DEF").removesuffix("-body")
        shapes = [_shape(named[g.get("USE")] if g.get("USE") else g) for g in n if g.get("containerField") == "geometry"]
        path_ = None
        for a, _, b, field_ in routes:
            if b == n.get("DEF") and field_ == "position":
                clock = next(x for x, _, y, _ in routes if y == a)
                path_ = (np.array(_f(named[a], "key")) * float(named[clock].get("cycleInterval")), np.reshape(_f(named[a], "keyValue"), (-1, 3)))
        I = np.reshape(_f(n, "inertia"), (3, 3))
        if not fixed and abs(I - np.diag(np.diag(I))).max() > 1e-9 * abs(I).max():
            raise ValueError(f"{name}: write the inertia about the body's principal axes")
        bodies.append(Body(name, shapes, 0.0 if fixed else float(n.get("mass")), tuple(np.diag(I)), _f(n, "position"), _q(_f(n, "orientation", "0 0 1 0")),
                           _f(n, "linearVelocity"), _f(n, "angularVelocity"), path_))
    joints = []
    for n in c:
        if n.get("containerField") == "joints":
            a, b = (next(r for r in n if r.get("containerField") == f).get("USE").removesuffix("-body") for f in ("body1", "body2"))
            joints.append(Joint("ball" if n.tag == "BallJoint" else "hinge", a, b, _f(n, "anchorPoint"), _f(n, "axis", "0 0 1")))
    title = next((m.get("content") for m in root.iter("meta") if m.get("name") == "title"), "scene")
    return Scene(title.split(":")[0], bodies, joints, exams, _f(c, "gravity", "0 -9.8 0"), _f(hits, "frictionCoefficients")[0], step, seconds)


def replay(path):
    """The recorded motion instead of the physics: exams, times, poses [frames, bodies, 7], names, and moving or still surfaces by name.

    This works on any X3D file with this exam in it, also after another program has opened and saved it."""
    root = ET.parse(path).getroot()
    exams = next(read_exam(n)[0] for n in root.iter("MetadataSet") if n.get("name") == "exam")
    named = {n.get("DEF"): n for n in root.iter() if n.get("DEF")}
    into = {(r.get("toNode"), r.get("toField").removeprefix("set_")): r.get("fromNode") for r in root.iter("ROUTE")
            if r.get("fromNode") in named and named[r.get("fromNode")].tag.endswith(("Interpolator", "TimeSensor"))}
    span = lambda n: float(named[into[(n, "fraction")]].get("cycleInterval", 1))
    keys = lambda n: np.array(_f(named[n], "key")) * span(n)
    moving = [n for n in root.iter("Transform") if n.get("DEF")]
    clock = [keys(into[k]) for n in moving for k in ((n.get("DEF"), "translation"), (n.get("DEF"), "rotation")) if k in into]
    t = max(clock, key=len) if clock else np.zeros(1)
    P = np.zeros((len(t), len(moving), 7))
    for i, n in enumerate(moving):
        d = n.get("DEF")
        P[:, i, :3], P[:, i, 3:] = _f(n, "translation"), _q(_f(n, "rotation", "0 0 1 0"))
        if (d, "translation") in into:
            k = into[(d, "translation")]
            v = np.reshape(_f(named[k], "keyValue"), (-1, 3))
            P[:, i, :3] = np.stack([np.interp(t, keys(k), v[:, c]) for c in range(3)], 1)
        if (d, "rotation") in into:
            k = into[(d, "rotation")]
            v = np.array([_q(r) for r in np.reshape(_f(named[k], "keyValue"), (-1, 4))])
            v *= np.cumprod(np.r_[1, np.where((v[1:] * v[:-1]).sum(1) < 0, -1, 1)])[:, None]
            q = np.stack([np.interp(t, keys(k), v[:, c]) for c in range(4)], 1)
            P[:, i, 3:] = q / np.linalg.norm(q, axis=1, keepdims=True)
    asked = {a for e in exams for a in e.args}
    plain = {re.sub(r"\W", "_", a): a for a in asked}
    name = lambda d: plain.get(d.removeprefix("OB_"), d)                 # Blender writes OB_plain_panel for plain-panel
    surfaces = {}
    for g in moving:                             # a surface goes by the name of the Transform around it
        for n in g.iter("IndexedFaceSet"):
            c = n.find("Coordinate")
            k = into.get((c.get("DEF"), "point"))
            pts = np.reshape(_f(named[k], "keyValue"), (len(keys(k)), -1, 3)) if k else np.reshape(_f(c, "point"), (1, -1, 3))
            surfaces[name(g.get("DEF"))] = (keys(k) if k else np.zeros(1), pts, np.array(_f(n, "coordIndex"), int))
    return exams, t, P, [name(n.get("DEF")) for n in moving], surfaces
