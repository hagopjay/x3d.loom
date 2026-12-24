"""Scenes with answers. Each case gives a neutral scene and a judge that compares an engine's poses with the exact answer.

The answers come from separate mathematics, never from an engine: a 5-link pendulum integrated to 1e-11, a bungee solved in
pieces, and the tower balanced by the loom's Newton statics with gravity on every strut."""
from __future__ import annotations
import math
import numpy as np
from . import scene as S, tower as W

G = 9.81


# ------------------------------------------------------------------------------- four people and a hook in one chain
def chain(people=4, hook=200.0, angle=35.0, seconds=4.0, **kw):
    sc = S.new("human-chain", seconds, **kw); a = math.radians(angle); d = np.array([math.sin(a), -math.cos(a), 0]); q = (0, 0, math.sin(a / 2), math.cos(a / 2)); top = np.array([0, 9.5, 0.]); prev, pa = None, list(top)
    for i in range(people):
        S.body(sc, f"p{i}", "capsule", (.15, 1.45), 75, top + d * (1.9 * i + .95), q, ghost=True)
        sc["joints"].append({"id": f"grip{i}", "type": "ball", "a": prev, "b": f"p{i}", "pa": pa, "pb": [0, .95, 0]}); prev, pa = f"p{i}", [0, -.95, 0]
    S.body(sc, "hook", "sphere", (.2,), hook, top + d * (1.9 * people + .3), q, ghost=True)
    sc["joints"].append({"id": "hook", "type": "ball", "a": prev, "b": "hook", "pa": pa, "pb": [0, .3, 0]}); return sc


def chain_exact(sc):
    """Angles of an n-link planar pendulum with real moments of inertia: M(th) th'' = -C - gravity."""
    from scipy.integrate import solve_ivp
    n = len(sc["bodies"]); m = np.array([b["mass"] for b in sc["bodies"]]); I = np.array([S.inertia(b)[2] for b in sc["bodies"]])
    L = np.array([1.9] * (n - 1) + [0.0]); c = np.array([.95] * (n - 1) + [.3]); A = np.zeros((n, n))            # A[i, j]: how much of link j lies above the centre of body i
    for i in range(n):
        for j in range(i): A[i, j] = L[j]
        A[i, i] = c[i]
    B = np.einsum("i,ij,ik->jk", m, A, A); gr = -sc["gravity"] * (m @ A); th0 = 2 * math.atan2(sc["bodies"][0]["q"][2], sc["bodies"][0]["q"][3])
    def f(t, s):
        th, w = s[:n], s[n:]; D = th[:, None] - th[None]; M = B * np.cos(D) + np.diag(I); return np.r_[w, np.linalg.solve(M, -(B * np.sin(D)) @ (w * w) - gr * np.sin(th))]
    t = np.arange(sc["steps"] + 1) * sc["h"]; s = solve_ivp(f, (0, t[-1]), np.r_[np.full(n, th0), np.zeros(n)], t_eval=t, method="DOP853", rtol=1e-11, atol=1e-12).y
    P = np.stack([np.sin(s[:n]).T @ A.T, 9.5 - np.cos(s[:n]).T @ A.T], -1); acc = np.array([f(0, x)[n:] for x in s.T]); th, w = s[:n].T, s[n:].T
    ax = (np.cos(th) * acc - np.sin(th) * w * w) @ A.T; ay = (np.sin(th) * acc + np.cos(th) * w * w) @ A.T
    top = np.hypot((m * ax).sum(1), (m * (ay - sc["gravity"])).sum(1)); return {"t": t, "p": P, "top_load": top}


def loads_above(sc, pose):
    """What a hanging chain's top grip carries, from the motion alone: everything below it needs this force. Any engine, no plug-in."""
    m = np.array([b["mass"] for b in sc["bodies"]]); p = np.einsum("b,tbx->tx", m, pose[:, :, :3]); a = np.gradient(np.gradient(p, sc["h"], axis=0), sc["h"], axis=0); a[:, 1] -= sc["gravity"] * m.sum(); return np.linalg.norm(a, axis=1)


def judge_chain(r):
    X = chain_exact(r.scene); e = 1000 * np.linalg.norm(r.pose[:, :, :2] - X["p"], axis=-1); s = slice(6, -6); return {"gap_mm": 1000 * r.gaps().max(), "path_mm": e.max(), "load_pct": 100 * abs(loads_above(r.scene, r.pose)[s].max() / X["top_load"][s].max() - 1)}


# ------------------------------------------------------------------------------- six crates, nothing asleep
def crates(n=6, size=.6, seconds=30.0, **kw):
    sc = S.new("six-crates", seconds, **kw); S.floor(sc)
    for i in range(n): S.body(sc, f"c{i}", "box", (size,) * 3, 30, (0, size * (i + .5), 0))
    return sc


def judge_crates(r):
    p = r.pose[:, 1:, :3]; d = p - np.array([b["p"] for b in r.scene["bodies"][1:]]); return {"slide_mm": 1000 * np.linalg.norm(d[..., [0, 2]], axis=-1).max(), "sink_mm": 1000 * abs(d[..., 1]).max()}


# ------------------------------------------------------------------------------- a bungee: free fall, catch, fly back up
def bungee(mass=70.0, rest=3.0, k=2500.0, seconds=8.0, **kw):
    sc = S.new("bungee", seconds, **kw); S.body(sc, "jumper", "sphere", (.2,), mass, (0, 20, 0)); sc["cables"].append({"id": "cord", "a": None, "b": "jumper", "pa": [0, 20, 0], "pb": [0, 0, 0], "rest": rest, "k": k, "c": 0.0, "group": "cord"}); return sc


