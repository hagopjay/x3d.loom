"""Tensegrity towers: struts that never touch, held by cables, found by letting the cables pull until everything balances.

`mast(stages)` returns joints (Y up, metres) and members; `settle` finds the balanced shape for given cable cuts."""
from __future__ import annotations
import math, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "x3d.engineering" / "tensegrity"))
import tensegrity as T  # noqa: E402  (the loom's own statics: equilibrium matrix, census, Newton)


def mast(stages=3, R=0.75, H=1.55, overlap=0.32, turn=math.radians(-150), n=3, taper=0.0):
    """A Snelson mast: stage k has n struts; stage k+1 hangs inside the top of stage k by `overlap` of its height."""
    X, M = [], []
    y0, face = 0.0, 0.0
    ids = []
    for s in range(stages):
        r = R * (1 - taper * s); hand = -1 if s % 2 else 1; low, top = [], []
        for i in range(n):
            a = face + 2 * math.pi * i / n; low.append(len(X)); X.append((r * math.cos(a), y0, -r * math.sin(a)))
        for i in range(n):
            a = face + 2 * math.pi * i / n + hand * turn; top.append(len(X)); X.append((r * math.cos(a), y0 + H, -r * math.sin(a)))
        ids.append((low, top, hand))
        y0 += H * (1 - overlap); face = face + hand * turn + math.pi / n
    add = lambda k, g, i, j: M.append({"id": f"{g}{len([m for m in M if m['id'].startswith(g)])}", "kind": k, "group": g, "i": i, "j": j})
    P = np.array(X); near = lambda i, pool, k: sorted(pool, key=lambda j: (round(float(np.linalg.norm(P[i] - P[j])), 9), j))[:k]
    for low, top, h in ids:
        for i in range(n): add("strut", "S", low[i], top[i])
    for i in range(n): add("cable", "B", ids[0][0][i], ids[0][0][(i + 1) % n])                    # feet
    for i in range(n): add("cable", "T", ids[-1][1][i], ids[-1][1][(i + 1) % n])                  # crown
    for low, top, h in ids:
        for i in range(n): add("cable", "V", low[i], near(low[i], [t for q, t in enumerate(top) if q != i], 1)[0])  # sides
    for (l1, t1, _), (l2, t2, _) in zip(ids, ids[1:]):
        for i in range(n):
            for j in near(l2[i], t1, 2): add("cable", "D", l2[i], j)                              # saddle
        for i in range(n): add("cable", "L", l1[i], near(l1[i], l2, 1)[0])                         # lower foot to upper foot
        for i in range(n): add("cable", "U", t1[i], near(t1[i], t2, 1)[0])                         # lower top to upper top
    return P, M, ids


def spares(X, M, ids, rings=1):
    """Cables the mast does not need. A classic mast has one way to be tight, so one cut lets all of it go; these let it lose some.
    1: a triangle round every waist, on both layers. 2: also a second pair of guys from each foot to the stage above."""
    have = {tuple(sorted((m["i"], m["j"]))) for m in M}; new = []; P = np.asarray(X)
    def add(i, j):
        k = tuple(sorted((i, j)))
        if k not in have: have.add(k); new.append({"id": f"X{len(new)}", "kind": "cable", "group": "X", "i": i, "j": j})
    for (l1, t1, _), (l2, t2, _) in zip(ids, ids[1:]):
        for ring in (t1, l2):
            for a in range(len(ring)): add(ring[a], ring[(a + 1) % len(ring)])
        if rings > 1:
            for i in l1: [add(i, j) for j in sorted(l2, key=lambda j: np.linalg.norm(P[i] - P[j]))[:2]]
            for i in t1: [add(i, j) for j in sorted(t2, key=lambda j: np.linalg.norm(P[i] - P[j]))[:2]]
    return new


def settle(X, M, EA_strut=5e8, EA=6e4, cut=0.03, load=None, support=None, groups=None, tol=1e-4):
    """Cut each cable `cut` short of its drawn length and let the frame balance. Returns the shape and every member's tension.

    Newton with a trust region on the potential energy: the struts start soft and are stiffened tenfold at a time, so a very
    stiff strut beside a stretchy cable still converges. `tol` is the largest force left on any joint, in newtons."""
    from scipy.optimize import minimize
    cable = np.array([m["kind"] == "cable" for m in M]); L = T.lengths(X, M); i, j = np.array([m["i"] for m in M]), np.array([m["j"] for m in M])
    L0 = np.where(cable, L * (1 - np.array([(groups or {}).get(m["group"], cut) for m in M])), L)
    F = np.zeros(3 * len(X)) if load is None else load; Z = T.support_basis(X, support or (0, 1, 2)); Y = X.copy()
    for soft in (1e-3, 1e-2, 1e-1, 1.0):
        ea = np.where(cable, EA, max(EA_strut * soft, 10 * EA)); B = Y.copy()
        def energy(q):
            P = B + (Z @ q).reshape(-1, 3); l = np.linalg.norm(P[j] - P[i], axis=1); s = l - L0; s = np.where(cable & (s < 0), 0, s); return float((ea / L0 * s * s / 2).sum() - F @ (P - X).ravel())
        def down(q): return -Z.T @ (T.internal(B + (Z @ q).reshape(-1, 3), M, ea, L0)[0] + F)
        def bend(q): return Z.T @ T.internal(B + (Z @ q).reshape(-1, 3), M, ea, L0)[1] @ Z
        r = minimize(energy, np.zeros(Z.shape[1]), jac=down, hess=bend, method="trust-exact", options={"gtol": tol / 10, "maxiter": 400, "initial_trust_radius": .1, "max_trust_radius": 1.0}); q = r.x
        for _ in range(8):                                                             # the energy runs out of digits first; finish on the forces
            g = down(q)
            if np.abs(g).max() < tol / 10: break
            q = q - np.linalg.solve(bend(q), g)
        Y = B + (Z @ q).reshape(-1, 3)
    left = float(np.abs(Z.T @ (T.internal(Y, M, ea, L0)[0] + F)).max())
    if left > tol: raise RuntimeError(f"no balance found: {left:.3g} N left on a joint")
    return Y, T.state(Y, M, ea, L0)[1], ea, L0
