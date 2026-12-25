"""Station 4, bounds from both sides. How far can a dry stone arch lean before it falls?

Heyman's safe theorem (1966): if any set of forces fits inside the stones, the arch stands. That is a lower bound. Its twin: if any way of
falling gives gravity work to do, it falls. That is an upper bound. As linear programs the two are duals, so they meet, and the answer
needs no simulation. Stones do not crush, joints carry no tension, and friction is the scene's."""
import math

import numpy as np
from scipy.optimize import linprog

from exam.scene import Body, Exam, Scene, Shape

R, THICK, DEEP, N, MU = 2.0, .36, .8, 13, .7    # mean radius, thickness, depth in metres, stones, friction
DENSITY = 2400.0


def stones(n=N, thick=THICK):
    """Corners of each stone in the plane [n, 4, 2]: inner-right, outer-right, outer-left, inner-left, from the right foot over the top."""
    a = np.linspace(0, math.pi, n + 1)
    ri, ro = R - thick / 2, R + thick / 2
    c = np.stack([np.cos(a), np.sin(a)], 1)
    return np.stack([ri * c[:-1], ro * c[:-1], ro * c[1:], ri * c[1:]], 1)


def area_centre(q):
    x, y = q[:, 0], q[:, 1]
    x1, y1 = np.roll(x, -1), np.roll(y, -1)
    k = x * y1 - x1 * y
    A = k.sum() / 2
    return A, np.array([((x + x1) * k).sum(), ((y + y1) * k).sum()]) / (6 * A)


def limit(n=N, thick=THICK, mu=MU, tilt=None):
    """The steepest lean, as tan(angle), that some set of joint forces can hold. Returns forces, and the falling motion from the dual.

    Unknown at each joint: a push at its inner and its outer edge, and a slide force, all in the plane. In a frame that leans with the ground
    gravity is W(sin, -cos). Dividing by cos leaves weights W and a sideways load W tan, which is linear in the unknown tan."""
    q = stones(n, thick)
    A, c = zip(*(area_centre(s) for s in q))
    A, c = np.array(A), np.array(c)
    W = A * DENSITY * DEEP * 9.81
    a = np.linspace(0, math.pi, n + 1)
    ri, ro = R - thick / 2, R + thick / 2
    edge = [np.stack([rr * np.cos(a), rr * np.sin(a)], 1) for rr in (ri, ro)]
    normal, along = np.stack([-np.sin(a), np.cos(a)], 1), np.stack([np.cos(a), np.sin(a)], 1)       # joint k pushes stone k forward along +normal, and stone k-1 back
    nv = 3 * (n + 1) + 1                        # n_inner, n_outer, slide for each joint, then tan
    E, b = np.zeros((3 * n, nv)), np.zeros(3 * n)
    scale = W.mean()
    for i in range(n):
        for k, sign in ((i, 1), (i + 1, -1)):
            for j, (at, d) in enumerate(((edge[0][k], normal[k]), (edge[1][k], normal[k]), (edge[0][k], along[k]))):
                r = at - c[i]
                E[3 * i:3 * i + 3, 3 * k + j] = sign * np.array([d[0], d[1], r[0] * d[1] - r[1] * d[0]])
        E[3 * i, -1] = W[i] / scale
        b[3 * i + 1] = W[i] / scale
    F, g = [], []
    for k in range(n + 1):
        for s in (1, -1):
            row = np.zeros(nv)
            row[3 * k:3 * k + 3] = -mu, -mu, s
            F.append(row)
            g.append(0.0)
    cost = np.zeros(nv)
    cost[-1] = -1
    bounds = [(0, None), (0, None), (None, None)] * (n + 1) + [(0, None)]
    if tilt is not None:                        # forces that hold a given lean, with the least greatest edge push, for drawing the thrust line
        bounds[-1] = (tilt, tilt)
        cost = np.zeros(nv)
        cost[0::3][:n + 1] = cost[1::3][:n + 1] = 1
    s = linprog(cost, np.array(F), np.array(g), E, b, bounds, method="highs")
    if not s.success:
        return None
    f = s.x[:-1].reshape(-1, 3)
    share = f[:, 1] / np.maximum(f[:, 0] + f[:, 1], 1e-12)                # 0: push at the inner edge, 1: at the outer edge
    line = edge[0] + share[:, None] * (edge[1] - edge[0])
    motion = -s.eqlin.marginals.reshape(-1, 3)
    return {"tan": float(s.x[-1]), "degrees": math.degrees(math.atan(s.x[-1])), "line": line, "share": share, "motion": motion, "centres": c,
            "upper": float(-(b @ s.eqlin.marginals)) if tilt is None else None, "force": (f[:, 0] + f[:, 1]) * scale}


