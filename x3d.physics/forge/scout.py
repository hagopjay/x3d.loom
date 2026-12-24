#!/usr/bin/env python3
"""python scout.py: has any engine or solver we rely on moved since we last measured it? Asks PyPI and npm, installs nothing.

Writes results/scout.json. A source that cannot be reached is named, so a quiet week and a broken week never look the same.
After an update: change `have` in engines.json, run bench.py and study.py, and compare with the committed results."""
import json, re, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent; stable = lambda v: not re.search(r"[a-z]|-", v)
key = lambda v: [int(x) for x in re.findall(r"\d+", v)]


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "forge-scout/1"}), timeout=30) as r: return json.load(r)


def ask(e):
    try:
        if "pypi" in e: d = get(f"https://pypi.org/pypi/{e['pypi']}/json"); live = {v: f[0]["upload_time"][:10] for v, f in d["releases"].items() if f and not f[0].get("yanked")}
        else: d = get(f"https://registry.npmjs.org/{e['npm'].replace('/', '%2F')}"); live = {v: d["time"][v][:10] for v, x in d["versions"].items() if not x.get("deprecated")}
        good = [v for v in live if stable(v)] or list(live); v = max(good, key=key); step = next((n for n, a, b in zip(("major", "minor", "patch"), key(v) + [0] * 3, key(e["have"]) + [0] * 3) if a != b), None)
        return {**e, "latest": v, "released": live[v], "moved": step if key(v) > key(e["have"]) else None}
    except Exception as x: return {**e, "unreachable": f"{type(x).__name__}: {x}"[:200]}


if __name__ == "__main__":
    with ThreadPoolExecutor(8) as ex: R = list(ex.map(ask, json.load(open(HERE / "engines.json"))["watch"]))
    (HERE / "results").mkdir(exist_ok=True); json.dump(R, open(HERE / "results/scout.json", "w"), indent=1); new = [r for r in R if r.get("moved")]; lost = [r for r in R if "unreachable" in r]
    for r in new: print(f"{r['moved'].upper():5} {r['name']}: {r['have']} -> {r['latest']} ({r['released']}). {r['role']}. {r['news']}")
    for r in lost: print(f"NOT REACHED {r['name']}: {r['unreachable']}")
    print(f"{len(R)} watched, {len(new)} moved, {len(lost)} not reached"); sys.exit(1 if len(lost) == len(R) else 0)
