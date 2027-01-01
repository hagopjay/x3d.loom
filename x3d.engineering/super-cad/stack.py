"""Does the gearbox go together when every part is at its worst? Reads only the scene, and answers for every shop.

    python stack.py                   judge scenes/gearbox.x3d, write results/fits.json
    python stack.py --first           the same for the design as it was first drawn, and what has to change

The rules come from the file: each CADFace says how wrong it may be. The fits do not come from anywhere: they are found
from the shapes (see supercad/fits.py). For the other shops the printed parts' rules are swapped for that shop's promise.
"""
import argparse
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from dataclasses import replace
from multiprocessing import get_context
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from design import FIRST, SHOPS
from supercad import exact, fits, tolerance

RUNNING = 0.02                                       # mm of room that must be left over, so that things still turn


def read(path):
    """Solids, rules, what is held together and what is bought, from the X3D file alone."""
    root = ET.parse(path).getroot()
    parts, rules, bought = {}, {}, set()
    for p in root.iter("CADPart"):
        if p.get("USE"):
            continue
        got = exact.read_part(p)
        parts[p.get("name")] = got.shape
        rules[p.get("name")] = tolerance.read_rules(p)
        if got.said.get("material", "").strip('"') == "steel":
            bought.add(p.get("name"))
    pairs = {k: [tuple(g.split()) for m in root.iter("MetadataString") if m.get("name") == k for g in re.findall(r'"([^"]+)"', m.get("value"))]
             for k in ("joined", "glued")}
    return parts, rules, pairs, bought


def promise(shop, size):
    """What a shop promises on one size: plus or minus this much."""
    a, b, c = SHOPS[shop]
    return a if size <= 6 else b if size <= 30 else c


def for_shop(machine, own, bought, shop):
    """The allowances with every printed surface at that shop's promise. A size may be wrong by its promise, and it has
    two surfaces, so each may be wrong by half."""
    out = dict(own)
    for name, skin in machine.skins.items():
        if name not in bought:
            for f in skin.features.values():
                e = promise(shop, 3.0 if f.kind == "teeth" else f.size or 20.0) / 2
                out[(name, f.name)] = (e, -e)
    return out


# ---------------------------------------------------------------- saying it plainly
KIN = re.compile(r"\d+$")


def plain(part, feature):
    """`planet0` and `hole 8.3 at (27, 0)` become `planet` and `hole 8.3`: twins are one thing to a reader."""
    return KIN.sub("", part), re.sub(r" at \(.*| #\d+", "", re.sub(r"(slanted )?face( [xy]=\S+)?( \d+)?$", "flat", feature))


def report(machine, allow, need=RUNNING):
    """Every fit that fails at the worst, twins folded together, worst first."""
    j = machine.judge({k: v[0] for k, v in allow.items()}, need)
    seen = {}
    for r in j["rings"]:
        who = frozenset(plain(*s) for s in r["blame"])
        if who not in seen or r["honest"] < seen[who]["room_mm"]:
            old = seen.get(who, {"times": 0})
            blame = {}
            for s, b in r["blame"].items():
                blame[plain(*s)] = blame.get(plain(*s), 0.0) + b
            seen[who] = {"room_mm": round(r["honest"], 4), "times": old["times"], "between": [
                {"part": p, "feature": f, "share": round(b, 3)} for (p, f), b in sorted(blame.items(), key=lambda x: -x[1])]}
        seen[who]["times"] += 1
    return j["room"], j["placement"], sorted(seen.values(), key=lambda r: r["room_mm"])


def price(bought):
    """What it costs to cut a surface back. Holes are free to open. Teeth and shafts carry the load, so they cost more."""
    def ask(part, feature):
        if part in bought:
            return None
        p, f = plain(part, feature)
        if f.startswith("outside"):
            return None
        return ("teeth" if f == "teeth" else f"{p}: {f}"), (3.0 if f == "teeth" else 1.0)
    return ask


