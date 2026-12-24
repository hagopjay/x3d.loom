"""Each engine takes the neutral scene and gives back poses at every step: run(name, scene) -> Result.

MuJoCo, Rapier (native) and Bullet run here; Box3D, Jolt and Flop Lab run in Node (run_js.mjs). Nothing sleeps, no damping is added.
A cable pulls and never pushes. How each engine does it is in CABLE below, because it decides who can hold a stiff rope."""
from __future__ import annotations
import hashlib, json, subprocess, tempfile, time
from pathlib import Path
import numpy as np
from . import scene as S

HERE = Path(__file__).resolve().parent
CABLE = {"mujoco": "its own pull-only tendon spring", "mujoco-rk4": "its own pull-only tendon spring", "rapier": "spring joint, taken out while slack",
         "box3d": "distance spring that may not push", "bullet": "a force applied before every inner step",
         "jolt": "distance limit with stiffness and damping", "floplab": "rope with compliance (XPBD)"}
JS = ("box3d", "jolt", "floplab")


class Result:
    def __init__(self, engine, version, pose, ms, sc):
        self.engine, self.version, self.pose, self.ms, self.scene = engine, version, np.asarray(pose, float), float(ms), sc
        self.t = np.arange(len(self.pose)) * sc["h"]
    @property
    def hash(self): return hashlib.sha256(np.ascontiguousarray(self.pose, "<f8").tobytes()).hexdigest()[:16]
    @property
    def ok(self): return bool(np.isfinite(self.pose).all() and np.abs(self.pose[..., :3]).max() < 1e4)
    def tension(self): return S.tensions(self.scene, self.pose, self.t)
    def gaps(self): return S.joint_gaps(self.scene, self.pose)


def _wx(q): return (q[3], q[0], q[1], q[2])
def _cuts(sc): return {round(e["t"] / sc["h"]): [x["cut"] for x in sc["events"] if round(x["t"] / sc["h"]) == round(e["t"] / sc["h"])] for e in sc["events"]}


def _loop(sc, step, read, cut):
    out, ms, cuts = [read()], [], _cuts(sc)
    for k in range(sc["steps"]):
        for c in cuts.get(k, ()): cut(c)
        t = time.perf_counter(); step(); ms.append(time.perf_counter() - t); out.append(read())
    return out, 1000 * float(np.median(ms))


# ------------------------------------------------------------------------------------------------------- MuJoCo
def mujoco(sc, integrator="implicitfast"):
    import mujoco as mj
    f = lambda v: " ".join(repr(float(x)) for x in v); X = [f'<mujoco><option gravity="0 {sc["gravity"]} 0" timestep="{sc["h"] / sc["substeps"]!r}" integrator="{integrator}" cone="elliptic" impratio="10" tolerance="1e-10"/><worldbody>']
    for j in sc["joints"] + sc["cables"]:
        for s, p in (("a", "pa"), ("b", "pb")):
            if j[s] is None: X.append(f'<site name="{j["id"]}_{s}" pos="{f(j[p])}"/>')
    for b in sc["bodies"]:
        I = S.inertia(b) if not b["fixed"] else None; sz = {"box": lambda s: [x / 2 for x in s], "sphere": lambda s: s, "capsule": lambda s: [s[0], s[1] / 2], "cylinder": lambda s: [s[0], s[1] / 2]}[b["shape"]](b["size"])
        turn = ' euler="90 0 0"' if b["shape"] in ("capsule", "cylinder") else ""                     # MuJoCo's long axis is z
        X.append(f'<body name="{b["id"]}" pos="{f(b["p"])}" quat="{f(_wx(b["q"]))}">' + ("" if b["fixed"] else f'<freejoint/><inertial pos="0 0 0" mass="{b["mass"]!r}" diaginertia="{f(I)}"/>'))
        X.append(f'<geom name="{b["id"]}" type="{b["shape"]}" size="{f(sz)}"{turn} friction="{b["friction"]} 0 0"' + (' contype="0" conaffinity="0"' if b.get("ghost") else "") + '/>')
        for j in sc["joints"] + sc["cables"]:
            for s, p in (("a", "pa"), ("b", "pb")):
                if j[s] == b["id"]: X.append(f'<site name="{j["id"]}_{s}" pos="{f(j[p])}"/>')
        X.append("</body>")
    X.append("</worldbody><equality>")
    for j in sc["joints"]: X.append(f'<connect site1="{j["id"]}_a" site2="{j["id"]}_b" solref="{2.01 * sc["h"] / sc["substeps"]!r} 1" solimp="0.99 0.9999 0.001"/>')
    X.append("</equality><contact>" + "".join(f'<exclude body1="{j["a"]}" body2="{j["b"]}"/>' for j in sc["joints"] if j["a"] and j["b"]) + "</contact><tendon>")
    for c in sc["cables"]: X.append(f'<spatial name="{c["id"]}" springlength="0 {c["rest"]!r}" stiffness="{c["k"]!r}" damping="{c["c"]!r}"><site site="{c["id"]}_a"/><site site="{c["id"]}_b"/></spatial>')
    X.append("</tendon></mujoco>"); m = mj.MjModel.from_xml_string("".join(X)); d = mj.MjData(m); free = [i for i, b in enumerate(sc["bodies"]) if not b["fixed"]]
    for n, i in enumerate(free):
        b = sc["bodies"][i]; d.qvel[6 * n:6 * n + 3] = b["v"]; d.qvel[6 * n + 3:6 * n + 6] = S.rot(np.array([-b["q"][0], -b["q"][1], -b["q"][2], b["q"][3]]), b["w"])
    fixed = np.array([b["p"] + b["q"] for b in sc["bodies"]])
    def read():
        P = fixed.copy(); q = d.qpos.reshape(-1, 7); P[free, :3] = q[:, :3]; P[free, 3:6] = q[:, 4:]; P[free, 6] = q[:, 3]; return P
    def cut(c): i = m.tendon(c).id; m.tendon_stiffness[i] = 0; m.tendon_damping[i] = 0
    out, ms = _loop(sc, lambda: mj.mj_step(m, d, sc["substeps"]), read, cut)
    return Result("mujoco" if integrator != "RK4" else "mujoco-rk4", mj.__version__, out, ms, sc)


