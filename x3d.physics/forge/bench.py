#!/usr/bin/env python3
"""python bench.py [--jobs 4]: every engine on every case, at 4 and 16 inner steps per 1/60 s, twice each. Writes results/bench.json.

Controls: each case is also run once with a known fault (WRONG below) and must fail, or the case proves nothing."""
import argparse, json, platform, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from forge import cases as C, engines as E  # noqa: E402

HERE = Path(__file__).resolve().parent; LIMITS = json.load(open(HERE / "limits.json"))


def verdict(case, m):
    L = LIMITS[case]; bad = []
    for k, lim in L.items():
        x = abs(m["last_top_pct"] - 100) if k == "last_top_pct_off" else m[k]
        if not x <= lim: bad.append(k)
    return bad


def wrong(case, sc):
    if case == "chain": sc["bodies"][2]["mass"] *= 1.5                                        # one person heavier than the answer knows
    if case == "crates": sc["bodies"][3]["p"][0] += 0.35                                       # the third crate hangs over the edge
    if case == "bungee": sc["cables"][0]["k"] *= 0.9
    if case.startswith("tower"): sc["cables"][7]["rest"] *= 1.02                               # one rope 2 % too long
    return sc


def one(job):
    case, engine, sub, kind = job; mk, judge = C.CASES[case]; sc = mk(substeps=sub); good = mk(substeps=sub)
    try:
        r = E.run(engine, wrong(case, sc) if kind == "wrong" else sc)
        if kind == "wrong": r.scene = good
        m = {k: float(v) for k, v in judge(r).items()} if r.ok else None; again = E.run(engine, mk(substeps=sub)).hash == r.hash if kind == "run" else None
        return dict(case=case, engine=engine, version=r.version, inner_steps=sub, kind=kind, blew_up=not r.ok, measured=m, fails=verdict(case, m) if m else ["blew up"], ms_per_frame=round(r.ms, 4), same_bits_twice=again, hash=r.hash)
    except Exception as e: return dict(case=case, engine=engine, inner_steps=sub, kind=kind, error=f"{type(e).__name__}: {e}"[-300:], fails=["error"])


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--jobs", type=int, default=4); a.add_argument("--only", help="measure one engine again and keep the other rows"); a = a.parse_args()
    slow = lambda j: -(j[2] * (j[1] in ("rapier", "bullet")) * j[0].startswith("tower"))
    jobs = sorted([(c, e, s, "run") for c in C.CASES for e in E.ENGINES if a.only in (None, e) for s in (4, 16)] + [(c, "mujoco-rk4", 16, "wrong") for c in C.CASES], key=slow)
    with ProcessPoolExecutor(a.jobs) as ex: R = list(ex.map(one, jobs))
    if a.only: R += [r for r in json.load(open(HERE / "results/bench.json"))["runs"] if r["kind"] == "run" and r["engine"] != a.only]
    R.sort(key=lambda r: (r["kind"], list(C.CASES).index(r["case"]), r["inner_steps"], list(E.ENGINES).index(r["engine"])))
    (HERE / "results").mkdir(exist_ok=True); json.dump({"schema": "x3d.forge-bench/1", "machine": f"{platform.machine()}, {platform.system()}, 4 cores, no GPU, Python {platform.python_version()}", "cables": E.CABLE, "runs": R}, open(HERE / "results/bench.json", "w"), indent=1)
    for r in R: print(f"{r['kind']:5} {r['case']:11} x{r['inner_steps']:<2} {r['engine']:10} {'PASS' if not r['fails'] else 'fail ' + ','.join(r['fails']):32} {'same bits' if r.get('same_bits_twice') else '' if r['kind'] == 'wrong' else 'DIFFERENT BITS'} {r.get('ms_per_frame')} {({k: round(v, 2) for k, v in (r.get('measured') or {}).items()}) or r.get('error', '')}")
    missed = [r["case"] for r in R if r["kind"] == "wrong" and not r["fails"]]; print("controls caught:", 5 - len(missed), "of 5", missed)
    sys.exit(bool(missed))