def thinnest(n, mu=50.0):
    """The thinnest half-circle that stands on the level, as thickness over mean radius. Milankovitch (1907): 0.1075 for endless stones."""
    lo, hi = .05, .3
    for _ in range(34):
        m = (lo + hi) / 2
        ok = limit(n, m * R, mu, 0.0) is not None
        lo, hi = (lo, m) if ok else (m, hi)
    return hi


def hull(q, deep=DEEP):
    A, c = area_centre(q)
    p = [[*(v - c), z] for z in (deep / 2, -deep / 2) for v in q]
    return A, c, p, [[0, 1, 2, 3], [7, 6, 5, 4], [0, 4, 5, 1], [1, 5, 6, 2], [2, 6, 7, 3], [3, 7, 4, 0]]


def solid(p, faces, density):
    """Mass and principal inertia of a prism with its centre at the origin. Exact, from tetrahedra."""
    p = np.array(p)
    m, C = 0.0, np.zeros((3, 3))
    S = (np.ones((3, 3)) + np.eye(3)) / 120
    for f in faces:
        for k in range(1, len(f) - 1):
            T = p[[f[0], f[k], f[k + 1]]]
            d = np.linalg.det(T)
            m += d / 6
            C += d * T.T @ S @ T
    return density * m, density * (np.trace(C) * np.eye(3) - C)


def scene(lean=0.0, stand=True, step=.001, seconds=4.0, name="arch"):
    """The ground stays level in the file and gravity leans, which is the same thing seen from the table."""
    bodies = [Body("ground", [Shape("box", [26, .4, 12], (0, -.2, 0))], colour="0.82 0.84 0.87")]
    for i, q in enumerate(stones()):
        _, c, p, faces = hull(q)
        m, I = solid(p, faces, DENSITY)
        m = float(m)
        w, V = np.linalg.eigh(I)                 # turn the body so that its own axes are the principal ones
        if np.linalg.det(V) < 0:
            V[:, 0] *= -1
        from scipy.spatial.transform import Rotation
        qq = tuple(Rotation.from_matrix(V).as_quat())
        bodies.append(Body(f"stone{i}", [Shape("hull", (np.array(p) @ V).tolist(), faces=faces)], m, tuple(w), (float(c[0]), float(c[1]), 0), qq,
                           colour="0.96 0.45 0.19" if i == N // 2 else ("0.93 0.82 0.62" if i % 2 else "0.87 0.74 0.53")))
    t = math.radians(lean)
    lim = limit()["degrees"]
    names = [f"stone{i}" for i in range(N)]
    e = Exam("stands" if stand else "falls", "moved", names, .05 if stand else .5, 0.0, "m", "max tan(a) with every push inside the stones; its dual gives the same angle",
             f"limit analysis, Heyman 1966: falls at {lim:.2f} degrees", "below" if stand else "above")
    return Scene(name, bodies, [], [e], (9.81 * math.sin(t), -9.81 * math.cos(t), 0), MU, step, seconds, ((0, 1.6, 7), (0, 1.1, 0)), f"A dry arch of {N} stones on ground that leans {lean:.2f} degrees.")


def tilt_test(rate=.5, stop=16.0, after=2.5, step=.001, thick=THICK, keep=8):
    """Lean the ground slowly, `rate` degrees a second, until the arch gives way. Returns times, poses, leans and the lean at which a stone
    first left its place by a centimetre."""
    from exam import engines
    sc = scene(0.0, step=step, seconds=stop / rate)

    def gravity(m, t, d):
        a = math.radians(rate * t)
        m.opt.gravity[:] = 9.81 * math.sin(a), -9.81 * math.cos(a), 0
    t, P = engines.mujoco(sc, h=step, every=keep, each=gravity)
    d = np.linalg.norm(P[:, 1:, :3] - P[0, 1:, :3], axis=2).max(1)
    k = int(np.argmax(d > .01)) if (d > .01).any() else len(t) - 1
    end = min(len(t), k + int(after / (step * keep)))
    return t[:end], P[:end], rate * t[:end], float(rate * t[k])
