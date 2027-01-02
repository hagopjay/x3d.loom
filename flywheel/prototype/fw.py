#!/usr/bin/env python3
"""A flywheel turn whose state is recomputed, never claimed.

    python3 fw.py turn turns/turn-001.json --repos ../.. --python <python with lxml> [--out receipt.json]
    python3 fw.py selftest --repos ../.. --python ...      # eight tampered turns, each must lose its state

States: candidate < reproduced < guarded < reused. A turn file holds commands, not verdicts. This runs them:
  reproduced  the signal command exits with the expected code and prints the expected words
  guarded     the guard rejects every 'reject' case with its named code, and passes every twin and decoy
  reused      a repository other than the origin runs the guard on its own files, and the result was not known before
'adopted' (merged by that repository) is a separate field. Only a person or a merge record can set it, so this tool
always reports it as not_observed. A command that crashes, times out or exits 2 is an error, never a catch.
Commands come from the turn file, so run only turn files you have read.
"""
import argparse, copy, hashlib, json, subprocess, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
STATES = ["none", "candidate", "reproduced", "guarded", "reused"]

MEMO = None   # selftest only: a play takes seconds and the same command on the same files is asked nine times
def run(cmd, env):
    args = [str(a).format(**env) for a in cmd]; t = time.perf_counter()
    if MEMO is not None and tuple(args) in MEMO: return dict(MEMO[tuple(args)])
    try: p = subprocess.run(args, capture_output=True, text=True, timeout=60, cwd=HERE); code, out = p.returncode, p.stdout
    except (subprocess.TimeoutExpired, OSError) as e: code, out = 2, f"error: {e}"
    r = dict(exit=code, out=out[-4000:], seconds=round(time.perf_counter() - t, 3))
    if MEMO is not None: MEMO[tuple(args)] = r
    return dict(r)

def head(path):
    p = subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"], capture_output=True, text=True); return p.stdout.strip() or "no git"

def evaluate(turn, env):
    steps, why, state = [], [], "none"
    def done(): return dict(schema="proposal/flywheel-receipt-0", turn=turn.get("id"), state=state, stopped_because=why, adopted="not_observed",
                            guard_sha256=hashlib.sha256((HERE / turn["guard"]["file"]).read_bytes()).hexdigest(), steps=steps, seconds=round(sum(s["seconds"] for s in steps), 2))
    sig = turn["signal"]
    if not (sig.get("what") and sig.get("intent")): why.append("the signal needs what happened and what should have happened"); return done()
    state = "candidate"
    r = run(sig["cmd"], env); steps.append(dict(step="signal", **r))
    if r["exit"] != 1 or sig["says"] not in r["out"]: why.append(f"signal not reproduced (exit {r['exit']})"); return done()
    state = "reproduced"
    g = turn["guard"]
    if not g["reject"] or not g["twin"] or not g["decoy"]: why.append("a guard needs reject, twin and decoy cases"); return done()
    for role in ("reject", "twin", "decoy"):
        for case in g[role]:
            r = run([x.replace("{case}", str(HERE / case["path"])) for x in g["cmd"]], env); steps.append(dict(step=role, case=case["path"], **r))
            if r["exit"] not in (0, 1): why.append(f"{role} {case['path']}: the guard errored, which is not a result"); return done()
            if role == "reject" and not (r["exit"] == 1 and case["code"] in r["out"]): why.append(f"{case['path']} was not rejected with {case['code']}"); return done()
            if role != "reject" and r["exit"] != 0: why.append(f"{role} {case['path']} was rejected"); return done()
    state = "guarded"; seen = set(); used = []
    for c in turn.get("consumers", []):
        root = Path(env["REPOS"]) / c["repo"]
        if c["repo"] == turn["origin"]: why.append(f"{c['repo']} is where the signal came from, so it is not reuse"); continue
        if not root.is_dir(): why.append(f"{c['repo']} not present: not_run"); continue
        h = head(root); k = (c["repo"], h)
        if k in seen: why.append(f"{c['repo']} at {h[:7]} was already counted"); continue
        seen.add(k); r = run([x.replace("{case}", str(root)) for x in g["cmd"]], env)
        steps.append(dict(step="consumer", repo=c["repo"], commit=h, **r))
        if r["exit"] == 1: used.append(c["repo"])
        else: why.append(f"{c['repo']}: the guard ran and changed nothing there" if r["exit"] == 0 else f"{c['repo']}: guard error")
    out_state = "reused" if used else state; state = out_state
    d = done(); d["reused_by"] = used; d["reuses"] = len(used); return d

