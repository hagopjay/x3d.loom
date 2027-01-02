#!/usr/bin/env python3
"""Plant each fault in a copy of a finished tileset and ask every gate. A gate that stays green on a fault it claims is broken.

  python3 tools/fault_matrix.py SCENE.x3d TILESET REFERENCE.glb [--sse 16] [--only swap-ids ...] [--views 3] [--out R.json] [--chromium PATH]

Two questions are kept apart. The gate reads the source scene: "was it converted faithfully?". It cannot know where on Earth the
scene belongs, so the three placement faults must pass it. The witnesses know the place: "is it true on Earth?".
"""
import argparse
import json
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from x3dcesium import gate, plant, scene, witness  # noqa: E402

EXPECT = {  # fault: (gate, finest-level witness, coarse-level witness); True = must fail, None = not asked
    None: (False, False, False),
    "swap-ids": (True, True, None),
    "drop-instance": (True, None, None),                 # pixels are a sample: one small part can hide from them, and did. The gate counts every part
    "coarse-swap": (True, None, True),
    "height+33": (False, True, True),
    "lat-lon-swap": (False, True, True),
    "z-up": (False, True, True),
}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("scene"), p.add_argument("tiles"), p.add_argument("reference")
    p.add_argument("--sse", type=float, default=0), p.add_argument("--views", type=int, default=3), p.add_argument("--grid", type=int, default=16)
    p.add_argument("--only", nargs="*"), p.add_argument("--viewers", nargs="*", default=["cesium", "three"])
    p.add_argument("--out"), p.add_argument("--chromium"), p.add_argument("--jobs", type=int, default=3)
    a = p.parse_args()
    src, tiles = scene.read(a.scene), Path(a.tiles)
    where = json.loads((tiles / "receipt.json").read_text())["place"]
    at = (where["lat"], where["lon"], where["h"])
    ref = witness.Reference(a.reference)
    faults = [f for f in EXPECT if a.only is None or f is None or f in a.only]
    col = 2 if a.sse else 1
    rows, ok = [], True
    with tempfile.TemporaryDirectory() as tmp:
        jobs = {}
        with ThreadPoolExecutor(a.jobs) as pool:
            for f in faults:
                if f and EXPECT[f][col] is None:
                    continue
                d = Path(tmp) / (f or "clean")
                shutil.copytree(tiles, d)
                if f:
                    plant.apply(f, d)
                for v in a.viewers:
                    jobs[f, v] = pool.submit(witness.witness, d, a.reference, at, a.views, a.grid, a.sse, v, None, a.chromium)
                jobs[f, "gate"] = pool.submit(gate.check, src, d)
            for (f, who), j in jobs.items():
                r, want = j.result(), EXPECT[f][0 if who == "gate" else col]
                row = {"fault": f or "none", "asked": who, "must_fail": want, "failed": not r["pass"], "right": want != r["pass"]}
                row |= {"why": r["findings"][:1]} if who == "gate" else {k: r[k] for k in ("asked", "wrong", "wrong_distance", "sky_hit")} | {"viewer": who, "pixels": r["asked"]}
                ok &= row["right"]
                rows.append(row)
                print(json.dumps(row), flush=True)
    if a.out:
        Path(a.out).write_text(json.dumps({"schema": "x3d.loom/cesium-fault-matrix/1", "scene": Path(a.scene).name, "sse": a.sse, "pass": ok, "rows": rows}, indent=1))
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
