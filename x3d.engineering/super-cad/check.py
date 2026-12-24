"""Judge the gearbox scene. Reads only scenes/gearbox.x3d and what the other checks left in results/, never the program that made them.

    python check.py --truck PATH_TO_x3d-truck       exit 0 when every requirement holds and every planted fault is caught

  shape     each part rebuilt from the X3D, then its volume by OpenCASCADE and by monsterTruck's own reader and mesher
  motion    the interpolators in the file played frame by frame, looking for teeth that touch, on outlines from the formula
  fit       every pair of parts checked for overlap in 3D at rest, and the answers of stack.py and worst.py for parts at
            their worst; the teeth also played through a full turn with every surface standing proud
  mass      MuJoCo turns the crank with the file's masses; the pick-up is compared with an energy sum done by hand
  strength  the two weakest places, formula against finite elements
"""
import argparse
import json
import math
import subprocess
import sys
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
from pathlib import Path

import mujoco
import numpy as np
from shapely import affinity, clip_by_rect
from shapely.geometry import Polygon

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from supercad import exact  # noqa: E402
from design import SHOPS, planetary  # noqa: E402

SCENE = HERE / "scenes" / "gearbox.x3d"
P = planetary()
num = lambda s: [float(v) for v in s.replace(",", " ").split()]


# ---------------------------------------------------------------- shape
def shapes(truck):
    root = ET.parse(SCENE).getroot()
    parts = [exact.read_part(p) for p in root.iter("CADPart")]
    rows = {}
    for p in parts:
        m = exact.measure(p.shape)                  # rebuilt solid, weighed by the separate ruler
        rows[p.name] = {"faces": m["faces"], "valid": m["valid"], "open_edges": p.said["free_edges"], "volume_mm3": m["volume"], "opencascade_difference": exact.rough(p.shape)["volume"] / m["volume"] - 1,
                        "error_against_file": m["volume"] / float(p.said["volume"]) - 1, "made_by": p.said["madeBy"].strip('"')}
    # monsterTruck wants no face that closes on itself, so it gets the same solids with their tubes cut open
    work = HERE / ".work"
    work.mkdir(exist_ok=True)

    def second(p):
        f = work / f"{p.name}.x3d"
        exact.save(exact.scene([exact.part_node(p.shape, p.name, split=True)], p.name), f)
        got = []
        for tol in (0.04, 0.02):
            r = subprocess.run([truck, "measure", str(f), str(tol)], capture_output=True, text=True, timeout=100)
            got.append(json.loads(r.stdout.splitlines()[-1]) if r.returncode == 0 and r.stdout.strip() else {"failed": r.stderr[-120:]})
        return p.name, got
    with ThreadPoolExecutor(3) as pool:
        for name, (a, b) in pool.map(second, parts):
            r = rows[name]
            if "failed" in a or "failed" in b:
                r["monstertruck"] = a.get("failed") or b.get("failed")
                continue
            r |= {"monstertruck_volume_mm3": b["volume"], "monstertruck_closed": b["closed"],
                  "monstertruck_difference": b["volume"] / r["volume_mm3"] - 1,
                  "monstertruck_difference_coarse": a["volume"] / r["volume_mm3"] - 1}
    return parts, rows


# ---------------------------------------------------------------- motion
def player(root):
    """What the file itself says every shaft does at a fraction of the cycle. Rotations between keys take the short way."""
    turn = {}
    for r in root.iter("ROUTE"):
        if r.get("fromField") == "value_changed" and r.get("toField") == "set_rotation":
            turn[r.get("toNode")] = r.get("fromNode")
    table = {}
    for o in root.iter("OrientationInterpolator"):
        key, val = num(o.get("key")), np.array(num(o.get("keyValue"))).reshape(-1, 4)
        ang = [val[0, 3] * np.sign(val[0, 2] or 1)]
        for v in val[1:]:
            step = (v[3] * np.sign(v[2] or 1) - ang[-1] + math.pi) % (2 * math.pi) - math.pi
            ang.append(ang[-1] + step)
        table[o.get("DEF")] = (key, ang)
    return lambda who, f: float(np.interp(f, *table[turn[who]]))


