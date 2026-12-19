#!/usr/bin/env python3
"""Build the Drillfield Tower revisions twice, check them against their ledger, then plant faults that must fail.

  python3 test_revisions.py [OUT_JSON]     exit 0 only when every row holds and every plant is caught

Checks raise instead of using assert, so the run means the same under python -O.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

import ifcopenshell
import ifcopenshell.guid
import ifcopenshell.validate

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ifc_rev_diff as D  # noqa: E402
import synth_tower as S  # noqa: E402


class Fail(Exception):
    pass


def need(cond, msg):
    if not cond:
        raise Fail(msg)


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def rehash(d: Path, rev: str | None = None):
    """Make the ledger's hashes and chain agree with the files again, so a plant isolates one fault."""
    led = json.loads((d / "ledger.json").read_text())
    prev = None
    for r in led["revisions"]:
        r["sha256"] = sha(d / r["file"])
        r["prev"] = prev
        prev = r["sha256"]
    (d / "ledger.json").write_text(json.dumps(led, indent=1))


def edit_ifc(path: Path, fn):
    f = ifcopenshell.open(str(path))
    fn(f)
    f.write(str(path))


def by_tag(f, tag):
    return next(e for e in f.by_type("IfcElement") if e.Tag == tag)


def edit_ledger(d: Path, fn):
    led = json.loads((d / "ledger.json").read_text())
    fn(led)
    (d / "ledger.json").write_text(json.dumps(led, indent=1))


def rev(led, name):
    return next(r for r in led["revisions"] if r["revision"] == name)


# Each plant: (name, the code it must raise, what it does to a fresh copy of the revisions).
def p_silent_reshape(d):
    edit_ifc(d / "r03.ifc", lambda f: setattr(
        by_tag(f, "column/L04/C1-A").Representation.Representations[0].Items[0].SweptArea, "XDim", 0.65))
    rehash(d)


def p_silent_move(d):
    def fn(f):
        pt = by_tag(f, "slab/L07").ObjectPlacement.RelativePlacement.Location
        c = list(pt.Coordinates)
        pt.Coordinates = (c[0], c[1], c[2] + 0.002)
    edit_ifc(d / "r04.ifc", fn)
    rehash(d)


def p_silent_property(d):
    def fn(f):
        el = by_tag(f, "core/L05/N")
        for rel in el.IsDefinedBy:
            ps = rel.RelatingPropertyDefinition
            if ps.Name == "Pset_WallCommon":
                for p in ps.HasProperties:
                    if p.Name == "FireRating":
                        p.NominalValue = f.createIfcLabel("1h")
    edit_ifc(d / "r03.ifc", fn)
    rehash(d)


def p_phantom(d):
    g = S.gid("window/L06/N03")
    edit_ledger(d, lambda led: rev(led, "r03")["changes"].append(
        {"key": "window/L06/N03", "guid": g, "kind": "moved", "delta": [0.0, 0.01, 0.0]}))


def p_delta(d):
    def fn(led):
        for c in rev(led, "r05")["changes"]:
            if c["kind"] == "moved" and c["key"] == "column/L01/C2-B":
                c["delta"] = [0.017, 0.0, 0.0]
    edit_ledger(d, fn)


def p_churn(d):
    """A window's GlobalId regenerated in r06, and the ledger 'honestly' lists the add and the remove."""
    old = S.gid("window/L09/S02")
    new = ifcopenshell.guid.compress("0" * 31 + "1")
    edit_ifc(d / "r06.ifc", lambda f: setattr(by_tag(f, "window/L09/S02"), "GlobalId", new))
    rehash(d)
    edit_ledger(d, lambda led: rev(led, "r06")["changes"].extend([
        {"key": "window/L09/S02", "guid": old, "kind": "removed"},
        {"key": "window/L09/S02", "guid": new, "kind": "added"}]))


def p_hash(d):
    p = d / "r02.ifc"
    p.write_bytes(p.read_bytes().replace(b"Structural RFI", b"Structural RFJ", 1))


