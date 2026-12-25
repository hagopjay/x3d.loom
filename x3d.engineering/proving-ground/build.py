"""Make every scene in scenes/ from its station, with the motion recorded by MuJoCo or by the station's own solver.

    python build.py [names]"""
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from exam import engines
from exam.scene import Body, Exam, Scene, Shape, _s, write
from stations import arch, arm, bridge, crane, dominoes, flood, tautochrone, throw, tower, wrench

HERE = Path(__file__).resolve().parent
OUT = HERE / "scenes"


def rigid(name, sc):
    t, P = engines.mujoco(sc)
    import mujoco
    write(sc, OUT / f"{name}.x3d", P, t, f"MuJoCo {mujoco.__version__}, step {sc.step} s")
    return P


def tower_scene():
    dt, seconds = .005, 28.0
    t, acc = tower.quake(seconds, dt)
    acc, ground = tower.ground_motion(acc, dt)
    bare, held = tower.shake(acc, dt, False), tower.shake(acc, dt, True)
    n = tower.N
    bodies, P = [Body("table", [Shape("box", [4.6, .12, 2.2], (0, -.06, 0))], colour="0.75 0.78 0.83")], [np.stack([ground, 0 * t, 0 * t], 1)]
    for tag, x0, u, c in (("bare", -1.1, bare, "0.96 0.45 0.19"), ("held", 1.1, held, "0.15 0.49 0.88")):
        for i in range(n):
            y = (i + 1) * tower.HEIGHT
            bodies.append(Body(f"{tag}{i + 1}", [Shape("box", [.8, .06, .8])], p=(x0, y, 0), colour=c))
            P.append(np.stack([x0 + ground + u[:, i], y + 0 * t, 0 * t], 1))
    y = (n + .55) * tower.HEIGHT
    bodies.append(Body("mass", [Shape("sphere", [.17])], p=(1.1, y, 0), colour="0.98 0.75 0.14"))
    P.append(np.stack([1.1 + ground + held[:, n], y + 0 * t, 0 * t], 1))
    P = np.concatenate([np.stack(P, 1), np.tile([0, 0, 0, 1.0], (len(t), len(P), 1))], 2)
    f = tower.frequency(1) / (2 * math.pi)
    e = [Exam("first frequency of the bare tower", "beat", ["bare10", "table", "x", 17], f, .005 * f, "Hz", "f1 = sqrt(k/m)/pi sin(pi / 42)", "exact for ten equal storeys")]
    write(Scene("tower", bodies, [], e, step=dt, seconds=seconds, view=((0, 2.6, 9.5), (0, 2.2, 0)), about="Two ten-storey towers on a shaking table. One carries a tuned hanging mass."),
          OUT / "tower.x3d", P, t, "Newmark average acceleration, step 0.005 s", keep=30, physics=False)


def sheet(name, pts, nx, nz, times, colour, whole):
    """A surface of water that moves: pts [frames, nz, nx, 3]. One clock drives every surface, because Blender has only one timeline."""
    f = [f"{i + nx * j} {i + nx * (j + 1)} {i + 1 + nx * (j + 1)} {i + 1 + nx * j} -1" for j in range(nz - 1) for i in range(nx - 1)]
    if times[-1] < whole:
        times, pts = [*times, whole], np.concatenate([pts, pts[-1:]])
    return [f'    <Transform DEF="{name}"><Shape><Appearance><Material diffuseColor="{colour}" specularColor="0.6 0.6 0.6" shininess="0.7" transparency="0.1"/></Appearance><IndexedFaceSet solid="false" creaseAngle="3" coordIndex="{" ".join(f)}"><Coordinate DEF="{name}-points" point="{_s(pts[0], 3)}"/></IndexedFaceSet></Shape></Transform>',
            f'    <CoordinateInterpolator DEF="{name}-move" key="{_s(np.array(times) / whole, 6)}" keyValue="{_s(pts, 3)}"/>',
            f'    <ROUTE fromNode="Clock" fromField="fraction_changed" toNode="{name}-move" toField="set_fraction"/>', f'    <ROUTE fromNode="{name}-move" fromField="value_changed" toNode="{name}-points" toField="point"/>']