# ------------------------------------------------------------------------------------------------------- Rapier
def rapier(sc, solver_iterations=4):
    import rapier3d as R
    w = R.PhysicsWorld(gravity=(0, sc["gravity"], 0)); ip = w.integration_parameters; ip.dt = sc["h"] / sc["substeps"]; ip.num_solver_iterations = solver_iterations; H = {}
    for b in sc["bodies"]:
        q = b["q"]; n = np.linalg.norm(q[:3]); ang = 2 * np.arctan2(n, q[3]); sa = tuple(np.array(q[:3]) / n * ang) if n > 1e-12 else (0, 0, 0)
        rb = R.RigidBodyBuilder(R.RigidBodyType.FIXED if b["fixed"] else R.RigidBodyType.DYNAMIC).translation(tuple(b["p"])).rotation(sa).linvel(tuple(b["v"])).angvel(tuple(b["w"])).can_sleep(False).gyroscopic_forces(True)
        s = b["size"]; co = {"box": lambda: R.Collider.cuboid(s[0] / 2, s[1] / 2, s[2] / 2), "sphere": lambda: R.Collider.ball(s[0]), "capsule": lambda: R.Collider.capsule_y(s[1] / 2, s[0]), "cylinder": lambda: R.Collider.cylinder(s[1] / 2, s[0])}[b["shape"]]()
        co = co.friction(b["friction"]).restitution(b["bounce"])
        if not b["fixed"]: co = co.mass_properties(R.MassProperties((0, 0, 0), b["mass"], tuple(S.inertia(b))))
        if b.get("ghost"): co = co.collision_groups(R.InteractionGroups(R.Group.NONE, R.Group.NONE))
        H[b["id"]] = w.add_body(rb, [co])
    H[None] = w.add_body(R.RigidBodyBuilder(R.RigidBodyType.FIXED))
    for j in sc["joints"]:
        jb = (R.SphericalJointBuilder() if j["type"] == "ball" else R.RevoluteJointBuilder(tuple(j["axis"]))).local_anchor1(tuple(j["pa"])).local_anchor2(tuple(j["pb"])).contacts_enabled(False)
        w.impulse_joints.insert(H[j["a"]], H[j["b"]], jb.build(), True)
    live = list(sc["cables"])
    hs = [H[b["id"]] for b in sc["bodies"]]
    def read():
        P = []
        for h in hs: b = w.rigid_bodies[h]; p, q = b.translation, b.rotation; P.append([p.x, p.y, p.z, q.i, q.j, q.k, q.w])
        return P
    J = {c["id"]: None for c in live}; ends = [c for c in live]
    def step():                                         # a spring joint pushes as well as pulls, so it is taken out while its cable is slack
        for _ in range(sc["substeps"]):
            if ends:
                L = S.cable_lengths(sc, np.array(read()))
                for c, l in zip(sc["cables"], L):
                    if c["id"] not in J: continue
                    if l > c["rest"] and J[c["id"]] is None:
                        jb = R.SpringJointBuilder(c["rest"], c["k"], c["c"]).local_anchor1(tuple(c["pa"])).local_anchor2(tuple(c["pb"])).spring_model(R.MotorModel.FORCE_BASED).contacts_enabled(True); J[c["id"]] = w.impulse_joints.insert(H[c["a"]], H[c["b"]], jb.build(), True)
                    elif l <= c["rest"] and J[c["id"]] is not None: w.impulse_joints.remove(J[c["id"]], True); J[c["id"]] = None
            w.step()
    def cut(i):
        h = J.pop(i)
        if h is not None: w.impulse_joints.remove(h, True)
    out, ms = _loop(sc, step, read, cut); return Result("rapier", "0.36.1", out, ms, sc)