def spread(machine, allow, glued, sets=400, seed=1):
    """How many sets of parts would go together if a shop's errors scatter evenly round nominal, 1 in 16,000 outside its
    promise (Cpk 1.33). Real errors lean the same way within one print, so this is a guide and not a promise. Also the
    play of the input shaft in the middle one of the sets that fit."""
    rng = np.random.default_rng(seed)
    keys = sorted(allow)
    top, low = (np.array([allow[k][i] for k in keys]) for i in (0, 1))
    good, felt = 0, []
    for k in range(sets):
        g = dict(zip(keys, (top + low) / 2 + rng.standard_normal(len(keys)) * (top - low) / 8))
        fits_ = machine.room(machine.gap - machine.shrink(g))[0] >= 0
        good += fits_
        if fits_ and len(felt) < 40:
            felt.append(machine.play(g, "sun", ["drum"], glued))
    felt = sorted(math.inf if f is None else f for f in felt)
    return good / sets, felt[len(felt) // 2] if felt else None


def judge(path):
    parts, rules, held, bought = read(path)
    m = fits.Machine(parts, "housing", held["joined"])
    own = {}
    for n in parts:
        own |= fits.allowances(n, m.skins[n], rules[n])
    room, _, bad = report(m, own)
    out = {"scene": path.name, "touch_points": len(m.found), "fits": len({tuple(sorted(((c.a, c.fa), (c.b, c.fb)))) for c in m.found}),
           "as_the_file_says": {"room_mm": round(room, 4), "goes_together": room >= 0, "short": bad}, "shops": {}}
    # rules spoiled on purpose. The check must fail each one, and name the culprit
    spoiled = {}
    for part, tag, feature in (("planet1", "Axis", "planet: hole"), ("crank", "Axis", "crank: hole"), ("sun", "Teeth", "sun: teeth")):
        bad_rules = [replace(r, allowed=[-0.6, 0.6]) if r.id == tag and r.allowed else replace(r, zone=0.6) if r.id == tag else r for r in rules[part]]
        worse = own | fits.allowances(part, m.skins[part], bad_rules)
        room, _, bad = report(m, worse)
        named = [f"{b['part']}: {b['feature']}" for r in bad if r["room_mm"] < 0 for b in r["between"]]
        spoiled[f"{part}, rule {tag} twice as loose"] = room < 0 and any(n.startswith(feature) for n in named)
    out["spoiled_rules_caught"] = spoiled
    global _ask
    _ask = m, own, bought, held["glued"]
    with get_context("fork").Pool(4) as pool:
        out["shops"] = dict(zip(SHOPS, pool.map(_shop, SHOPS, chunksize=1)))
    return m, own, bought, out


_ask = None


def _shop(shop):
    m, own, bought, glued = _ask
    a = for_shop(m, own, bought, shop)
    room, _, bad = report(m, a)
    play = m.play({k: v[1] for k, v in a.items()}, "sun", ["drum"], glued)
    good, usual = spread(m, a, glued)
    say = lambda v: None if v is None else "nothing stops it" if v == math.inf else round(v, 2)
    return {"promise_mm": SHOPS[shop][0], "room_mm": round(room, 4), "goes_together": room >= 0, "short": bad, "sets_that_fit": good,
            "crank_play_deg": {"usual": say(usual), "worst": say(play)}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--first", action="store_true")
    ap.add_argument("--truck", default="x3d-truck")
    a = ap.parse_args()
    if a.first:
        import gearbox
        gearbox.NOW, gearbox.GLUED = FIRST, ()
        shapes, made, recipes = gearbox.all_parts(a.truck, FIRST)
        path = HERE / ".work" / "gearbox-first.x3d"
        path.parent.mkdir(exist_ok=True)
        exact.save(gearbox.build_scene(shapes, made, recipes)[0], path)
    else:
        path = HERE / "scenes" / "gearbox.x3d"
    m, own, bought, out = judge(path)
    if a.first:
        fix = m.mend({k: v[0] for k, v in own.items()}, RUNNING, price(bought))
        out["cut_back_mm"] = {k: round(v, 4) for k, v in fix.items()}
    (HERE / "results" / ("fits-first.json" if a.first else "fits.json")).write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))
    return 0 if out["as_the_file_says"]["goes_together"] else 1


if __name__ == "__main__":
    sys.exit(main())