def flood_scene():
    hl, hr = flood.DEEP, flood.SHALLOW
    _, _, (hm, um, s) = flood.stoker(hl, hr, np.zeros(1), 1.0)
    times = np.arange(0, 4.01, .1)
    rows = [np.where(np.linspace(-25, 25, 1000) < 0, hl, hr)] + [flood.run1(hl, hr, 1000, 50.0, t)[1] for t in times[1:]]
    x = (np.arange(1000) + .5) * .05
    keep = np.arange(0, 1000, 4)
    pts = np.array([[[[x[i], h[i], z] for i in keep] for z in (13.0, 15.0)] for h in rows])
    extra = ['    <TimeSensor DEF="Clock" cycleInterval="8" loop="true"/>'] + sheet("channel", pts, len(keep), 2, times, "0.15 0.49 0.88", 8.0)
    F, T = [], []
    for k, (t, h, solid, _) in enumerate(flood.valley(180, 72, blocks=flood.TOWN, seconds=8, fps=8)):
        q = np.where(solid, np.nan, h)
        F.append(np.nan_to_num(q, nan=.1)[::2, ::2])
        T.append(t)
    F = np.array(F)
    dx = 50 / 180
    X, Z = np.meshgrid((np.arange(180) + .5)[::2] * dx, (np.arange(72) + .5)[::2] * dx - 10)
    extra += sheet("valley", np.stack([np.broadcast_to(X, F.shape), F, np.broadcast_to(Z, F.shape)], -1), 90, 36, T, "0.2 0.55 0.9", 8.0)
    town = [Body("ground", [Shape("box", [50, .2, 27], (25, -.1, 3))], colour="0.80 0.77 0.70")]
    town += [Body(f"house{i}", [Shape("box", [b - a, 3.4, d - c], (0, 1.7, 0))], p=((a + b) / 2, 0, (c + d) / 2), colour="0.96 0.45 0.19" if i % 2 else "0.93 0.82 0.62") for i, (a, b, c, d) in enumerate(flood.TOWN)]
    e = [Exam("speed of the wall of water in the channel", "runs", ["channel", (hm + hr) / 2, 1.0, 4.0], s, .01 * s, "m/s", "s = h2 u2 / (h2 - h1)", "Stoker 1957")]
    write(Scene("flood", town, [], e, step=0.0, seconds=8.0, view=((25, 22, 34), (25, 0, 0)), about="A dam 3 m deep vanishes. A straight channel with an exact answer runs beside a valley with a town."),
          OUT / "flood.x3d", engine="shallow water, HLLC with second order in space and time", physics=False, extra=extra)


def bridge_scene():
    z = np.load(HERE / "results" / "bridge-design.npz")
    v, f, V, want = bridge.surface(z["frames"][-1].astype(float), float(z["share"]))
    index = " ".join(f"{a} {b} {c} -1" for a, b, c in f)
    extra = [f'    <Transform DEF="steel"><Shape><Appearance><Material diffuseColor="0.96 0.45 0.19" specularColor="0.3 0.3 0.3"/></Appearance><IndexedFaceSet creaseAngle="0.7" coordIndex="{index}"><Coordinate point="{_s(v, 4)}"/></IndexedFaceSet></Shape></Transform>']
    e = [Exam("steel in the bridge", "holds", ["steel"], want, .005 * want, "m3", "V = sum of a . (b x c) / 6", "divergence theorem; the design may use this much and no more")]
    write(Scene("bridge", [], [], e, step=0.0, seconds=0.0, view=((22, 12, 30), (0, 3.5, 0)), about="A 40 m footbridge that an optimiser grew out of a solid block."), OUT / "bridge.x3d", engine="minimum compliance, 3D bricks", physics=False, extra=extra)
    bridge.stl(v * 10, f, HERE / "scenes" / "bridge-1-to-100.stl")


def arm_scene():
    t, P, go, state, _ = arm.throw(seconds=2.4)
    from exam.scene import turn
    side = turn((0, 0, 1), -math.pi / 2)
    L = arm.L
    rod = lambda r, l: [Shape("cylinder", [r, l], (l / 2, 0, 0), side), Shape("sphere", [r * 1.25])]
    b = [Body("floor", [Shape("box", [8, .1, 4], (2.5, -.05, 0))], colour="0.84 0.86 0.89"), Body("base", [Shape("cylinder", [.17, .56], (0, .28, 0))], p=(float(arm.BASE[0]), 0, 0), colour="0.3 0.33 0.4"), throw.hoop()]
    move = [Body("yaw", [Shape("sphere", [.14])], colour="0.3 0.33 0.4"), Body("upper", rod(.075, L[0]), colour="0.15 0.49 0.88"), Body("fore", rod(.06, L[1]), colour="0.15 0.49 0.88"),
            Body("hand", rod(.045, L[2] - throw.BALL), colour="0.3 0.33 0.4"), Body("ball", [Shape("sphere", [throw.BALL])], colour="0.98 0.75 0.14")]
    still = np.array([[*x.p, *x.q] for x in b], float)
    P = np.concatenate([np.tile(still, (len(t), 1, 1)), P], 1)
    e = [Exam("the arm's throw passes through the hoop", "near", ["ball", *throw.TO], 0.0, throw.HOOP - throw.BALL, "m", "closer to the middle than the hoop's radius less the ball's", "geometry", "below")]
    write(Scene("throw-arm", b + move, [], e, step=.0005, seconds=2.4, view=((2.2, 2.2, 6.6), (2.2, 1.6, 0)), about="A torque-driven arm winds up, throws and follows through."), OUT / "throw-arm.x3d", P, t, "MuJoCo, computed torque", physics=False)


def arches(k):
    lim = arch.limit()["degrees"]
    rigid(*(("arch-stands", arch.scene(lim - .5, True, name="arch that stands")), ("arch-falls", arch.scene(lim + .5, False, name="arch that falls")))[k])


JOBS = {"tautochrone": lambda: rigid("tautochrone", tautochrone.scene()), "wrench": lambda: rigid("wrench", wrench.scene()), "dominoes": lambda: rigid("dominoes", dominoes.scene()),
        "arch-stands": lambda: arches(0), "arch-falls": lambda: arches(1), "crane": lambda: rigid("crane", crane.scene()), "tower": tower_scene, "bridge": bridge_scene, "flood": flood_scene,
        "throw": lambda: rigid("throw", throw.scene()), "throw-arm": arm_scene}


def make(n):
    JOBS[n]()
    return n


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    with ProcessPoolExecutor(4) as p:
        for n in p.map(make, sys.argv[1:] or list(JOBS)):
            print("made", n, flush=True)
