"""Differential check: loomkit.losstable.evaluate against x3d-blender-io's own source/receipt.py on the same owners.

    python3 -I loss-tables/tools/cross_check_blender_receipt.py BLENDER_IO_CHECKOUT [--owners 2000] [--seed 7]

Builds random owners for every row group (values drawn around each rule's neutral and limit, sibling properties for
`when`, the custom flag for `unless_custom` half the time), runs both evaluators, and requires the same entries
(kind, row, datablock, value) in any order. Exit 1 on the first disagreement. A planted fault (one rule's neutral
nudged) must make it disagree, or the check proves nothing.
"""
from __future__ import annotations

import argparse
import copy
import json
import random
import sys
from pathlib import Path

LOOM = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(LOOM / "kit"))
from loomkit import losstable as lt  # noqa: E402


def owners_for(table: dict, rng: random.Random, n: int) -> list[dict]:
    groups: dict[str, list[dict]] = {}
    for r in table["rows"]:
        groups.setdefault(r["id"].split(":", 1)[0], []).append(r)
    out = []
    for i in range(n):
        g = rng.choice(sorted(groups))
        values, custom = {}, {}
        for r in groups[g]:
            rule = r.get("receipt") or {}
            neutral, limit = rule.get("neutral"), rule.get("value")
            pick = rng.random()
            if isinstance(neutral, list):
                v = list(neutral) if pick < 0.5 else [x + rng.choice([0, 0.25, -0.5]) for x in neutral]
            elif isinstance(neutral, (int, float)) and not isinstance(neutral, bool):
                v = neutral if pick < 0.4 else neutral + rng.choice([1e-7, 0.5, -2.0, 3])
            elif isinstance(neutral, (bool, str)):
                v = neutral if pick < 0.5 else ("OTHER" if isinstance(neutral, str) else not neutral)
            elif limit is not None:
                v = float(limit) + rng.choice([-1.0, 0.0, 1e-12, 0.5])
            else:
                v = rng.choice([0.0, 1.0, "linked", "PANO", "PERSP", None])
            if pick > 0.95:
                v = "linked"
            values[r["id"]] = v
            w = rule.get("when")
            if w:
                values[f"{g}:{w['prop']}"] = rng.choice(list(w.get("in", [])) + ["NOT_IN_LIST"])
            if rule.get("unless_custom") and rng.random() < 0.5:
                custom[rule["unless_custom"]] = 1.0
        out.append({"group": g, "locus": {"datablock": f"{g}.{i:04d}"}, "values": values, "custom": custom})
    return out


def theirs(receipt, btable: dict, owners: list[dict]) -> set:
    objs = []
    for o in owners:
        vals, cust = o["values"], o["custom"]
        objs.append(receipt.Owner(group=o["group"], datablock=o["locus"]["datablock"],
                                  get=lambda name, v=vals, g=o["group"]: v.get(f"{g}:{name}", v.get(name)),
                                  custom=lambda name, c=cust: c.get(name)))
    return {(e.kind, e.row, e.datablock, json.dumps(receipt._plain(e.value))) for e in receipt.evaluate(btable, objs, "5.3.0")}


def ours(table: dict, owners: list[dict]) -> set:
    return {(e["kind"], e["row"], e["locus"]["datablock"], json.dumps(_plain(e["value"]))) for e in lt.evaluate(table, owners)}


def _plain(v):
    if isinstance(v, float):
        return round(v, 6)
    if isinstance(v, list):
        return [_plain(x) for x in v]
    return v


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("root"); ap.add_argument("--owners", type=int, default=2000); ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    sys.path.insert(0, str(Path(a.root) / "source"))
    import receipt  # x3d-blender-io/source/receipt.py
    btable = receipt.load_table()
    table = json.loads((LOOM / "loss-tables" / "blender.loss.json").read_text())
    owners = owners_for(table, random.Random(a.seed), a.owners)
    t, o = theirs(receipt, btable, owners), ours(table, owners)
    planted = copy.deepcopy(table)
    row = next(r for r in planted["rows"] if (r.get("receipt") or {}).get("kind") == "neq"
               and isinstance(r["receipt"].get("neutral"), (int, float)) and not isinstance(r["receipt"]["neutral"], bool))
    row["receipt"]["neutral"] += 0.5
    p = ours(planted, owners)
    res = {"owners": len(owners), "entries_theirs": len(t), "entries_ours": len(o), "agree": t == o,
           "only_theirs": sorted(t - o)[:5], "only_ours": sorted(o - t)[:5],
           "plant": {"row": row["id"], "caught": p != t}}
    print(json.dumps(res, indent=1))
    return 0 if (t == o and p != t) else 1


if __name__ == "__main__":
    sys.exit(main())