def selftest(turn, env):
    global MEMO; MEMO = {}; code = turn["guard"]["reject"][0]["code"]
    T = lambda f: (lambda t: (f(t), t)[1])(copy.deepcopy(turn))
    def noop(t): t["guard"]["cmd"] = ["{PY}", "-c", "raise SystemExit(0)"]
    def always(t): t["guard"]["cmd"] = ["{PY}", "-c", f"print('{code}'); raise SystemExit(1)"]
    def crash(t): t["guard"]["cmd"] = ["{PY}", "-c", "raise SystemExit(2)"]
    def wrong(t): t["guard"]["cmd"] = ["{PY}", "-c", "print('something else'); raise SystemExit(1)"]
    def nosig(t): t["signal"]["cmd"] = ["{PY}", "-c", "pass"]
    def nodecoy(t): t["guard"]["decoy"] = []
    def selfuse(t): t["consumers"] = [dict(repo=t["origin"])]
    def nointent(t): t["signal"]["intent"] = ""
    plan = [("a guard that accepts everything", noop, "reproduced"), ("a guard that rejects everything", always, "reproduced"), ("a guard that crashes", crash, "reproduced"),
            ("a guard that rejects with the wrong code", wrong, "reproduced"), ("a signal nobody can reproduce", nosig, "candidate"), ("no legal decoy", nodecoy, "reproduced"),
            ("the origin claims its own reuse", selfuse, "guarded"), ("no stated intent", nointent, "none")]
    rows = [(n, want, evaluate(T(f), env)["state"]) for n, f, want in plan]
    for n, want, got in rows: print("ok  " if want == got else "FAIL", f"{n}: {got}")
    dup = T(lambda t: t["consumers"].append(dict(t["consumers"][0]))); a, b = evaluate(turn, env)["reuses"], evaluate(dup, env)["reuses"]
    print("ok  " if a == b else "FAIL", f"the same consumer listed twice still counts once: {a} and {b}")
    return 0 if a == b and all(w == g for _, w, g in rows) else 1

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("what", choices=["turn", "selftest"]); ap.add_argument("file", nargs="?", default=str(HERE / "turns/turn-001.json"))
    ap.add_argument("--repos", required=True); ap.add_argument("--python", default=sys.executable); ap.add_argument("--out")
    ap.add_argument("--xite", default="x_ite/dist", help="X_ITE dist folder, for turns whose signal is a played scene (needs node and playwright)"); a = ap.parse_args()
    env = dict(REPOS=str(Path(a.repos).resolve()), PY=a.python, HERE=str(HERE), XITE=str(Path(a.xite).resolve())); turn = json.loads(Path(a.file).read_text())
    if a.what == "selftest": sys.exit(selftest(turn, env))
    r = evaluate(turn, env)
    if a.out: Path(a.out).write_text(json.dumps(r, indent=1).replace(env["REPOS"], "<repos>").replace(str(HERE), "<here>").replace(a.python, "<python>").replace(env["XITE"], "<x_ite>") + "\n")
    print(f"{r['turn']}: {r['state'].upper()}" + (f", by {', '.join(r.get('reused_by', []))}" if r.get("reused_by") else "") + f"; adopted: {r['adopted']}; {r['seconds']} s")
    for w in r["stopped_because"]: print("  -", w)
