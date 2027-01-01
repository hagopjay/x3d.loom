"""Was the fit check right? Build the fat parts for real, put them where it said, and look for overlap in 3D.

    python worst.py --truck PATH_TO_x3d-truck [--first]        writes results/worst.json or results/worst-first.json

`stack.py` never builds a worst-case part: it reasons about small gaps. Here every part is cut again with each surface
standing proud by its whole allowance, by the same programs that made the part, and the CAD kernel is asked whether any
two of them share space. The allowance is then turned up and down, to see that the parts start to collide where the check
says they must, and not somewhere else.
"""
import argparse
import json
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from multiprocessing import get_context
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from nanocct.Bnd import Bnd_Box
from nanocct.BRepAlgoAPI import BRepAlgoAPI_Common
from nanocct.BRepBndLib import BRepBndLib
from nanocct.BRepBuilderAPI import BRepBuilderAPI_Transform
from nanocct.BRepOffset import BRepOffset_Mode
from nanocct.BRepOffsetAPI import BRepOffsetAPI_MakeOffsetShape
from nanocct.GeomAbs import GeomAbs_JoinType
from nanocct.gp import gp_Ax1, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec

import gearbox
import stack
from design import FIRST, NOW
from supercad import exact, fits

STEEL = 0.05                                         # mm, half the zone of the rule for steel faces without one of their own


def swollen(shape, by):
    """The same solid with every face moved outwards. The kernel does this well for turned parts and discs, and badly for
    gears (it returned a smaller sun, called it valid, and said nothing), so gears are cut again instead."""
    if by <= 0:
        return shape
    o = BRepOffsetAPI_MakeOffsetShape()
    o.PerformByJoin(shape, by, 1e-4, BRepOffset_Mode.BRepOffset_Skin, False, False, GeomAbs_JoinType.GeomAbs_Arc)
    s = exact.explore(o.Shape(), exact.TopAbs_SOLID)[0]
    grew, skin = exact.rough(s)["volume"] - exact.rough(shape)["volume"], exact.rough(shape)["area"] * by
    assert abs(grew / skin - 1) < 0.1, "the kernel's offset went wrong"
    return s


def fat_parts(size, exe, by):
    """All fourteen parts, every printed surface proud by `by`."""
    out = gearbox.occ_parts(size, by, min(STEEL, by)) | gearbox.scad_parts(size, by)[0]
    for n, s in gearbox.truck_parts(exe, size).items():
        out[n] = s if n.startswith("pin") else swollen(s, by)           # the pins' seats may only be thinner than drawn
    return out


def placed(shape, move):
    """Shifted and turned the way the check asked: three shifts, then three turns counted 30 mm out."""
    w = [v / 30.0 for v in move[3:]]
    turn, t = math.hypot(*w), gp_Trsf()
    if turn > 1e-12:
        t.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(*w)), turn)
    shift = gp_Trsf()
    shift.SetTranslation(gp_Vec(*map(float, move[:3])))
    shift.Multiply(t)
    return BRepBuilderAPI_Transform(shape, shift, True).Shape()


def overlap(shapes, joined):
    """{pair: shared volume in mm3} for every pair that shares any."""
    box = {}
    for n, s in shapes.items():
        box[n] = Bnd_Box()
        BRepBndLib.AddOptimal_s(s, box[n], False, False)
    out = {}
    for a, b in combinations(shapes, 2):
        if box[a].IsOut(box[b]) or {a, b} in [set(j) for j in joined]:
            continue
        c = BRepAlgoAPI_Common(shapes[a], shapes[b]).Shape()
        v = exact.rough(c)["volume"] if exact.explore(c, exact.TopAbs_SOLID) else 0.0
        if v > 1e-6:
            out[f"{a}+{b}"] = round(v, 5)
    return out


def trial(job):
    size, exe, by, moves, joined = job
    shapes = {n: placed(s, moves[n]) if n in moves else s for n, s in fat_parts(size, exe, by).items()}
    return overlap(shapes, joined)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--truck", default="x3d-truck")
    ap.add_argument("--first", action="store_true")
    a = ap.parse_args()
    size = FIRST if a.first else NOW
    parts, rules, held, bought = stack.read(HERE / (".work/gearbox-first.x3d" if a.first else "scenes/gearbox.x3d"))
    m = fits.Machine(parts, "housing", held["joined"])
    own = {}
    for n in parts:
        own |= fits.allowances(n, m.skins[n], rules[n])

    def at(by):
        """The check's answer when printed surfaces stand proud by `by` and bought ones by what their rules allow."""
        grow = {k: by if k[0] not in bought else max(0.0, min(v[0], by)) for k, v in own.items()}
        gaps = m.gap - m.shrink(grow)
        room = m.room(gaps)[0]
        # a third of the room is given up for a placement that hardly moves anything
        move = m.rest(gaps, room - abs(room) / 3 - 1e-6)
        return room, {n: tuple(map(float, move[m.loose.index(m.body[n])])) for n in parts if m.body[n] in m.loose}
    lo, hi = 0.0, 0.5
    for _ in range(30):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if at(mid)[0] >= 0 else (lo, mid)
    limit = lo
    tries = [("as printed", gearbox.PRINTED / 2)] + ([] if limit < 0.01 else [("just under the limit", 0.97 * limit), ("just over the limit", 1.03 * limit)])
    jobs = [(size, a.truck, by, at(by)[1], held["joined"]) for _, by in tries]
    with ProcessPoolExecutor(3, mp_context=get_context("fork")) as pool:
        rows = [{"case": c, "every_surface_proud_by_mm": round(by, 5), "the_check_says_room_mm": round(at(by)[0], 5), "overlaps_mm3": o,
                 "agree": (at(by)[0] >= -1e-9) == (not o)} for (c, by), o in zip(tries, pool.map(trial, jobs))]
    out = {"design": "first" if a.first else "now", "surfaces_may_stand_proud_by_mm": round(limit, 5), "tries": rows}
    (HERE / "results" / ("worst-first.json" if a.first else "worst.json")).write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))
    return 0 if all(r["agree"] for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
