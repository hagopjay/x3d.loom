"""Every engine sits every exam, every planted fault must be caught, and the longer sums are checked. Writes results/.

    python prove.py exams [--blender PYTHON_WITH_BPY]      engines against files, results/exams.json (a few minutes)
    python prove.py maths                                  bounds, order of convergence, chances, results/maths.json
    python prove.py faults                                 nine planted faults, results/faults.json
    python prove.py table                                  the three as Markdown"""
import argparse
import json
import math
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import replace
from pathlib import Path

import numpy as np

from exam import engines
from exam.judge import ask, look, sit
from exam.scene import read
from stations import arch, arm, bridge, flood, throw, tower, wrench

HERE = Path(__file__).resolve().parent
SCENES, RESULTS = HERE / "scenes", HERE / "results"
RIGID = ("tautochrone", "wrench", "dominoes", "arch-stands", "arch-falls", "crane", "throw")
RECORDED = ("tower", "bridge", "flood", "throw-arm")
ENGINES = ("mujoco", "kamino", "rapier", "bullet", "blender")
COARSE = {("kamino", "dominoes"): .004, ("kamino", "arch-stands"): .002, ("kamino", "arch-falls"): .002}          # Kamino takes about 10 ms a step on a processor


def one(job):
    engine, name, blender = job
    f, h, t = SCENES / f"{name}.x3d", COARSE.get((engine, name)), time.time()
    try:
        if engine == "blender":
            if not blender:
                return []
            r = subprocess.run([blender, str(HERE / "blender_sit.py"), str(f)], capture_output=True, text=True, timeout=900)
            rows = json.loads(next(x for x in r.stdout.splitlines() if x.startswith("[{")))
        else:
            rows = sit(f, engine, h)
    except NotImplementedError as e:
        rows = [{"file": f.name, "engine": engine, "step": None, "question": q.name, "measured": None, "expected": q.expected, "pass": None, "why": f"not tried: {e}"} for q in read(f).exams]
    for x in rows:
        x["seconds"] = round(time.time() - t, 1)
        if x["measured"] is not None and not math.isfinite(x["measured"]):
            x["measured"] = None                 # it never happened; the mark stays a fail
    return rows


def exams(blender, only=None):
    old = json.loads((RESULTS / "exams.json").read_text()) if only and (RESULTS / "exams.json").exists() else []
    jobs = [(e, n, blender) for e in ENGINES if not only or e in only for n in RIGID]
    rows = [r for r in old if r["engine"] not in {j[0] for j in jobs} | {"replay"}]
    with ProcessPoolExecutor(3) as p:
        for f in as_completed([p.submit(one, j) for j in jobs]):
            rows += f.result()
            for r in f.result():
                print(r["engine"], r["file"], r["question"], r["measured"], r["expected"], r["pass"], r["seconds"], flush=True)
    for n in RIGID + RECORDED:
        rows += look(SCENES / f"{n}.x3d")
    rows.sort(key=lambda r: (r["file"], r["question"], r["engine"]))
    save("exams", rows)


def save(name, x):
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"{name}.json").write_text(json.dumps(x, indent=1, default=lambda v: v.tolist() if hasattr(v, "tolist") else str(v)) + "\n")


def drift():
    """Energy and momentum of the wrench after 12 seconds, which nothing should change, by integrator."""
    sc = read(SCENES / "wrench.x3d")
    I = np.array(sc.bodies[0].inertia)
    from exam.scene import qmul, rot
    out = {}
    for name in ("mujoco-euler", "mujoco", "mujoco-rk4", "bullet", "rapier"):
        t, P = engines.run(name, sc, h=.001)
        q = P[:, 0, 3:]
        d = qmul(q[1:], q[:-1] * [-1, -1, -1, 1])
        d *= np.sign(d[:, 3:])
        w = rot(q[:-1] * [-1, -1, -1, 1], 2 * d[:, :3] / .001)
        E, L = wrench.conserved(I, w)
        k = slice(0, 200), slice(-200, None)
        out[name] = {"energy": float(E[k[1]].mean() / E[k[0]].mean() - 1), "momentum": float(L[k[1]].mean() / L[k[0]].mean() - 1)}
    return out


