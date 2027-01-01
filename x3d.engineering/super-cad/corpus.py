"""Strangers' CAD through X3D and back: every solid in some public STEP files, none of them made for this test.

    python corpus.py FOLDER_OF_STEP_FILES [--out results/corpus.json] [--jobs 3]

The files are read where they lie and are not copied into the repository. For each solid: STEP to X3D text, X3D text back
to a solid, then volume, area, number of faces and validity are compared, and the time is kept.
"""
import argparse
import json
import multiprocessing as mp
import signal
import sys
import time
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from supercad import exact as x  # noqa: E402
from nanocct.TopAbs import TopAbs_SOLID  # noqa: E402

LIMIT = 300    # seconds for one solid


def one(job):
    path, k = job
    solids = CACHE.setdefault(path, None) or x.explore(x.read_step(path), TopAbs_SOLID)
    CACHE[path] = solids
    s, t = solids[k], time.time()
    row = {"file": Path(path).name, "solid": k}

    def late(*_):
        raise TimeoutError(f"over {LIMIT} s")
    signal.signal(signal.SIGALRM, late)
    signal.alarm(LIMIT)
    try:
        a = x.measure(s)
        text = ET.tostring(x.part_node(s, f"p{k}"))
        p = x.read_part(ET.fromstring(text))
        b = x.measure(p.shape)
        row |= {"faces": a["faces"], "faces_back": b["faces"], "kinds": dict(Counter(f["kind"].strip('"') for f in p.facts)),
                "valid_before": a["valid"], "valid_after": b["valid"], "analytic_again": p.said["analytic_faces"],
                "open_edges": p.said["free_edges"], "mended": p.said["mended"], "volume": a["volume"], "volume_error": b["volume"] / a["volume"] - 1,
                "area_error": b["area"] / a["area"] - 1, "x3d_bytes": len(text)}
    except Exception as e:                                                      # noqa: BLE001  (a failure is a result)
        row["failed"] = f"{type(e).__name__}: {e}"[:160]
    finally:
        signal.alarm(0)
    row["seconds"] = round(time.time() - t, 2)
    return row


CACHE = {}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--out", default="results/corpus.json")
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    files = sorted(p for p in Path(a.folder).iterdir() if p.suffix.lower() in (".stp", ".step"))
    if a.only:
        files = [f for f in files if f.name in a.only]
    jobs, bad = [], []
    for f in files:
        try:
            n = len(x.explore(x.read_step(f), TopAbs_SOLID))
        except Exception as e:                                                  # noqa: BLE001
            bad.append({"file": f.name, "failed": str(e)})
            continue
        print(f.name, n, "solids", flush=True)
        jobs += [(str(f), k) for k in range(n)]
    with mp.Pool(a.jobs) as pool:
        rows = pool.map(one, jobs, chunksize=max(1, len(jobs) // (a.jobs * 8)))
    good = [r for r in rows if "failed" not in r and r["valid_after"] and r["faces"] == r["faces_back"]
            and r["open_edges"] == 0 and abs(r["volume_error"]) < 1e-6]
    out = {"solids": len(rows), "came_back_whole": len(good), "faces": sum(r.get("faces", 0) for r in rows),
           "worst_volume_error_of_those": max((abs(r["volume_error"]) for r in good), default=None),
           "unreadable_files": bad, "rows": rows}
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n")
    print({k: v for k, v in out.items() if k != "rows"})
    for r in rows:
        if r not in good:
            print(json.dumps(r))
