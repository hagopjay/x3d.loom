#!/usr/bin/env python3
"""python study.py fe|cut|jump|all: the engineering half. Writes results/structure.json (each part replaces only its own entry).

fe    finite elements and buckling against three textbook answers, then the tower's most loaded joint: CAD, mesh, stress
cut   cut every cable of the pinned tower in turn, in two engines that share no code, with and without spare cables
jump  a 75 kg jumper on the crown: what each engine says the ropes, struts and that joint carry at the worst moment"""
import json, math, sys, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402
from forge import cases as C, engines as E, fea, scene as S  # noqa: E402

OUT = Path(__file__).resolve().parent / "results"; ALU = {"E": 70e9, "yield": 240e6, "tube": (.030, .003)}                 # 6061-T6


def ends(sc, pose, frame=-1):
    at = {b["id"]: i for i, b in enumerate(sc["bodies"])}; o = []
    for b in sc["bodies"]:
        if b["shape"] == "capsule": P = pose[frame, at[b["id"]]]; o += [P[:3] + S.rot(P[3:], [0, s * b["size"][1] / 2, 0]) for s in (1, -1)]
    return np.array(o)


def crown(sc, pose, frame=-1): return float(np.sort(ends(sc, pose, frame)[:, 1])[-3:].mean())


def strut_push(sc, pose, T):
    """[frames, struts]: how hard the cables squeeze each strut, along its own length, and the names."""
    at = {b["id"]: i for i, b in enumerate(sc["bodies"])}; names = [b["id"] for b in sc["bodies"] if b["shape"] == "capsule"]; out = np.zeros((len(pose), len(names)))
    X = lambda c, s: pose[:, at[c[s]], :3] + S.rot(pose[:, at[c[s]], 3:], c["p" + s])
    for k, c in enumerate(sc["cables"]):
        d = X(c, "b") - X(c, "a"); d /= np.linalg.norm(d, axis=1, keepdims=True)
        for s, g in (("a", 1), ("b", -1)):
            if c[s] in names: y = S.rot(pose[:, at[c[s]], 3:], np.array([0, 1.0, 0])); out[:, names.index(c[s])] -= g * T[:, k] * (d * y).sum(1) * np.sign(c["p" + s][1]) / 2
    return out, names


def cut_one(a):
    eng, cid, spare = a; sc = C.tower("soft", seconds=5, substeps=16, cut=[(1.0, cid)] if cid else None, spare=spare, feet="pinned"); r = E.run(eng, sc); return eng, spare, cid, crown(sc, r.pose) if r.ok else None


def cut(ex):
    jobs = [(e, i, sp) for sp in (0, 1) for e in ("box3d", "mujoco") for i in [None] + [c["id"] for c in C.tower("soft", spare=sp)["cables"]]]; R = list(ex.map(cut_one, jobs, chunksize=4)); out = {}
    for sp in (0, 1):
        H = {e: {i: h for q, s, i, h in R if q == e and s == sp} for e in ("box3d", "mujoco")}; T = C.tower("soft", spare=sp)["statics"]["tension"]; ids = [i for i in H["box3d"] if i]
        fall = {e: [i for i in ids if H[e][i] is None or H[e][None] - H[e][i] > .3] for e in H}; both = [i for i in ids if i not in fall["box3d"] and i not in fall["mujoco"]]
        out["spare" if sp else "classic"] = {"cables": len(ids), "stands_at_m": {e: H[e][None] for e in H}, "falls_when_cut": fall, "agree_mm": 1000 * max(abs(H["box3d"][i] - H["mujoco"][i]) for i in both), "crown_after_cut_m": H, "tension_N": [min(T[i] for i in ids), max(T[i] for i in ids)]}
    return out


def jump_one(e): sc = C.tower("soft", seconds=6, substeps=16, spare=1, feet="pinned", jumper=75.0); return e, E.run(e, sc)