def _pull(c, e, v):
    """The force on end a of a cable, or None while it is slack: spring and damper, never a push."""
    d = e[1] - e[0]; l = np.linalg.norm(d)
    if l <= c["rest"]: return None
    n = d / l; return max(0.0, c["k"] * (l - c["rest"]) + c["c"] * float((v[1] - v[0]) @ n)) * n


# ------------------------------------------------------------------------------------------------------- Bullet
def bullet(sc, iterations=50):
    import pybullet as p
    c0 = p.connect(p.DIRECT); p.setGravity(0, sc["gravity"], 0, physicsClientId=c0); h = sc["h"] / sc["substeps"]; H = {}
    p.setPhysicsEngineParameter(fixedTimeStep=h, numSolverIterations=iterations, numSubSteps=0, physicsClientId=c0)
    for b in sc["bodies"]:
        s = b["size"]; g = {"box": lambda: dict(shapeType=p.GEOM_BOX, halfExtents=[x / 2 for x in s]), "sphere": lambda: dict(shapeType=p.GEOM_SPHERE, radius=s[0]),
                            "capsule": lambda: dict(shapeType=p.GEOM_CAPSULE, radius=s[0], height=s[1], collisionFrameOrientation=[-.70710678, 0, 0, .70710678]), "cylinder": lambda: dict(shapeType=p.GEOM_CYLINDER, radius=s[0], height=s[1], collisionFrameOrientation=[-.70710678, 0, 0, .70710678])}[b["shape"]]()
        i = p.createMultiBody(0 if b["fixed"] else b["mass"], p.createCollisionShape(physicsClientId=c0, **g), -1, b["p"], b["q"], physicsClientId=c0); H[b["id"]] = i
        kw = {} if b["fixed"] else {"localInertiaDiagonal": list(S.inertia(b)), "linearDamping": 0, "angularDamping": 0, "activationState": p.ACTIVATION_STATE_DISABLE_SLEEPING}
        p.changeDynamics(i, -1, lateralFriction=b["friction"] ** .5, restitution=b["bounce"] ** .5 if b["bounce"] else 0, physicsClientId=c0, **kw)          # Bullet multiplies the pair
        if not b["fixed"]: p.resetBaseVelocity(i, b["v"], b["w"], physicsClientId=c0)
        if b.get("ghost"): p.setCollisionFilterGroupMask(i, -1, 0, 0, physicsClientId=c0)
    for j in sc["joints"]:
        a, bb, pa, pb = j["a"], j["b"], j["pa"], j["pb"]
        if a is None: a, bb, pa, pb = bb, a, pb, pa
        k = p.createConstraint(H[a], -1, H[bb] if bb else -1, -1, p.JOINT_POINT2POINT, [0, 0, 0], pa, pb, physicsClientId=c0); p.changeConstraint(k, maxForce=1e9, physicsClientId=c0)
        if bb: p.setCollisionFilterPair(H[a], H[bb], -1, -1, 0, physicsClientId=c0)
    live = [c for c in sc["cables"]]
    def read(): return [sum(map(list, p.getBasePositionAndOrientation(H[b["id"]], physicsClientId=c0)), []) for b in sc["bodies"]]
    def step():
        for _ in range(sc["substeps"]):
            for c in live:
                e, v = [], []
                for s, k in (("a", "pa"), ("b", "pb")):
                    if c[s] is None: e.append(np.array(c[k], float)); v.append(np.zeros(3)); continue
                    P, Q = p.getBasePositionAndOrientation(H[c[s]], physicsClientId=c0); r = S.rot(np.array(Q), c[k]); lv, av = p.getBaseVelocity(H[c[s]], physicsClientId=c0); e.append(np.array(P) + r); v.append(np.array(lv) + np.cross(av, r))
                f = _pull(c, e, v)
                if f is None: continue
                for s, sg, x in (("a", 1, e[0]), ("b", -1, e[1])):
                    if c[s] is not None: p.applyExternalForce(H[c[s]], -1, list(sg * f), list(x), p.WORLD_FRAME, physicsClientId=c0)
            p.stepSimulation(physicsClientId=c0)
    out, ms = _loop(sc, step, read, lambda i: live.remove(next(c for c in live if c["id"] == i))); p.disconnect(c0); return Result("bullet", "3.2.7", out, ms, sc)


def js(name, sc):
    with tempfile.TemporaryDirectory() as d:
        a, b = Path(d) / "s.json", Path(d) / "r.json"; S.save(sc, a)
        r = subprocess.run(["node", str(HERE.parent / "js" / "run.mjs"), name, str(a), str(b)], capture_output=True, text=True, timeout=600)
        if r.returncode: raise RuntimeError(r.stderr[-1500:])
        o = json.load(open(b)); return Result(name, o["version"], o["pose"], o["ms"], sc)


ENGINES = {"mujoco": mujoco, "mujoco-rk4": lambda sc: mujoco(sc, "RK4"), "rapier": rapier, "box3d": lambda sc: js("box3d", sc), "bullet": bullet, "jolt": lambda sc: js("jolt", sc), "floplab": lambda sc: js("floplab", sc)}
def run(name, sc): return ENGINES[name](sc)