def sweep(root, steps=367, grow=0.0, spoil=None):
    """Smallest gap between teeth over one full cycle, and the worst overlap. 367 is a prime, so no two frames show the
    teeth in the same position. Only the meeting zones are cut out and compared, seen along the line to each planet."""
    at = player(root)
    sun, planet, space = (g.buffer(s * grow) if grow else g for g, s in
                          ((Polygon(P.sun.outline(0)), 1), (Polygon(P.planet.outline(0)), 1), (Polygon(P.ring.outline(P.ring_rest())), -1)))
    ring = Polygon([(48 * math.cos(t), 48 * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 181)[:-1]]).difference(space)
    rot = lambda g, a: affinity.rotate(g, a, origin=(0, 0), use_radians=True)
    rest, r = P.pose(0.0)[1], P.arm / 2
    zones = (r - 3, -7, r + 3, 7), (P.ring.r - 4, -10, P.ring.r + 4, 10)
    gap, worst = 9e9, 0.0
    for i in range(steps):
        f = i / steps
        s, c = at("InputShaft", f), at("OutputCarrier", f) * (spoil or 1)
        for k, (place, spin) in enumerate(rest):
            look = place + c
            g = affinity.translate(rot(planet, spin + at(f"planet{k}", f) + c - look), P.arm)
            for other, turn, zone in ((sun, s, zones[0]), (ring, 0.0, zones[1])):
                a, b = clip_by_rect(g, *zone), clip_by_rect(rot(other, turn - look), *zone)
                if a.intersects(b):
                    worst, gap = max(worst, a.intersection(b).area), 0.0
                else:
                    gap = min(gap, a.distance(b))
        if worst > 0 and (spoil or grow):
            break
    return gap, worst


def room_to_grow(root):
    """How much every tooth surface may swell (a printer's error) before the gears bind."""
    lo, hi = 0.0, 0.3
    for _ in range(7):
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if sweep(root, 24, mid)[1] > 1e-6 else (mid, hi)
    return lo


# ---------------------------------------------------------------- fit
def overlaps(parts):
    from nanocct.BRepAlgoAPI import BRepAlgoAPI_Common
    from nanocct.Bnd import Bnd_Box
    from nanocct.BRepBndLib import BRepBndLib
    box = {}
    for p in parts:
        b = Bnd_Box()
        BRepBndLib.Add_s(p.shape, b)
        box[p.name] = b
    bad, tried = {}, 0
    for a, b in combinations(parts, 2):
        if box[a.name].IsOut(box[b.name]):
            continue
        tried += 1
        c = BRepAlgoAPI_Common(a.shape, b.shape).Shape()
        v = exact.rough(c)["volume"] if exact.explore(c, exact.TopAbs_SOLID) else 0.0
        if v > 1e-6:
            bad[f"{a.name}+{b.name}"] = v
    return tried, bad


# ---------------------------------------------------------------- mass
def pick_up(root, torque=1e-3):
    """Angular acceleration of the crank under a small steady torque: MuJoCo with the gears as joint equations, and by hand."""
    body = {b.get("DEF"): b for b in root.iter("RigidBody") if b.get("DEF")}
    inert = {}
    for n, b in body.items():
        J = np.array(num(b.get("inertia"))).reshape(3, 3)
        inert[n] = (float(b.get("mass")), np.array(num(b.get("centerOfMass"))), J)
    hinge = {h.get("DEF"): num(h.get("anchorPoint")) for h in root.iter("SingleAxisHingeJoint")}
    side = 1 / P.ratio
    own = -(1 - side) * P.zs / P.zp                  # planet spin seen from the carrier, per turn of the crank
    ine = lambda n: 'mass="%r" pos="%s" fullinertia="%s"' % (inert[n][0], " ".join(map(repr, map(float, inert[n][1]))),
                                                             " ".join(repr(float(inert[n][2][i][j])) for i, j in ((0, 0), (1, 1), (2, 2), (0, 1), (0, 2), (1, 2))))
    planets = "".join(f'<body><joint name="{n}" axis="0 1 0" pos="{" ".join(map(repr, hinge[n.replace("Body", "Hinge")]))}"/><inertial {ine(n)}/></body>'
                      for n in inert if n.startswith("planet"))
    eq = f'<joint joint1="OutputBody" joint2="InputBody" polycoef="0 {side!r} 0 0 0" solref="0.0004 1" solimp="0.9999 0.99999 0.001"/>' + "".join(
        f'<joint joint1="{n}" joint2="InputBody" polycoef="0 {own!r} 0 0 0" solref="0.0004 1" solimp="0.9999 0.99999 0.001"/>' for n in inert if n.startswith("planet"))
    m = mujoco.MjModel.from_xml_string(
        f'<mujoco><option gravity="0 0 0" timestep="0.0002" integrator="implicitfast"/><worldbody><body><joint name="InputBody" axis="0 1 0"/><inertial {ine("InputBody")}/></body>'
        f'<body><joint name="OutputBody" axis="0 1 0"/><inertial {ine("OutputBody")}/>{planets}</body></worldbody><equality>{eq}</equality></mujoco>')
    d = mujoco.MjData(m)
    d.qfrc_applied[0] = torque
    n = 1000
    for _ in range(n):
        mujoco.mj_step(m, d)
    engine = d.qvel[0] / (n * m.opt.timestep)
    about = lambda k, x=0.0, z=0.0: inert[k][2][1, 1] + inert[k][0] * ((inert[k][1][0] - x) ** 2 + (inert[k][1][2] - z) ** 2)
    felt = about("InputBody") + side ** 2 * about("OutputBody")
    for k in inert:
        if k.startswith("planet"):
            felt += side ** 2 * inert[k][0] * (P.arm / 1000) ** 2 + (side + own) ** 2 * inert[k][2][1, 1]
    return float(engine), float(torque / felt)


