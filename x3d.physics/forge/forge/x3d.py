"""The neutral scene as an X3D 4.0 file, and back. The file plays the solved motion in any X3D viewer and still holds the physics.

X3D has bodies, colliders and joints, but no rope. So the RigidBodyCollection carries what the standard can say, switched off
(a viewer that ran it would drop the ropes and let the tower fall), and one MetadataSet carries the ropes and cuts. `read` gives
the same scene back to the last bit: see test_x3d in tests/."""
from __future__ import annotations
import json, math
import xml.etree.ElementTree as ET
from xml.sax.saxutils import quoteattr
import numpy as np
from . import scene as S

LOOK = {"strut": ".87 .89 .92", "box": ".62 .47 .33", "sphere": ".95 .45 .19", "capsule": ".87 .89 .92", "cylinder": ".55 .6 .66"}
RAMP = [(0, (.18, .20, .26)), (.15, (.15, .49, .88)), (.4, (0, .72, .58)), (.7, (.98, .80, .16)), (1.0, (.95, .30, .10))]                         # slack, light, working, hard


def colour(x):
    """Rope colour for tension as a share of the hardest pull. The film, the X3D and the page all use this."""
    x = float(np.clip(x, 0, 1))
    for (a, p), (b, q) in zip(RAMP, RAMP[1:]):
        if x <= b: k = (x - a) / (b - a); return tuple(p[i] + k * (q[i] - p[i]) for i in range(3))
    return RAMP[-1][1]


def _r(v): return " ".join(repr(float(x)) for x in np.ravel(v))
def _s(v, n=4): return " ".join(f"{x:.{n}f}".rstrip("0").rstrip(".") if abs(x) > .5 * 10 ** -n else "0" for x in np.ravel(v))


def axis_angle(q):
    q = np.asarray(q, float); q = q * np.where(q[..., 3:] < 0, -1, 1); n = np.linalg.norm(q[..., :3], axis=-1, keepdims=True); a = 2 * np.arctan2(n, q[..., 3:]); return np.concatenate([np.where(n > 1e-9, q[..., :3] / np.maximum(n, 1e-12), [0, 1, 0]), a], -1)


def _geo(b):
    s = b["size"]
    if b["shape"] == "box": return f'<Box size="{_r(s)}"/>'
    if b["shape"] == "sphere": return f'<Sphere radius="{s[0]!r}"/>'
    return f'<Cylinder radius="{s[0]!r}" height="{s[1]!r}"/>'                      # a capsule draws as its tube; the metadata keeps the true shape


def rope_frames(sc, pose):
    """[frames, ropes, 3+4+1]: middle, turn and length of every rope, for drawing."""
    at = {b["id"]: i for i, b in enumerate(sc["bodies"])}; F = len(pose); out = np.zeros((F, len(sc["cables"]), 8))
    X = lambda c, s: np.broadcast_to(np.array(c["p" + s], float), (F, 3)) if c[s] is None else pose[:, at[c[s]], :3] + S.rot(pose[:, at[c[s]], 3:], c["p" + s])
    for k, c in enumerate(sc["cables"]):
        a, b = X(c, "a"), X(c, "b"); d = b - a; L = np.linalg.norm(d, axis=1); d = d / np.maximum(L, 1e-9)[:, None]; w = 1 + d[:, 1]; q = np.stack([d[:, 2], 0 * w, -d[:, 0], w], 1); q[w < 1e-9] = [1, 0, 0, 0]
        out[:, k, :3] = (a + b) / 2; out[:, k, 3:7] = q / np.linalg.norm(q, axis=1, keepdims=True); out[:, k, 7] = L
    return out