def jump(ex):
    sc = C.tower("soft", seconds=6, substeps=16, spare=1, feet="pinned", jumper=75.0); out = {"jumper_kg": 75.0, "engines": {}}; names = [c["id"] for c in sc["cables"]]
    for e, r in ex.map(jump_one, ("mujoco-rk4", "mujoco", "box3d", "bullet", "rapier")):
        if not r.ok: out["engines"][e] = {"ok": False}; continue
        T = r.tension(); P, st = strut_push(sc, r.pose, T); f, k = np.unravel_index(P.argmax(), P.shape); fj = int(T[:, -3:].sum(1).argmax()); y = r.pose[:, -1, 1]
        out["engines"][e] = {"ok": True, "peak_strut_N": float(P.max()), "strut": st[k], "at_s": float(f * sc["h"]), "peak_cable_N": float(T[:, :-3].max()), "cable": names[int(T[:, :-3].max(0).argmax())], "peak_bungee_N": float(T[:, -3:].max()), "lowest_m": float(y.min()), "bounce_back_m": float(y[int(y.argmin()):].max()), "slack_cables": int((T[:, :-3].min(0) <= 0).sum()), "row": {c: float(x) for c, x in zip(names, T[f])}}
    top = out["engines"]["mujoco-rk4"]["peak_strut_N"]; b = fea.buckling(ALU["E"], *ALU["tube"], L=max(x["size"][1] for x in sc["bodies"] if x["shape"] == "capsule")); out["strut_limit_N"] = 1000 * b["got_kN"]; out["times_below_buckling"] = out["strut_limit_N"] / top
    return out


def worst_joint():
    """The end of the hardest-pressed strut, at the hardest moment of the jump, in the authority engine."""
    sc = C.tower("soft", seconds=6, substeps=16, spare=1, feet="pinned", jumper=75.0); r = E.run("mujoco-rk4", sc); T = r.tension(); P, st = strut_push(sc, r.pose, T); f, k = np.unravel_index(P.argmax(), P.shape)
    now = json.loads(json.dumps(sc)); at = {b["id"]: i for i, b in enumerate(sc["bodies"])}
    for b in now["bodies"]: b["p"], b["q"] = r.pose[f, at[b["id"]], :3].tolist(), r.pose[f, at[b["id"]], 3:].tolist()
    L = {e: fea.joint_loads(now, T[f], st[k], e) for e in (1, -1)}; end = max(L, key=lambda e: sum(x[1] for x in L[e])); return st[k], end, float(f * sc["h"]), L[end]


def fe_job(a):
    kind, x = a
    if kind != "joint": return kind, getattr(fea, kind)()
    loads, size, step = x; r = fea.joint_stress(loads, size=size, step=step); m = r["mesh"]
    if step: np.savez_compressed(OUT / "joint.npz", p=m.p.astype("f4"), faces=m.facets[:, m.boundary_facets()].astype("i4"), vm=r["vm"].astype("f4"), move=r["move"].astype("f4"))
    return kind, {"mesh_mm": 1000 * size, "unknowns": r["unknowns"], "peak_MPa": r["peak"] / 1e6, "force_balance": r["balance"], "mass_kg": 2700 * r["volume"]}


def fe(ex):
    strut, end, t, loads = worst_joint(); R = list(ex.map(fe_job, [("joint", (loads, .007, str(OUT / "joint.step"))), ("joint", (loads, .010, None)), ("joint", (loads, .014, None)), ("cantilever", 0), ("hole", 0), ("buckling", 0)])); J = [r for k, r in R if k == "joint"]
    return {"benchmarks": {k: r for k, r in R if k != "joint"}, "joint": {"strut": strut, "end": "top" if end > 0 else "bottom", "at_s": t, "ropes": [{"cable": i, "N": f, "direction": d.tolist()} for d, f, i in loads], "meshes": J, "peak_MPa": J[0]["peak_MPa"], "mesh_change_pct": 100 * abs(J[1]["peak_MPa"] / J[0]["peak_MPa"] - 1), "yield_MPa": ALU["yield"] / 1e6, "times_below_yield": ALU["yield"] / 1e6 / J[0]["peak_MPa"]}}


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"; OUT.mkdir(exist_ok=True); p = OUT / "structure.json"; D = json.load(open(p)) if p.exists() else {}
    with ProcessPoolExecutor(4) as ex:
        for name, go in (("fe", fe), ("cut", cut), ("jump", jump)):
            if what in (name, "all"): t = time.time(); D[name] = go(ex); print(name, round(time.time() - t, 1), "s", flush=True)
    json.dump(D, open(p, "w"), indent=1, default=float)
