#!/usr/bin/env python3
"""python make_kit.py: writes scenes/*.json (physics to load) and x3d/*.x3d (the same scenes, solved, playing in any X3D viewer)."""
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path[:0] = [str(HERE)]
from forge import cases as C, engines as E, scene as S, x3d  # noqa: E402

CUTS = [(4 + 1.1 * i, c) for i, c in enumerate(["L3", "L4", "D4", "D5", "X3", "X4", "V4", "D6"])]; T = dict(substeps=16, feet="pinned")
SETS = {"tower-classic": ("Tensegrity tower, 39 ropes: cut the wrong one and it falls", lambda: C.tower("soft", seconds=4, **T)),
        "tower-strong": ("Tensegrity tower, 51 ropes: survives any single cut", lambda: C.tower("soft", seconds=4, spare=1, **T)),
        "trampoline": ("A 75 kg jumper on the tower", lambda: C.tower("soft", seconds=8, spare=1, jumper=75.0, **T)),
        "trampoline-cut": ("A 75 kg jumper while the ropes are cut one by one", lambda: C.tower("soft", seconds=14, spare=1, jumper=75.0, cut=CUTS, **T)),
        "human-chain": ("Four people and a 200 kg hook, swinging", lambda: C.chain(substeps=4))}


def one(n):
    title, mk = SETS[n]; sc = mk(); sc["name"] = n; r = E.run("box3d", sc); assert r.ok, n; (HERE / "scenes").mkdir(exist_ok=True); (HERE / "x3d").mkdir(exist_ok=True)
    S.save(sc, HERE / f"scenes/{n}.json"); x3d.write(sc, HERE / f"x3d/{n}.x3d", r, every=2, title=title, engine=f"Box3D {r.version}"); assert E.run("box3d", x3d.read(HERE / f"x3d/{n}.x3d")).hash == r.hash; return n, len(sc["bodies"]), len(sc["cables"]), round(r.ms, 3), r.hash


if __name__ == "__main__":
    with ProcessPoolExecutor(2) as ex:
        for x in ex.map(one, SETS): print(*x)