def write(sc, path, result=None, every=2, title=None, rope=.011, full=None, look=None, engine="", up=None):
    """result: an engines.Result to play back; every: keep one frame in so many."""
    x = ['<?xml version="1.0" encoding="UTF-8"?>', '<!DOCTYPE X3D PUBLIC "ISO//Web3D//DTD X3D 4.0//EN" "https://www.web3d.org/specifications/x3d-4.0.dtd">', '<X3D profile="Interchange" version="4.0" xmlns:xsd="http://www.w3.org/2001/XMLSchema-instance" xsd:noNamespaceSchemaLocation="https://www.web3d.org/specifications/x3d-4.0.xsd">', "  <head>", '    <component name="RigidBodyPhysics" level="2"/>', '    <component name="Core" level="1"/>',
         f'    <meta name="title" content={quoteattr(title or sc["name"])}/>', f'    <meta name="generator" content="x3d.physics/forge ({S.SCHEMA})"/>', f'    <meta name="description" content={quoteattr("Solved by " + engine + ". Ropes are in MetadataSet forge-ropes, because X3D 4.0 has no rope or spring joint.") if engine else quoteattr("Not solved yet.")}/>', "  </head>", "  <Scene>"]
    P = None if result is None else np.asarray(result.pose)[::every]; T = None if result is None else np.asarray(result.tension())[::every]
    p0 = np.array([b["p"] + b["q"] for b in sc["bodies"]]) if P is None else P[0]; top = float(max(b["p"][1] for b in sc["bodies"]))
    look = look or ((0, max(1.0, top * .55), max(4.0, top * 2.2)), (0, max(.5, top * .5), 0)); eye, to = map(np.array, look); d = to - eye; yaw = math.atan2(-d[0], -d[2]); pitch = math.atan2(d[1], math.hypot(d[0], d[2])); qy, qx = np.array([0, math.sin(yaw / 2), 0, math.cos(yaw / 2)]), np.array([math.sin(pitch / 2), 0, 0, math.cos(pitch / 2)])
    q = np.r_[qy[3] * qx[:3] + qx[3] * qy[:3] + np.cross(qy[:3], qx[:3]), qy[3] * qx[3] - qy[:3] @ qx[:3]]
    x += [f'    <Viewpoint description="Tower" position="{_s(eye)}" orientation="{_s(axis_angle(q), 5)}" centerOfRotation="{_s(to)}"/>', '    <NavigationInfo type=\'"EXAMINE" "ANY"\' headlight="false"/>', '    <Background skyColor=".085 .1 .13"/>', '    <DirectionalLight direction="-.5 -1 -.45" intensity=".9" ambientIntensity=".35"/>', '    <DirectionalLight direction=".7 -.4 .3" intensity=".35"/>']
    routes = []
    if P is not None: key = _s(np.linspace(0, 1, len(P)), 5); x.append(f'    <TimeSensor DEF="Clock" cycleInterval="{len(P) * every * sc["h"]:.4f}" loop="true"/>')
    for i, b in enumerate(sc["bodies"]):
        if b["fixed"]: size = [9, .02, 9] if b["id"] == "floor" else b["size"]; y = b["p"][1] + (b["size"][1] / 2 - .01 if b["id"] == "floor" else 0); x.append(f'    <Transform DEF="{b["id"]}" translation="{b["p"][0]} {y} {b["p"][2]}"><Shape><Appearance><Material diffuseColor=".17 .19 .23"/></Appearance><Box size="{_s(size)}"/></Shape></Transform>'); continue
        x.append(f'    <Transform DEF="{b["id"]}" translation="{_s(p0[i, :3], 5)}" rotation="{_s(axis_angle(p0[i, 3:]), 5)}"><Shape><Appearance><Material diffuseColor="{LOOK[b["shape"]]}" specularColor=".4 .4 .4" shininess=".5"/></Appearance>{_geo(b)}</Shape></Transform>')
        if P is not None:
            x.append(f'    <PositionInterpolator DEF="{b["id"]}-p" key="{key}" keyValue="{_s(P[:, i, :3])}"/>'); x.append(f'    <OrientationInterpolator DEF="{b["id"]}-r" key="{key}" keyValue="{_s(axis_angle(P[:, i, 3:]))}"/>'); routes += [("Clock", "fraction_changed", f'{b["id"]}-{k}', "set_fraction") for k in "pr"] + [(f'{b["id"]}-p', "value_changed", b["id"], "translation"), (f'{b["id"]}-r', "value_changed", b["id"], "rotation")]
    R = rope_frames(sc, p0[None] if P is None else P); hi = full or (float(T[0].max()) * 1.3 if T is not None and T.size else 1.0); cuts = {e["cut"]: e["t"] for e in sc["events"]}
    for k, c in enumerate(sc["cables"]):
        n = c["id"]; r = R[0, k]; x.append(f'    <Transform DEF="{n}" translation="{_s(r[:3])}" rotation="{_s(axis_angle(r[3:7]))}" scale="1 {r[7]:.4f} 1"><Shape><Appearance><Material DEF="{n}-m" diffuseColor=".08 .08 .08" emissiveColor="{_s(colour(T[0, k] / hi) if T is not None else (.15, .49, .88), 3)}"/></Appearance><Cylinder radius="{rope}" height="1"/></Shape></Transform>')
        if P is None: continue
        gone = np.arange(len(P)) * every * sc["h"] >= cuts.get(n, 1e9); sy = np.where(gone, 1e-4, R[:, k, 7]); thin = np.where(gone, 1e-4, 1.0)
        for tag, val, f in (("p", _s(R[:, k, :3]), "translation"), ("s", _s(np.stack([thin, sy, thin], 1)), "scale")): x.append(f'    <PositionInterpolator DEF="{n}-{tag}" key="{key}" keyValue="{val}"/>'); routes += [("Clock", "fraction_changed", f"{n}-{tag}", "set_fraction"), (f"{n}-{tag}", "value_changed", n, f)]
        x.append(f'    <OrientationInterpolator DEF="{n}-r" key="{key}" keyValue="{_s(axis_angle(R[:, k, 3:7]))}"/>'); x.append(f'    <ColorInterpolator DEF="{n}-c" key="{key}" keyValue="{_s(np.array([colour(v / hi) for v in T[:, k]]), 3)}"/>'); routes += [("Clock", "fraction_changed", f"{n}-r", "set_fraction"), (f"{n}-r", "value_changed", n, "rotation"), ("Clock", "fraction_changed", f"{n}-c", "set_fraction"), (f"{n}-c", "value_changed", f"{n}-m", "emissiveColor")]
    x.append(f'    <RigidBodyCollection DEF="Physics" enabled="false" gravity="0 {sc["gravity"]!r} 0" iterations="{sc["substeps"]}">')
    keep = {k: v for k, v in sc.items() if k not in ("bodies", "joints", "cables", "events", "gravity", "substeps", "schema")}
    x += ['      <MetadataSet containerField="metadata" name="forge-scene" reference="x3d.physics/forge">', f'        <MetadataString containerField="value" name="schema" value=\'"{S.SCHEMA}"\'/>', f'        <MetadataString containerField="value" name="rest-of-scene" value={_js(keep)}/>', '        <MetadataSet containerField="value" name="forge-ropes" reference="pull only; k in N/m, c in N s/m, rest in m">']
    x += [f'          <MetadataString containerField="value" name="{c["id"]}" value={_js(c)}/>' for c in sc["cables"]] + ["        </MetadataSet>"]
    if sc["events"]: x.append(f'        <MetadataString containerField="value" name="events" value={_js(sc["events"])}/>')
    x.append("      </MetadataSet>")
    for b in sc["bodies"]:
        rest = {k: v for k, v in b.items() if k not in ("id", "mass", "p", "v", "w", "fixed")}; I = [0.0] * 9 if b["fixed"] else np.diag(S.inertia(b)).ravel()
        x.append(f'      <RigidBody DEF="{b["id"]}-body" containerField="bodies" fixed="{str(b["fixed"]).lower()}" mass="{b["mass"] or 1.0!r}" position="{_r(b["p"])}" orientation="{_r(axis_angle(b["q"]))}" linearVelocity="{_r(b["v"])}" angularVelocity="{_r(b["w"])}" inertia="{_r(I)}">')
        x.append(f'        <MetadataString containerField="metadata" name="{b["id"]}" value={_js(rest)}/>'); off = ' enabled="false"' if b.get("ghost") else ""; x.append(f'        <CollidableShape containerField="geometry"{off} translation="{_s(b["p"])}" rotation="{_s(axis_angle(b["q"]))}"><Shape containerField="shape">{_geo(b)}</Shape></CollidableShape>'); x.append("      </RigidBody>")
    B = {b["id"]: b for b in sc["bodies"]}
    for j in sc["joints"]:
        w = j["pa"] if j["a"] is None else np.array(B[j["a"]]["p"]) + S.rot(np.array(B[j["a"]]["q"]), j["pa"]); tag = "BallJoint" if j["type"] == "ball" else "SingleAxisHingeJoint"; ax = "" if j["type"] == "ball" else f' axis="{_r(j["axis"] if j["a"] is None else S.rot(np.array(B[j["a"]]["q"]), j["axis"]))}"'
        ends = "".join(f'<RigidBody USE="{(j[s] or "floor")}-body" containerField="{f}"/>' for s, f in (("a", "body1"), ("b", "body2"))); x.append(f'      <{tag} DEF="joint-{j["id"]}" containerField="joints" anchorPoint="{_r(w)}"{ax}><MetadataString containerField="metadata" name="{j["id"]}" value={_js(j)}/>{ends}</{tag}>')
    x += ["    </RigidBodyCollection>"] + [f'    <ROUTE fromNode="{a}" fromField="{b}" toNode="{c}" toField="{d}"/>' for a, b, c, d in routes] + ["  </Scene>", "</X3D>", ""]; open(path, "w").write("\n".join(x)); return path


