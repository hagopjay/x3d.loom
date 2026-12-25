"""Numbers for the film, worked out once: python film/data.py FOLDER"""
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from exam import engines  # noqa: E402
from exam.scene import qmul, read, replay, rot  # noqa: E402
from stations import arch, arm, bridge, flood, throw, tower, wrench  # noqa: E402

ROOT, OUT = Path(__file__).resolve().parents[1], Path(sys.argv[1])


def recorded(name):
    _, t, P, names, _ = replay(ROOT / "scenes" / f"{name}.x3d")
    np.savez_compressed(OUT / f"{name}.npz", t=t, P=P.astype(np.float32), names=names)


def spin():
    sc = read(ROOT / "scenes" / "wrench.x3d")
    I, out = np.array(sc.bodies[0].inertia), {}
    for name in ("mujoco-rk4", "mujoco-euler", "mujoco", "rapier"):
        t, P = engines.run(name, sc, h=.001)
        q = P[:, 0, 3:]
        d = qmul(q[1:], q[:-1] * [-1, -1, -1, 1])
        d *= np.sign(d[:, 3:])
        E, _ = wrench.conserved(I, rot(q[:-1] * [-1, -1, -1, 1], 2 * d[:, :3] / .001))
        E = np.convolve(E, np.ones(200) / 200, "valid")[::50]
        out[name.replace("-", "_")] = E / E[0] - 1
    np.savez(OUT / "energy.npz", t=np.arange(len(E)) * .05, **out)


def leaning():
    t, P, lean, fell = arch.tilt_test(keep=4)
    lim = arch.limit()
    a = np.linspace(0, lim["tan"] * .99999, 90)
    L = [arch.limit(tilt=x) for x in a]
    np.savez_compressed(OUT / "arch.npz", t=t, P=P.astype(np.float32), lean=lean, fell=fell, limit=lim["degrees"], at=np.degrees(np.arctan(a)), line=[x["line"] for x in L], share=[x["share"] for x in L])


def growth():
    z = np.load(ROOT / "results" / "bridge-design.npz")
    m = {}
    for i, f in enumerate(z["frames"]):
        v, t, _, _ = bridge.surface(f.astype(float), max(float(z["share"]), .02))
        m[f"v{i}"], m[f"f{i}"] = v.astype(np.float32), t.astype(np.int32)
    np.savez_compressed(OUT / "bridge.npz", c=z["c"], girder=float(z["girder"]), **m)


def water():
    F = [(t, h.astype(np.float32)) for t, h, s, _ in flood.valley(360, 144, blocks=flood.TOWN, seconds=10, fps=24)]
    s = next(flood.valley(360, 144, blocks=flood.TOWN, seconds=0))[2]
    T = np.arange(0, 4.01, .1)
    right = [flood.run1(3, .25, 600, 60.0, t, "right")[1] if t else np.where(np.arange(600) < 300, 3, .25) for t in T]
    wrong = [flood.run1(3, .25, 600, 60.0, t, "wrong")[1] if t else np.where(np.arange(600) < 300, 3, .25) for t in T]
    x = (np.arange(600) + .5) * .1 - 30
    exact = [flood.stoker(3, .25, x, max(t, 1e-6))[0] for t in T]
    np.savez_compressed(OUT / "flood.npz", t=[a for a, _ in F], h=np.array([b for _, b in F]), solid=s, T=T, x=x, right=right, wrong=wrong, exact=exact)


def balls():
    t, P, go, _, _ = arm.throw(seconds=2.6)
    e, o = throw.simulate()
    n = 360
    v = throw.velocity(e[:n])
    tt = np.arange(0, 1.7, 1 / 48)
    X = throw.FROM + v[:, None] * tt[:, None] - np.array([0, throw.G / 2, 0]) * tt[:, None] ** 2
    np.savez_compressed(OUT / "throw.npz", t=t, P=P.astype(np.float32), go=go, land=o, cloud=X.astype(np.float32), tt=tt, C=throw.predict()["C"], chance=throw.predict()["chance"])


def sway():
    g = np.linspace(.4, 1.6, 400)
    f = 1 / (1 + tower.MU)

    def H(g, z, mu=tower.MU):
        a = (2 * z * g) ** 2
        return np.sqrt((a + (g * g - f * f) ** 2) / (a * (g * g - 1 + mu * g * g) ** 2 + (mu * f * f * g * g - (g * g - 1) * (g * g - f * f)) ** 2))
    Z = (.02, .07, math.sqrt(3 * tower.MU / (8 * (1 + tower.MU))), .4)
    np.savez(OUT / "damper.npz", g=g, z=Z, H=[H(g, z) for z in Z], P=[p for p, _ in tower.fixed_points()[0]], top=math.sqrt(1 + 2 / tower.MU))


JOBS = {"spin": spin, "leaning": leaning, "growth": growth, "water": water, "balls": balls, "sway": sway}


def go(n):
    JOBS[n]() if n in JOBS else recorded(n)
    return n


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    with ProcessPoolExecutor(3) as p:
        for n in p.map(go, sys.argv[2:] or ["water", "growth", *(k for k in JOBS if k not in ("water", "growth")), "tautochrone", "wrench", "dominoes", "crane", "tower"]):
            print(n, flush=True)