def p_chain(d):
    edit_ledger(d, lambda led: rev(led, "r04").update(prev="0" * 64))


PLANTS = [
    ("silent reshape (column L04/C1-A 600 -> 650 mm in r03)", "UNLOGGED_CHANGE", p_silent_reshape),
    ("silent 2 mm move (slab L07 in r04)", "UNLOGGED_CHANGE", p_silent_move),
    ("silent property (core wall FireRating in r03)", "UNLOGGED_CHANGE", p_silent_property),
    ("phantom ledger entry (window moved, r03)", "PHANTOM_CHANGE", p_phantom),
    ("survey delta logged 5 mm wrong (r05)", "DELTA_MISMATCH", p_delta),
    ("GlobalId regenerated, add and remove logged (r06)", "IDENTITY_CHURN", p_churn),
    ("file edited after the ledger (r02)", "LEDGER_HASH", p_hash),
    ("chain link broken (r04 prev)", "LEDGER_CHAIN", p_chain),
]


def main(out: Path | None) -> int:
    t0 = time.perf_counter()
    rows, plants = [], []
    with tempfile.TemporaryDirectory() as td:
        a, b = Path(td) / "a", Path(td) / "b"
        for d in (a, b):
            import contextlib
            import io
            with contextlib.redirect_stdout(io.StringIO()):
                S.main(d)
        ha = {p.name: sha(p) for p in sorted(a.glob("*.ifc"))}
        hb = {p.name: sha(p) for p in sorted(b.glob("*.ifc"))}
        need(ha == hb, "two builds differ")
        rows.append({"row": "two builds are byte-identical", "files": len(ha), "ok": True})

        issues = {}
        for p in sorted(a.glob("*.ifc")):
            lg = ifcopenshell.validate.json_logger()
            ifcopenshell.validate.validate(ifcopenshell.open(str(p)), lg, express_rules=True)
            issues[p.name] = len(lg.statements)
        need(not any(issues.values()), f"validation statements: {issues}")
        rows.append({"row": "ifcopenshell.validate with EXPRESS rules, every revision", "statements": issues, "ok": True})

        res = D.check(a)
        need(res["ok"], f"clean check failed: {res['codes']} {res['failures'][:3]}")
        rows.append({"row": "ledger matches the files, both ways", "revisions": res["revisions"], "ok": True})

        guids = [set(D.snapshot(a / f"r0{i}.ifc")) for i in range(7)]
        kept = len(guids[0] & guids[6])
        need(kept > 0, "no GlobalId survived")
        rows.append({"row": "GlobalIds of r00 still present in r06", "kept": kept, "of": len(guids[0]), "ok": True})

        for name, code, fn in PLANTS:
            d = Path(td) / f"plant{len(plants)}"
            shutil.copytree(a, d)
            fn(d)
            r = D.check(d)
            caught = code in r["codes"]
            plants.append({"plant": name, "expect": code, "got": r["codes"], "caught": caught,
                           "only": r["codes"] == [code]})
    missed = [p for p in plants if not p["caught"]]
    rec = {"schema": "x3d.loom.ifc-revisions-test/1", "ifcopenshell": ifcopenshell.version,
           "seconds": round(time.perf_counter() - t0, 1), "rows": rows, "plants": plants,
           "ok": not missed, "caught": f"{len(plants) - len(missed)}/{len(plants)}"}
    if out:
        out.write_text(json.dumps(rec, indent=1) + "\n")
    for r in rows:
        print("ok ", r["row"])
    for p in plants:
        print("caught" if p["caught"] else "MISSED", p["plant"], "->", p["got"])
    return 0 if not missed else 1


if __name__ == "__main__":
    try:
        sys.exit(main(Path(sys.argv[1]) if len(sys.argv) > 1 else None))
    except Fail as e:
        print("FAIL:", e)
        sys.exit(1)