def maths():
    lim = arch.limit()
    t, P, lean, fell = arch.tilt_test()
    r = {"arch": {"lower_bound_degrees": lim["degrees"], "upper_bound_degrees": math.degrees(math.atan(lim["upper"])), "fell_at_degrees_on_a_table_tilting_half_a_degree_a_second": fell,
                  "thinnest_half_circle": {str(n): arch.thinnest(n) for n in (13, 51, 201)}, "milankovitch_1907": .1075}}
    pr = throw.predict()
    _, o = throw.simulate()
    k = int((np.hypot(*o.T) < throw.HOOP - throw.BALL).sum())
    r["throw"] = {"chance_predicted": pr["chance"], "hits": k, "throws": len(o), "share": k / len(o), "interval_95": throw.wilson(k, len(o)), "arm_peak_torque_Nm": arm.throw()[4]}
    dt = .005
    tt, acc = tower.quake(28, dt)
    acc, _ = tower.ground_motion(acc, dt)
    a, b, m = tower.shake(acc, dt, False), tower.shake(acc, dt), tower.shake_mujoco(acc, dt)
    fp, exact = tower.fixed_points()
    w = np.sqrt(np.linalg.eigvalsh(tower.system(False)[2] / tower.M))
    f = 2 * math.pi * np.linspace(.35, .8, 1801)
    r["tower"] = {"worst_frequency_error": max(abs(w[k - 1] / tower.frequency(k) - 1) for k in range(1, 11)), "fixed_points": [{"speed": g, "sway_for_four_dampers": h} for g, h in fp], "den_hartog": exact,
                  "peak_sway_m": {"bare": abs(a[:, 9]).max(), "with_mass": abs(b[:, 9]).max()}, "still_swaying_after_shaking_stops_m": {"bare": abs(a[tt > 20, 9]).max(), "with_mass": abs(b[tt > 20, 9]).max()},
                  "largest_gap_newmark_to_mujoco_m": abs(b - m).max(), "resonance": {"bare": tower.sway(f, False).max(), "with_mass": tower.sway(f).max()}}
    rows = []
    for n in (200, 400, 800, 1600):
        x, h, _ = flood.run1(3, .25, n)
        he, _, (hm, _, s) = flood.stoker(3, .25, x, 4.0)
        _, bad, _ = flood.run1(3, .25, n, form="wrong")
        rows.append({"cells": n, "mean_depth_error_m": abs(h - he).mean(), "jump_speed": flood.front(x, h, hm, .25) / 4, "jump_speed_wrong_form": flood.front(x, bad, hm, .25) / 4})
    v = [(h[~s_].sum(), h) for _, h, s_, _ in flood.valley(180, 72, seconds=2.0, fps=2)]
    line = flood.run1(3, .25, 720, 100.0, 2.0)
    mid = v[-1][1][36]
    x2 = (np.arange(180) + .5) * 50 / 180 - 15
    r["flood"] = {"exact_jump_speed": s, "grids": rows, "order": math.log2(rows[0]["mean_depth_error_m"] / rows[-1]["mean_depth_error_m"]) / 3, "water_lost_in_the_valley_2s": v[-1][0] / v[0][0] - 1,
                  "valley_without_houses_against_channel_mean_gap_m": abs(np.interp(x2, line[0], line[1]) - mid)[10:-10].mean()}
    z = np.load(RESULTS / "bridge-design.npz")
    n = z["frames"].shape[1:]
    block, sh = bridge.Block(*n), float(z["share"])
    own = block.compliance(bridge.solid(z["frames"][-1].astype(float), sh))[0]
    walls = []
    for w_ in range(n[2]):
        x = np.zeros(n)
        x[:, -1] = 1
        x[:, :, w_] = 1
        walls.append(block.compliance(x)[0])
    r["bridge"] = {"derivative_against_differences": bridge.check_derivative(), "brick_against_scikit_fem": bridge.check_brick(), "bricks_in_a_quarter": int(np.prod(n)), "share_of_block": sh,
                   "sag_work_grown": own, "sag_work_best_plain_girder": min(walls), "stiffer_by": min(walls) / own - 1}
    r["wrench"] = {"change_after_12_s_at_1_ms": drift()}
    for g in ("arch", "throw", "tower", "flood", "bridge", "wrench"):
        print(g, json.dumps(r[g], default=float)[:900], flush=True)
    save("maths", r)


