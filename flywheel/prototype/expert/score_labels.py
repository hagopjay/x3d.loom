#!/usr/bin/env python3
"""python3 score_labels.py answers.json [key.json]   Score an expert's pasted answers. The expert is measured too, kindly:
known-answer cards give agreement with a 95% range, repeated cards give self-consistency, open cards become work."""
import json, math, sys
from pathlib import Path
K = json.loads((Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).parent / "key.json").read_text()); A = json.loads(Path(sys.argv[1]).read_text())["answers"]
ok = n = unsure = 0; seen = {}; same = pairs = 0; todo = []
for a in A:
    src = K[a["card"]]; k = K[src]
    if src in seen: pairs += 1; same += seen[src] == a.get("says"); continue      # a repeat is not counted twice
    seen[src] = a.get("says")
    if k["answer"] in ("yes", "no"):
        if a.get("says") == "unsure" or not a.get("says"): unsure += 1
        else: n += 1; ok += a["says"] == k["answer"]
        if a.get("says") != k["answer"]: todo.append(("disagrees with the answer key: recheck the key first", k["scene"], a.get("says"), a.get("why", "")))
    else: todo.append(("open call, now decided by a person", src, a.get("says"), a.get("why", "")))
def wilson(k, n, z=1.96):
    p = k / n; d = 1 + z * z / n; c = (p + z * z / 2 / n) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / 4 / n / n) / d; return f"{c - h:.0%} to {c + h:.0%}"
print(f"known answers: {ok} of {n} agree" + (f" (95% range {wilson(ok, n)})" if n else "") + f", {unsure} can't tell; repeats answered the same: {same} of {pairs}")
for want, word in (("no", "faulty scenes turned down"), ("yes", "correct scenes approved")):   # one agreement figure hides which way a person leans
    g = [v for c, v in seen.items() if K[c]["answer"] == want]; print(f"{word}: {g.count(want)} of {len(g)}" + (f", {g.count('unsure')} can't tell" if 'unsure' in g else ""))
for t in todo: print("next turn:", *t, sep=" | ")