def _js(o):
    """JSON inside an MFString: one string, with X3D's own backslash rule for quotes."""
    s = json.dumps(o, separators=(",", ":")).replace("\\", "\\\\").replace('"', '\\"'); return quoteattr(f'"{s}"', {'"': "&quot;"})


def _un(v): return json.loads(v.strip()[1:-1].replace('\\"', '"').replace("\\\\", "\\"))


def read(path):
    c = ET.parse(path).getroot().find(".//RigidBodyCollection"); m = c.find("MetadataSet"); by = {n.get("name"): n for n in m}; sc = {"schema": by["schema"].get("value").strip('"'), **_un(by["rest-of-scene"].get("value"))}
    if sc["schema"] != S.SCHEMA: raise ValueError(f"made for {sc['schema']}, this reads {S.SCHEMA}")
    f = lambda n, k: [float(x) for x in n.get(k).split()]; sc.update(gravity=f(c, "gravity")[1], substeps=int(c.get("iterations")), bodies=[], joints=[], cables=[_un(n.get("value")) for n in by["forge-ropes"]], events=_un(by["events"].get("value")) if "events" in by else [])
    for n in c.findall("RigidBody"):
        t = n.find("MetadataString"); fixed = n.get("fixed") == "true"; sc["bodies"].append({"id": t.get("name"), "mass": 0.0 if fixed else float(n.get("mass")), "p": f(n, "position"), "v": f(n, "linearVelocity"), "w": f(n, "angularVelocity"), "fixed": fixed, **_un(t.get("value"))})
    sc["joints"] = [_un(n.find("MetadataString").get("value")) for n in c if n.get("containerField") == "joints"]; return sc
