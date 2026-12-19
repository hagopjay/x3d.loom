#!/usr/bin/env python3
"""What changed between two IFC files, by GlobalId, and whether a revision ledger says the same.

  python3 ifc_rev_diff.py diff A.ifc B.ifc            changes as JSON
  python3 ifc_rev_diff.py check REVISIONS_DIR         every revision in ledger.json against its files

Reads only the IFC files. For every IfcElement and IfcSpace it compares:
  placement  world origin of the ObjectPlacement chain                       -> moved (with the delta)
  body       IfcExtrudedAreaSolid of a rectangle: XDim, YDim, Depth; any     -> reshaped
             other body: sha256 of its triangulated vertices (local frame)
  type       the IfcRelDefinesByType type's Name                             -> retyped
  material   the associated material's Name                                  -> material
  psets      every property set value (ids left out)                         -> property
  name       Name                                                            -> renamed
plus added and removed. Lengths are in metres (the file's unit scale), with a 1e-6 m tolerance.

`check` fails with a code when the ledger and the files disagree:
  LEDGER_HASH       a file's sha256 is not the one the ledger records
  LEDGER_CHAIN      a revision's prev is not the sha256 of the revision before it
  UNLOGGED_CHANGE   the files show a change the ledger does not list
  PHANTOM_CHANGE    the ledger lists a change the files do not show
  DELTA_MISMATCH    a logged move's delta differs from the measured one
  IDENTITY_CHURN    an element was removed and one of the same class, name and place added: its GlobalId was
                    regenerated, which breaks every link to it (issues, schedules, sensors). Reported even when
                    the ledger lists the add and the remove.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import ifcopenshell
import ifcopenshell.util.element as ue
import ifcopenshell.util.placement as up
import ifcopenshell.util.unit as uu

TOL = 1e-6


def _body(el, scale):
    rep = el.Representation
    if not rep:
        return None
    for r in rep.Representations:
        if r.RepresentationIdentifier != "Body":
            continue
        for it in r.Items:
            if it.is_a("IfcExtrudedAreaSolid") and it.SweptArea.is_a("IfcRectangleProfileDef"):
                return ("rect", round(it.SweptArea.XDim * scale, 6), round(it.SweptArea.YDim * scale, 6),
                        round(it.Depth * scale, 6))
    import ifcopenshell.geom
    st = ifcopenshell.geom.settings()
    try:
        sh = ifcopenshell.geom.create_shape(st, el)
    except Exception:  # noqa: BLE001 - a body the kernel cannot mesh still has an identity
        return ("unmeshable", el.Representation.id())
    v = sh.geometry.verts
    return ("mesh", hashlib.sha256(json.dumps([round(x, 6) for x in v]).encode()).hexdigest())


def snapshot(path: Path) -> dict:
    """GlobalId -> the comparable facts of one product."""
    return snapshot_file(ifcopenshell.open(str(path)))


def snapshot_file(f) -> dict:
    """snapshot() of an open ifcopenshell file."""
    scale = uu.calculate_unit_scale(f)
    out = {}
    for el in list(f.by_type("IfcElement")) + list(f.by_type("IfcSpace")):
        m = up.get_local_placement(el.ObjectPlacement) if el.ObjectPlacement else None
        origin = [round(float(m[i][3]) * scale, 6) for i in range(3)] if m is not None else None
        t = ue.get_type(el)
        mat = ue.get_material(el)
        psets = ue.get_psets(el)
        for p in psets.values():
            p.pop("id", None)
        out[el.GlobalId] = {"class": el.is_a(), "name": el.Name, "origin": origin, "body": _body(el, scale),
                            "type": t.Name if t else None, "material": getattr(mat, "Name", None) if mat else None,
                            "psets": psets}
    return out


def diff(a: dict, b: dict) -> list[dict]:
    out = []
    for g in sorted(set(a) | set(b)):
        if g not in b:
            out.append({"guid": g, "kind": "removed", "class": a[g]["class"], "name": a[g]["name"]})
            continue
        if g not in a:
            out.append({"guid": g, "kind": "added", "class": b[g]["class"], "name": b[g]["name"]})
            continue
        x, y = a[g], b[g]
        if x["origin"] and y["origin"]:
            d = [round(q - p, 6) for p, q in zip(x["origin"], y["origin"])]
            if max(abs(c) for c in d) > TOL:
                out.append({"guid": g, "kind": "moved", "delta": d})
        if x["body"] != y["body"]:
            out.append({"guid": g, "kind": "reshaped", "before": x["body"], "after": y["body"]})
        for k, kind in (("type", "retyped"), ("material", "material"), ("name", "renamed")):
            if x[k] != y[k]:
                out.append({"guid": g, "kind": kind, "before": x[k], "after": y[k]})
        if x["psets"] != y["psets"]:
            keys = sorted({f"{p}.{k}" for p in set(x["psets"]) | set(y["psets"])
                           for k in set(x["psets"].get(p, {})) | set(y["psets"].get(p, {}))
                           if x["psets"].get(p, {}).get(k) != y["psets"].get(p, {}).get(k)})
            out.append({"guid": g, "kind": "property", "keys": keys})
    return out


def identity_churn(a: dict, b: dict, changes: list[dict]) -> list[dict]:
    gone = [c["guid"] for c in changes if c["kind"] == "removed"]
    new = [c["guid"] for c in changes if c["kind"] == "added"]
    sig = lambda s: (s["class"], s["name"], tuple(s["origin"] or ()))  # noqa: E731
    born = {}
    for g in new:
        born.setdefault(sig(b[g]), []).append(g)
    return [{"removed": g, "added": born[sig(a[g])]} for g in gone if sig(a[g]) in born]


def check(rev_dir: Path) -> dict:
    ledger = json.loads((rev_dir / "ledger.json").read_text())
    failures, rows, prev_sha, prev_snap = [], [], None, None
    for r in ledger["revisions"]:
        p = rev_dir / r["file"]
        sha = hashlib.sha256(p.read_bytes()).hexdigest()
        if sha != r["sha256"]:
            failures.append({"code": "LEDGER_HASH", "revision": r["revision"], "file": sha, "ledger": r["sha256"]})
        if r.get("prev") != prev_sha:
            failures.append({"code": "LEDGER_CHAIN", "revision": r["revision"], "prev": r.get("prev"), "expected": prev_sha})
        snap = snapshot(p)
        row = {"revision": r["revision"], "products": len(snap)}
        if prev_snap is not None:
            found = diff(prev_snap, snap)
            have = {(c["guid"], c["kind"]): c for c in found}
            want = {(c["guid"], c["kind"]): c for c in r.get("changes", [])}
            for k in sorted(set(have) - set(want)):
                failures.append({"code": "UNLOGGED_CHANGE", "revision": r["revision"], **have[k]})
            for k in sorted(set(want) - set(have)):
                failures.append({"code": "PHANTOM_CHANGE", "revision": r["revision"], **want[k]})
            for k in sorted(set(want) & set(have)):
                if k[1] == "moved":
                    dw, dh = want[k]["delta"], have[k]["delta"]
                    if max(abs(p - q) for p, q in zip(dw, dh)) > TOL:
                        failures.append({"code": "DELTA_MISMATCH", "revision": r["revision"], "guid": k[0],
                                         "ledger": dw, "measured": dh})
            for ch in identity_churn(prev_snap, snap, found):
                failures.append({"code": "IDENTITY_CHURN", "revision": r["revision"], **ch})
            counts = {}
            for c in found:
                counts[c["kind"]] = counts.get(c["kind"], 0) + 1
            row.update(measured=dict(sorted(counts.items())), logged=len(want), matched=len(set(want) & set(have)))
        rows.append(row)
        prev_sha, prev_snap = sha, snap
    return {"schema": "x3d.loom.ifc-revisions-check/1", "ok": not failures, "revisions": rows,
            "failures": failures, "codes": sorted({f["code"] for f in failures})}


def main(argv: list[str]) -> int:
    if len(argv) == 4 and argv[1] == "diff":
        print(json.dumps(diff(snapshot(Path(argv[2])), snapshot(Path(argv[3]))), indent=1))
        return 0
    if len(argv) == 3 and argv[1] == "check":
        res = check(Path(argv[2]))
        print(json.dumps(res, indent=1))
        return 0 if res["ok"] else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
