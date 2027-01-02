#!/usr/bin/env python3
"""The signal, played for real: does the faulty scene still break its stated intent in X_ITE?
    python3 probe_play.py <x_ite dist> <folder with set-a/fault-01.x3d and set-a/pair-01.intent>
Prints SIGNAL_REPRODUCED and exits 1 when an intent line fails on a scene that loaded. Anything else is 0 or an error (2)."""
import json, subprocess, sys, tempfile
from pathlib import Path
xite, case = sys.argv[1:3]; play = Path(__file__).resolve().parent / "evals/play-anchored.mjs"
with tempfile.TemporaryDirectory() as t:
    p = subprocess.run(["node", str(play), xite, case, t + "/r.json", "--intent", case], capture_output=True, text=True)
    try: files = json.loads(Path(t, "r.json").read_text())["files"]
    except (OSError, ValueError, KeyError): print("error: the play did not finish:", p.stderr[-300:]); sys.exit(2)
r = next(iter(files.values())); failed = [a for a in r.get("assertions", []) if not a["holds"]]
if r["result"] == "fails" and failed: print("SIGNAL_REPRODUCED:", "; ".join(a["line"] for a in failed)); sys.exit(1)
print(r["result"]); sys.exit(0 if r["result"] == "all hold" else 2)
