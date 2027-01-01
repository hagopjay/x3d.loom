"""Every pair of tooth counts the page allows, turned through one tooth at the least play it allows (a tenth of a module).
Do any teeth run into each other? The outlines come from the formula in supercad/gear.py, not from a CAD shape.
    python web/sweep.py OUT.json"""
import json
import math
import pathlib
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import shapely
import shapely.affinity as move

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from supercad.gear import Planetary  # noqa: E402

SUN, PLANET, PLAY, POSES = range(12, 37), range(12, 31), 0.1, 10


def worst(pair):
    sun, planet = pair
    p = Planetary(1.0, sun, planet, 2, PLAY, 1)
    def shape(g, turn=0.0):
        s = shapely.Polygon(g.outline(turn, steps=7))
        clean = s if s.is_valid else s.buffer(0)           # two points that fall on each other can cross by a rounding error
        assert clean.geom_type == "Polygon" and abs(clean.area - s.area) < 1e-9 * s.area
        return clean

    a, b, ring = shape(p.sun), shape(p.planet), shape(p.ring, p.ring_rest()).exterior
    gap, bad = math.inf, 0.0
    # sun and planet meet again after the sun has turned one tooth as seen from the carrier
    for t in np.linspace(0, 2 * math.pi / sun * p.ratio / (p.ratio - 1), POSES, endpoint=False):
        at, spin = p.pose(t)[1][0]
        q = move.translate(move.rotate(b, spin, origin=(0, 0), use_radians=True), p.arm * math.cos(at), p.arm * math.sin(at))
        s = move.rotate(a, t, origin=(0, 0), use_radians=True)
        gap = min(gap, s.distance(q), q.distance(ring))
        bad = max(bad, s.intersection(q).area, q.difference(shapely.Polygon(ring)).area)
    return sun, planet, gap, bad


if __name__ == "__main__":
    with ProcessPoolExecutor(3) as pool:
        rows = list(pool.map(worst, [(s, p) for s in SUN for p in PLANET], chunksize=16))
    tight = min(rows, key=lambda r: r[2])
    out = {"pairs": len(rows), "poses_each": POSES, "play_modules": PLAY, "pairs_that_touch": sum(r[3] > 0 or r[2] <= 0 for r in rows),
           "tightest": {"sun": tight[0], "planet": tight[1], "gap_modules": round(tight[2], 4)}}
    pathlib.Path(sys.argv[1]).write_text(json.dumps(out, indent=1) + "\n")
    print(out)