def faults():
    """Each fault is one an engineer could make. The exam that belongs to it must turn red, and must be green without it."""
    out = []

    def put(station, what, clean, spoiled, limit):
        out.append({"station": station, "fault": what, "clean": clean, "with_fault": spoiled, "limit": limit, "caught": bool(abs(clean) <= limit < abs(spoiled))})
        print(out[-1], flush=True)
    t_err = lambda sc, k=0: (lambda e, g: g / e.expected - 1)(*ask(sc, *engines.mujoco(sc))[k])
    sc = read(SCENES / "tautochrone.x3d")
    wrong = replace(sc, exams=[replace(sc.exams[3], args=["circle-ball3", "x", "0"])])
    put("rolling balls", "a circle built where the drawing says cycloid", t_err(sc, 3), t_err(wrong), .01)
    sc = read(SCENES / "wrench.x3d")
    b = sc.bodies[0]
    I = np.array(b.inertia)
    fat = replace(sc, bodies=[replace(b, inertia=(I[0] * 1.1, I[1], I[2]))])
    put("spinning wrench", "the smallest moment of inertia typed 10 % high", t_err(sc), t_err(fat), .01)
    sc = read(SCENES / "dominoes.x3d")
    thick = replace(sc, bodies=[replace(q, shapes=[replace(q.shapes[0], size=[q.shapes[0].size[0] * 1.25, *q.shapes[0].size[1:]])]) if q.name.startswith("big") else q for q in sc.bodies])
    put("dominoes", "the big row scaled in height and gap, its thickness a quarter too much", t_err(sc), t_err(thick), .02)
    lim = arch.limit()["degrees"] - .5
    gone = lambda k: engines.mujoco(k)[1]
    far = lambda k: float(np.linalg.norm((lambda P: P[-1, 1:, :3] - P[0, 1:, :3])(gone(k)), axis=1).max())
    keep = arch.THICK
    stand = far(arch.scene(lim))
    arch.stones.__defaults__ = (arch.N, keep * .9)
    thin = far(arch.scene(lim))
    arch.stones.__defaults__ = (arch.N, keep)
    put("stone arch", "stones cut 10 % thinner than drawn, metres moved", stand, thin, .05)
    sc = read(SCENES / "crane.x3d")
    g = [x for _, x in ask(sc, *engines.mujoco(sc))]
    put("tower crane", "timed for a rope 44 % longer than the real one, metres of sway", g[1], g[2], .02)
    K = tower.system(False)[2]
    soft = K.copy()
    soft[0, 0] -= tower.KS * .5
    f = lambda k: math.sqrt(np.linalg.eigvalsh(k / tower.M)[0]) / tower.frequency(1) - 1
    put("tower", "ground storey half as stiff as drawn", f(K), f(soft), .005)
    P0 = bridge.P
    good = bridge.check_derivative()
    real = bridge.Block.compliance
    bridge.Block.compliance = lambda s, x: (lambda c, d, ce: (c, d * x, ce))(*real(s, x))                # x^P where x^(P-1) belongs
    bad = bridge.check_derivative()
    bridge.Block.compliance = real
    assert bridge.P == P0
    put("bridge", "a wrong power in the derivative", good, bad, 1e-5)
    x, h, _ = flood.run1(3, .25, 800)
    _, _, (hm, _, s) = flood.stoker(3, .25, x, 4.0)
    _, w, _ = flood.run1(3, .25, 800, form="wrong")
    put("dam break", "speed balanced from cell to cell where momentum belongs", flood.front(x, h, hm, .25) / 4 / s - 1, flood.front(x, w, hm, .25) / 4 / s - 1, .01)
    p = throw.predict()["chance"]
    n = 8000
    share = lambda o: (np.hypot(*o.T) < throw.HOOP - throw.BALL).mean()
    a = share(throw.simulate(n)[1])
    real_noise = throw.NOISE.copy()
    throw.NOISE[:] = real_noise * [1.25, 1, 1]
    b_ = share(throw.simulate(n)[1])
    throw.NOISE[:] = real_noise
    put("robot throw", "speed 25 % less steady than the plan assumed, change in hit rate", a - p, b_ - p, 1.96 * math.sqrt(p * (1 - p) / n))
    save("faults", out)
    return all(o["caught"] for o in out)


def table():
    rows = json.loads((RESULTS / "exams.json").read_text())
    names = [e for e in ENGINES if any(r["engine"] == e for r in rows)]
    print("| Question | Expected | " + " | ".join(names) + " |\n|---|---|" + "---|" * len(names))
    for n in RIGID:
        for q in dict.fromkeys(r["question"] for r in rows if r["file"] == f"{n}.x3d"):
            at = {r["engine"]: r for r in rows if r["file"] == f"{n}.x3d" and r["question"] == q}
            e = at["replay"]
            cell = lambda r: "not tried" if r is None or r["pass"] is None else ("✓ " if r["pass"] else "✗ ") + ("never" if r["measured"] is None else f"{r['measured']:.4g}")
            print(f"| {n}: {q} | {e['rule'] if e['rule'] != 'within' else ''} {e['expected']:.4g} {e['unit']} | " + " | ".join(cell(at.get(k)) for k in names) + " |")


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("what", choices=["exams", "maths", "faults", "table"])
    a.add_argument("--blender")
    a.add_argument("--only", nargs="*")
    a = a.parse_args()
    if a.what == "faults":
        sys.exit(0 if faults() else 1)
    {"exams": lambda: exams(a.blender, a.only), "maths": maths, "table": table}[a.what]()