# ---------------------------------------------------------------- verdict
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--truck", default="x3d-truck")
    a = ap.parse_args()
    root = ET.parse(SCENE).getroot()
    parts, rows = shapes(a.truck)
    gap, worst = sweep(root)
    tried, bad = overlaps(parts)
    engine, hand = pick_up(root)
    s = json.loads((HERE / "results" / "strength.json").read_text())
    grow = room_to_grow(root)
    kept = json.loads((HERE / "results" / "fits.json").read_text())
    built = json.loads((HERE / "results" / "worst.json").read_text())
    before = json.loads((HERE / "results" / "fits-first.json").read_text())
    proud = built["tries"][0]["every_surface_proud_by_mm"]
    silent = [f.get("DEF") for f in root.iter("CADFace") if not any(m.get("name") == "toleranceRules" for m in f.iter("MetadataString"))]
    at = player(root)
    ratio = at("InputShaft", 1.0) / at("OutputCarrier", 1.0)
    second = [r for r in rows.values() if "monstertruck_volume_mm3" in r]
    gates = {
        "every part comes back closed and valid": all(r["valid"] and r["open_edges"] == 0 for r in rows.values()),
        "volumes match the file to 1 part in a million": max(abs(r["error_against_file"]) for r in rows.values()) < 1e-6,
        "monsterTruck agrees on every part within 0.2 %": len(second) == len(rows) and all(r["monstertruck_closed"] and abs(r["monstertruck_difference"]) < 2e-3 for r in second),
        "four turns of the crank give one turn of the drum": abs(ratio - 4) < 1e-9,
        "no tooth touches another in a full cycle": worst == 0 and gap > 0,
        "no two parts share space at rest": not bad,
        "every face says how wrong it may be": not silent,
        "with every part at its worst it still goes together": kept["as_the_file_says"]["goes_together"],
        "fat parts built for real agree with that": all(t["agree"] for t in built["tries"]) and len(built["tries"]) == 3,
        "fat teeth stay clear through a full turn": sweep(root, 367, proud)[1] == 0,
        "MuJoCo and the energy sum agree within 0.1 %": abs(engine / hand - 1) < 1e-3,
        "toothSafety at least 1.5": s["tooth"]["safety"] >= 1.5,
        "shaftSafety at least 1.5": s["shaft"]["safety"] >= 1.5,
        "teeth and shaft hold at their thinnest": min(s["tooth_at_its_thinnest"]["safety"], s["shaft_at_its_thinnest"]["safety"]) >= 1.0,
        "round shaft: formula and elements within 2 %": abs(s["shaft"]["fea_round_MPa"] / s["shaft"]["formula_round_MPa"] - 1) < 0.02,
        "tooth: finer mesh changes the answer by under 3 %": abs(s["tooth"]["fea_tension_coarse_MPa"] / s["tooth"]["fea_tension_MPa"] - 1) < 0.03,
    }
    # faults planted on purpose: a check that cannot fail proves nothing
    faults = {
        "a drum that turns 1 % too fast": sweep(root, 180, spoil=1.01)[1] > 0,
        "teeth 0.2 mm too fat": sweep(root, 24, 0.2)[1] > 0,
        "the first design, which leaves no room for a printer": not before["as_the_file_says"]["goes_together"],
        **kept["spoiled_rules_caught"],
        "the first, thinner shaft": s["shaft_first_design"]["safety"] < 1.5,
        "a face left out": _open(root),
        "weights read the wrong way": _weights(root),
    }
    shop = kept["shops"]["Powder printer (MJF, SLS)"]
    open_points = {"swelling the teeth can take without moving, mm per surface": round(grow, 3),
                   "swelling the whole gearbox can take, mm per surface": built["surfaces_may_stand_proud_by_mm"],
                   "what a powder printer promises, mm per surface": proud,
                   "too much for it": [n for n in SHOPS if not kept["shops"][n]["goes_together"]],
                   "the price": f"the crank has {shop['crank_play_deg']['usual']} degrees of free play in the usual case and {shop['crank_play_deg']['worst']} at worst",
                   "at the thinnest": f"teeth {s['tooth_at_its_thinnest']['safety']:.2f} times as strong as needed, below the goal of 1.5"}
    out = {"gates": gates, "faults_caught": faults, "open_points": open_points, "parts": rows,
           "motion": {"ratio": ratio, "smallest_gap_mm": gap, "worst_overlap_mm2": worst, "poses": 367},
           "fit": {"pairs_tried": tried, "overlaps_mm3": bad},
           "mass": {"mujoco_rad_s2": engine, "by_hand_rad_s2": hand, "difference": engine / hand - 1, "mujoco": mujoco.__version__}, "strength": s}
    (HERE / "results" / "verdict.json").write_text(json.dumps(out, indent=1, default=lambda v: v.item()) + "\n")
    proof = {"status": "Worked example, not for construction", "requirement": "One hand (50 N on a 60 mm crank) gives 12 N m at the drum",
             "ratio": ratio, "smallestToothGapMm": gap, "toothSafety": s["tooth"]["safety"], "shaftSafety": s["shaft"]["safety"],
             "checkedBy": "OpenCASCADE 8.0.2, monsterTruck 0.4.3, MuJoCo " + mujoco.__version__ + ", scikit-fem, shapely",
             "surfacesMayStandProudMm": built["surfaces_may_stand_proud_by_mm"], "printerPromisesMm": proud,
             "crankFreePlayDeg": shop["crank_play_deg"]["usual"],
             "open": "Print one sun and one planet first. The sums say they fit at the printer's worst; nobody has held them yet"}
    (HERE / "results" / "proof.json").write_text(json.dumps(proof, indent=1) + "\n")
    print(json.dumps({"gates": gates, "faults_caught": faults, "open_points": open_points, "motion": out["motion"], "mass": out["mass"], "fit": out["fit"]}, indent=1, default=lambda v: v.item()))
    ok = all(gates.values()) and all(faults.values())
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


def _open(root):
    p = ET.fromstring(ET.tostring(next(p for p in root.iter("CADPart") if p.get("name") == "drum")))
    p.remove(p.find("CADFace"))
    return exact.read_part(p).said["free_edges"] > 0


def _weights(root):
    """A tube whose control points are not multiplied by their weights passes every schema and is no longer a tube."""
    p = ET.fromstring(ET.tostring(next(p for p in root.iter("CADPart") if p.get("name") == "drum")))
    for g in p.iter("NurbsTrimmedSurface"):
        if g.get("weight"):
            w, c = num(g.get("weight")), g.find("CoordinateDouble")
            v = num(c.get("point"))
            c.set("point", exact.nums(x / w[i // 3] for i, x in enumerate(v)))
    try:
        q = exact.read_part(p, analytic=False)
        return abs(exact.measure(q.shape)["volume"] / float(q.said["volume"]) - 1) > 1e-3
    except Exception:                                                           # noqa: BLE001  (it fell apart: also caught)
        return True


if __name__ == "__main__":
    sys.exit(main())
