"""One neutral scene for every engine: plain JSON, SI units, Y up, quaternions x y z w.

{"schema": "x3d.forge-scene/1", "name", "gravity": -9.81, "h": 1/60, "substeps": 4, "steps": 600,
 "bodies": [{"id", "shape": "box|sphere|capsule|cylinder", "size": box [x,y,z] | sphere [r] | capsule/cylinder [r, length], long axis y;
             a capsule's length is between its end centres), "mass", "p", "q", "v", "w", "fixed", "friction", "bounce"}],
 "joints": [{"id", "type": "ball|hinge", "a", "b" (null = the world), "pa", "pb" (in each body's own frame), "axis" (in a's frame)}],
 "cables": [{"id", "a", "b", "pa", "pb", "rest", "k" N/m, "c" N s/m, "group"}],      pull only; k = EA / rest
 "events": [{"t": seconds, "cut": cable id}]}"""
from __future__ import annotations
import json, math
import numpy as np

SCHEMA = "x3d.forge-scene/1"


def new(name, seconds=5.0, h=1 / 60, substeps=4, gravity=-9.81):
    return {"schema": SCHEMA, "name": name, "gravity": gravity, "h": h, "substeps": substeps, "steps": round(seconds / h),
            "bodies": [], "joints": [], "cables": [], "events": []}


def body(sc, id, shape, size, mass, p, q=(0, 0, 0, 1), v=(0, 0, 0), w=(0, 0, 0), fixed=False, friction=0.6, bounce=0.0, **extra):
    sc["bodies"].append({"id": id, "shape": shape, "size": [float(s) for s in size], "mass": float(mass), "p": [float(x) for x in p],
                         "q": [float(x) for x in q], "v": list(map(float, v)), "w": list(map(float, w)), "fixed": fixed,
                         "friction": friction, "bounce": bounce, **extra})
    return id


def floor(sc, friction=0.6, bounce=0.0): return body(sc, "floor", "box", (40, 1, 40), 0, (0, -0.5, 0), fixed=True, friction=friction, bounce=bounce)


def quat_y_to(d):
    """The shortest turn that takes +y to direction d."""
    d = np.asarray(d, float) / np.linalg.norm(d); w = 1 + d[1]
    if w < 1e-9: return (1.0, 0.0, 0.0, 0.0)
    q = np.array([d[2], 0.0, -d[0], w]); return tuple(q / np.linalg.norm(q))


def rot(q, v):
    q = np.asarray(q, float); v = np.asarray(v, float); u = q[..., :3]; t = 2 * np.cross(u, v)
    return v + q[..., 3:4] * t + np.cross(u, t)


def inertia(b):
    """Principal moments about the body's own axes. A capsule counts as a cylinder with half-ball ends."""
    m, s = b["mass"], b["size"]
    if b["shape"] == "box": x, y, z = s; return m / 12 * np.array([y * y + z * z, x * x + z * z, x * x + y * y])
    if b["shape"] == "sphere": return np.full(3, 0.4 * m * s[0] ** 2)
    r, L = s
    if b["shape"] == "cylinder": return np.array([m * (3 * r * r + L * L) / 12, m * r * r / 2, m * (3 * r * r + L * L) / 12])
    vc, vs = math.pi * r * r * L, 4 / 3 * math.pi * r ** 3; mc, ms = m * vc / (vc + vs), m * vs / (vc + vs)
    side = mc * (3 * r * r + L * L) / 12 + ms * (0.4 * r * r + L * L / 4 + 3 * L * r / 8); return np.array([side, mc * r * r / 2 + ms * 0.4 * r * r, side])


def cable_lengths(sc, pose):
    """pose [..., bodies, 7] -> [..., cables] end-to-end distance."""
    at = {b["id"]: i for i, b in enumerate(sc["bodies"])}; out = []
    for c in sc["cables"]:
        e = [np.asarray(c[k]) if c[s] is None else pose[..., at[c[s]], :3] + rot(pose[..., at[c[s]], 3:], c[k]) for s, k in (("a", "pa"), ("b", "pb"))]
        out.append(np.linalg.norm(e[1] - e[0], axis=-1))
    return np.stack(out, -1) if out else np.zeros(pose.shape[:-2] + (0,))


def tensions(sc, pose, t=None):
    """What each cable pulls with, read from its stretch: the same yardstick for every engine. Cut cables read 0 after the cut."""
    k = np.array([c["k"] for c in sc["cables"]]); r = np.array([c["rest"] for c in sc["cables"]])
    F = np.maximum(0, cable_lengths(sc, pose) - r) * k
    if t is not None:
        ids = [c["id"] for c in sc["cables"]]
        for e in sc["events"]: F[np.asarray(t) >= e["t"] - 1e-9, ids.index(e["cut"])] = 0
    return F


def joint_gaps(sc, pose):
    """[..., joints]: how far each joint's two halves have come apart, in metres."""
    at = {b["id"]: i for i, b in enumerate(sc["bodies"])}; out = []
    for j in sc["joints"]:
        e = [np.broadcast_to(np.asarray(j[k], float), pose.shape[:-2] + (3,)) if j[s] is None else pose[..., at[j[s]], :3] + rot(pose[..., at[j[s]], 3:], j[k]) for s, k in (("a", "pa"), ("b", "pb"))]
        out.append(np.linalg.norm(e[1] - e[0], axis=-1))
    return np.stack(out, -1)


def save(sc, path): json.dump(sc, open(path, "w"), indent=1)
def load(path):
    sc = json.load(open(path))
    if sc.get("schema") != SCHEMA: raise ValueError(f"{path} is not {SCHEMA}")
    return sc