def bungee_exact(sc):
    m, c = sc["bodies"][0]["mass"], sc["cables"][0]; w = math.sqrt(c["k"] / m); g = -sc["gravity"]; tf = math.sqrt(2 * c["rest"] / g); v = g * tf; s = g / w ** 2; R = math.hypot(s, v / w); half = 2 * (math.pi - math.atan2(v / w, s)); ts = half / w; T = 2 * tf + ts
    t = (np.arange(sc["steps"] + 1) * sc["h"]) % T; fall = lambda u: g * u * u / 2; ph = math.atan2(v / w, -s); u = t - tf
    d = np.where(t < tf, fall(t), np.where(t < tf + ts, c["rest"] + s + R * np.cos(w * u - ph), fall(T - t))); return 20 - d


def judge_bungee(r):
    y, x = r.pose[:, 0, 1], bungee_exact(r.scene); return {"height_mm": 1000 * abs(y - x).max(), "last_top_pct": 100 * (y[len(y) * 2 // 3:].max() - x.min()) / (20 - x.min())}


# ------------------------------------------------------------------------------- the tower standing still
ROPES = {"soft": 6e4, "steel": 6e5}            # EA in newtons: a stretchy climbing rope; a 4 to 5 mm steel wire


def tower(rope="soft", stages=3, seconds=6.0, tube=(.03, 1.45), damping=.02, cut=None, spare=0, feet="slide", jumper=0.0, **kw):
    """Balanced shape with gravity, then handed to the engine. Struts are aluminium tube: radius m, kg per metre.

    jumper: a ball of so many kg on three bungees inside the crown, let go above it. The tower becomes a trampoline."""
    EA = ROPES[rope]; X, M, ids = W.mast(stages, overlap=.3); r, rho = tube; strut = [m for m in M if m["kind"] == "strut"]
    F = np.zeros(3 * len(X))
    for m in strut:
        w = rho * np.linalg.norm(X[m["i"]] - X[m["j"]]) * G / 2; F[3 * m["i"] + 1] -= w; F[3 * m["j"] + 1] -= w
    if spare: M = M + W.spares(X, M, ids, spare)
    # one balanced shape for every rope
    Y, t, _, _ = W.settle(X, M, load=F, groups={"X": .012}); Y = Y - [Y[:3, 0].mean(), 0, Y[:3, 2].mean()]
    L0 = W.T.lengths(Y, M) / (1 + t / EA)                          # cut every rope so that it pulls exactly as hard, whatever it is made of
    sc = S.new(f"tower-{rope}", seconds, **kw); S.floor(sc, friction=0.0); own = {}
    for m in strut:
        a, b = Y[m["i"]], Y[m["j"]]; L = float(np.linalg.norm(b - a)); S.body(sc, m["id"], "capsule", (r, L), rho * L, (a + b) / 2 + [0, r, 0], S.quat_y_to(b - a), friction=0.0); own[m["i"]] = (m["id"], [0, -L / 2, 0]); own[m["j"]] = (m["id"], [0, L / 2, 0])
    for k, m in enumerate(M):
        if m["kind"] == "strut": continue
        K = EA / L0[k]; mu = rho * 1.65 / 4; sc["cables"].append({"id": m["id"], "a": own[m["i"]][0], "b": own[m["j"]][0], "pa": own[m["i"]][1], "pb": own[m["j"]][1], "rest": float(L0[k]), "k": float(K), "c": float(2 * damping * math.sqrt(K * mu)), "group": m["group"]})
    sc["statics"] = {"tension": {m["id"]: float(t[k]) for k, m in enumerate(M)}, "height": float(Y[:, 1].max()), "joints": Y.tolist(), "members": M}
    if feet == "pinned":                                                       # three ball joints in the ground; the floor stays for whatever falls
        for i in range(3): b, p = own[i]; sc["joints"].append({"id": f"foot{i}", "type": "ball", "a": None, "b": b, "pa": [float(x) for x in Y[i] + [0, r, 0]], "pb": p})
        for b in sc["bodies"]: b["friction"] = .6
    if jumper:
        top = np.argsort(Y[:, 1])[-3:]; mid = Y[top].mean(0) + [0, r, 0]; S.body(sc, "jumper", "sphere", (.14,), jumper, mid + [0, .45, 0], ghost=True)
        for i, k in enumerate(top): b, p = own[int(k)]; sc["cables"].append({"id": f"J{i}", "a": "jumper", "b": b, "pa": [0, 0, 0], "pb": p, "rest": .70, "k": 4000.0, "c": 40.0, "group": "J"})
    if cut: sc["events"] = [{"t": T, "cut": c} for T, c in cut]
    return sc


def judge_tower(r):
    x = np.array([r.scene["statics"]["tension"][c["id"]] for c in r.scene["cables"]]); T = r.tension(); n = len(T) // 4; m = T[-n:].mean(0); p = r.pose[-n:, 1:, :3]
    return {"tension_pct": 100 * abs(m - x).max() / x.max(), "slack": int((T[-n:].min(0) <= 0).sum()), "moved_mm": 1000 * float(np.linalg.norm(p - r.pose[0, 1:, :3], axis=-1).max()), "shiver_mm": 1000 * float(np.linalg.norm(p.max(0) - p.min(0), axis=-1).max())}


CASES = {"chain": (chain, judge_chain), "crates": (crates, judge_crates), "bungee": (bungee, judge_bungee),
         "tower-soft": (lambda **k: tower("soft", **k), judge_tower), "tower-steel": (lambda **k: tower("steel", **k), judge_tower)}
