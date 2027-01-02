"""python3 -m x3dcesium build IN.(x3d|glb) OUT [--at LAT LON HEIGHT --datum WGS84-ellipsoid|NAVD88] [--epoch 2010]
                                 [--max-cost 60000] [--instance-min 2] [--lean] [--plant swap-ids|drop-instance|height+33|z-up|lat-lon-swap|coarse-swap]

Writes OUT/tileset.json, OUT/tiles/*.glb, OUT/scene.json and OUT/receipt.json, then runs the gate. Exit 1 when it fails.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

from . import gate, plant, serialize, tiler
from .glbio import Refused
from .place import ELLIPSOID, place
from .scene import read


def build(src, out, at=None, datum=None, epoch=2010.0, max_cost=60_000, instance_min=2, lean=False, planted=None, check=True, log=lambda *a: None):
    t0 = time.time()
    src, out = Path(src), Path(out)
    scene = read(src)
    if at is None:
        if scene.geo is None:
            raise Refused("no place on Earth: the scene has no GeoLocation, so pass --at LAT LON HEIGHT --datum ...")
        at, datum = scene.geo, datum or ELLIPSOID                 # X3D's "WE" is the WGS84 ellipsoid: the file states its datum
    elif datum is None:
        raise Refused(f"--at needs --datum: {ELLIPSOID} or NAVD88")
    where = place(*at, datum, epoch)
    root, diag, levels = tiler.build(scene, max_cost=max_cost, log=log)
    stats = serialize.write(scene, root, diag, where.frame(), out, instance_min=instance_min, lean=lean, place=where.receipt(), name=src.name)
    if planted:
        plant.apply(planted, out)
    receipt = {"schema": "x3d.loom/cesium-build-receipt/1", "source": src.name, "source_sha256": hashlib.sha256(src.read_bytes()).hexdigest(),
               "source_bytes": src.stat().st_size, "place": where.receipt(), "occurrences": len(scene.occurrences), "unique_meshes": len(scene.meshes),
               "triangles": sum(scene.meshes[o.mesh].triangles for o in scene.occurrences), "diagonal_m": round(diag, 3),
               "flat_frame_sag_m": round((diag / 2) ** 2 / (2 * 6371000), 5), "depth": max(t.name.count("-") for t in root.walk()),
               **stats, "dropped": dict(scene.dropped), "planted": planted, "seconds_to_build": round(time.time() - t0, 1)}
    if check:
        receipt["gate"] = gate.check(scene, out)
    (out / "receipt.json").write_text(json.dumps(receipt, indent=1))
    return receipt


def main(argv=None):
    p = argparse.ArgumentParser(prog="x3dcesium", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["build"])
    p.add_argument("src")
    p.add_argument("out")
    p.add_argument("--at", nargs=3, type=float, metavar=("LAT", "LON", "HEIGHT"))
    p.add_argument("--datum")
    p.add_argument("--epoch", type=float, default=2010.0)
    p.add_argument("--max-cost", type=int, default=60_000)
    p.add_argument("--instance-min", type=int, default=2)
    p.add_argument("--lean", action="store_true", help="leave out UVs that no texture uses")
    p.add_argument("--plant", choices=sorted(plant.FAULTS))
    a = p.parse_args(argv)
    try:
        r = build(a.src, a.out, a.at, a.datum, a.epoch, a.max_cost, a.instance_min, a.lean, a.plant, log=lambda m: print("  " + m, file=sys.stderr))
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    print(json.dumps({k: v for k, v in r.items() if k not in ("gate", "place", "source_sha256")} | {"gate": r["gate"]["pass"], "findings": r["gate"]["findings"]}, indent=1))
    return 0 if r["gate"]["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
