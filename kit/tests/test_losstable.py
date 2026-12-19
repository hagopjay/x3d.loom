"""Two-sided controls for loomkit.losstable, run under normal Python and `python -O`.

Positive: both shipped tables (loss-tables/urdf.loss.json, loss-tables/blender.loss.json) pass against their observed
runs, and every plant in them is caught. Negative: each defect class is rejected with its INTENDED code; any other
code is a broken test, and a defect that passes is SURVIVING_CONTROL.

  python3 -I kit/tests/test_losstable.py          # runs both modes and writes kit/tests/losstable-last-run.json
"""
from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
from pathlib import Path

KIT = Path(__file__).resolve().parents[1]
LOOM = KIT.parent
sys.path.insert(0, str(KIT))

from loomkit import cli  # noqa: E402
from loomkit import losstable as lt  # noqa: E402
from loomkit.core import GateError  # noqa: E402

TABLES = LOOM / "loss-tables"


def expect(code: str, fn) -> dict:
    try:
        fn()
    except GateError as e:
        if e.code != code:
            raise RuntimeError(f"WRONG_DIAGNOSTIC: expected {code}, got {e.code} ({e.detail[:120]})") from None
        return {"expected": code, "caught": e.code}
    raise RuntimeError(f"SURVIVING_CONTROL: {code}")


def synthetic() -> tuple[dict, dict]:
    """A four-row table and a run it covers. Synthetic, labelled so."""
    t = {"schema": lt.TABLE_SCHEMA, "bridge": {"source": "Synthetic", "target": "X3D 4.0"},
         "rows": [
             {"id": "box:size", "class": "carried", "level": "F1", "target": "Box.size", "reason": "written", "grade": "Confirmed"},
             {"id": "box:bevel", "class": "dropped", "level": "F1", "reason": "no X3D field", "grade": "Confirmed",
              "receipt": {"kind": "neq", "neutral": 0.0}},
             {"id": "box:gain", "class": "clamped", "level": "F1", "target": "Material.emissiveColor", "limit": 1.0,
              "reason": "cut at 1", "grade": "Likely", "receipt": {"kind": "gt", "value": 1.0}},
             {"id": "box:kind=torus", "class": "dropped", "level": "F1", "reason": "refused", "grade": "Confirmed", "refused": True}],
         "patterns": [{"match": ["box:show_*"], "class": "editor_only", "level": "F0", "reason": "viewport", "grade": "Confirmed"}],
         "structural": ["Shape", {"target": "meta.name", "reason": "file head"}]}
    o = {"source": ["box:size", "box:bevel", "box:gain", "box:show_wire", "box:kind=torus"],
         "target": ["Box.size", "Material.emissiveColor", "Shape", "meta.name"], "refused": ["box:kind=torus"]}
    return t, o


def mutate(fn):
    t, o = synthetic()
    fn(t, o)
    return lambda: (lt.check_table(t), lt.coverage(t, o))


def table_controls() -> list[dict]:
    rows = []
    t, o = synthetic()
    m = lt.gate(t, o)
    if m["coverage"]["sources"] != 5 or len(m["plants"]) != 3:
        raise RuntimeError(f"POSITIVE_CONTROL: {m['coverage']}")
    rows.append({"case": "synthetic table covers its run, default plants caught", "result": "pass"})
    cases = [
        ("wrong schema", "TABLE_SCHEMA", lambda t, o: t.update(schema="loom.loss-table/0")),
        ("no bridge", "TABLE_BRIDGE", lambda t, o: t.update(bridge={})),
        ("duplicate row", "ROW_DUPLICATE", lambda t, o: t["rows"].append(copy.deepcopy(t["rows"][0]))),
        ("class outside the five", "ROW_CLASS", lambda t, o: t["rows"][0].update({"class": "lost"})),
        ("grade outside C/L/S", "ROW_GRADE", lambda t, o: t["rows"][0].update(grade="Certain")),
        ("level outside F0-F6", "ROW_LEVEL", lambda t, o: t["rows"][0].update(level="F7")),
        ("carried without target", "ROW_TARGET", lambda t, o: t["rows"][0].pop("target")),
        ("dropped with a target", "ROW_TARGET", lambda t, o: t["rows"][1].update(target="Box.bevel")),
        ("clamped without limit", "ROW_LIMIT", lambda t, o: t["rows"][2].pop("limit")),
        ("refused but carried", "ROW_REFUSED", lambda t, o: t["rows"][0].update(refused=True)),
        ("receipt rule on a carried row", "ROW_RULE", lambda t, o: t["rows"][0].update(receipt={"kind": "always"})),
        ("pattern that claims a write", "PATTERN_CLASS", lambda t, o: t["patterns"][0].update({"class": "carried"})),
        ("structural entry with no reason", "STRUCTURAL_ENTRY", lambda t, o: t["structural"].append({"target": "X"})),
        ("met property with no row", "UNMAPPED_SOURCE", lambda t, o: o["source"].append("box:roundness")),
        ("written field with no row", "UNDECLARED_WRITE", lambda t, o: o["target"].append("Box.solid")),
        ("refusal row met but not refused", "REFUSAL_NOT_SEEN", lambda t, o: o.update(refused=[])),
    ]
    for name, code, fn in cases:
        rows.append({"case": name, **expect(code, mutate(fn))})
    t, o = synthetic()
    t["plants"] = [{"name": "mislabelled", "op": "drop_row", "row": "box:size", "expect": "UNDECLARED_WRITE"}]
    rows.append({"case": "plant with the wrong expected code", **expect("SURVIVING_CONTROL", lambda: lt.run_plants(t, o))})
    t, o = synthetic()
    t["plants"] = [{"name": "harmless", "op": "unlisted_write", "field": "Shape", "expect": "UNDECLARED_WRITE"}]
    rows.append({"case": "plant the gate cannot see (structural field)", **expect("SURVIVING_CONTROL", lambda: lt.run_plants(t, o))})
    return rows


def receipt_controls() -> list[dict]:
    rows = []
    t, _ = synthetic()
    owners = [{"locus": {"datablock": "Cube"}, "values": {"box:bevel": 0.2, "box:gain": 3.0}},
              {"locus": {"datablock": "Plain"}, "values": {"box:bevel": 0.0, "box:gain": 0.5}}]
    entries = lt.evaluate(t, owners)
    if [(e["row"], e["locus"]["datablock"]) for e in entries] != [("box:bevel", "Cube"), ("box:gain", "Cube")]:
        raise RuntimeError(f"POSITIVE_CONTROL: {entries}")
    r1 = lt.receipt(t, entries, subject={"file": "a.x3d"})
    r2 = lt.receipt(t, lt.evaluate(t, owners), subject={"file": "a.x3d"}, prev=r1["sha256"])
    lt.verify_receipt(r1, t); lt.verify_receipt(r2, t)
    if r1["totals"] != {"dropped": 1, "approximated": 0, "clamped": 1} or r2["prev"] != r1["sha256"]:
        raise RuntimeError("RECEIPT_POSITIVE")
    if lt.head_line(t, entries) != lt.head_line(t, lt.evaluate(t, list(owners))):
        raise RuntimeError("HEAD_LINE_NOT_DETERMINISTIC")
    rows.append({"case": "two owners: one bevel dropped, one gain clamped; chained; head line deterministic", "result": "pass"})
    bad = copy.deepcopy(r1); bad["entries"].pop()
    rows.append({"case": "entry removed after writing", **expect("RECEIPT_TAMPERED", lambda: lt.verify_receipt(bad, t))})
    bad = copy.deepcopy(r1); bad["totals"]["dropped"] = 0; bad["sha256"] = lt.sha256({k: v for k, v in bad.items() if k != "sha256"})
    rows.append({"case": "totals rewritten and rehashed", **expect("RECEIPT_TOTALS", lambda: lt.verify_receipt(bad, t))})
    t2 = copy.deepcopy(t); t2["rows"][1]["reason"] = "changed"
    rows.append({"case": "table changed since the receipt", **expect("RECEIPT_TABLE_DRIFT", lambda: lt.verify_receipt(r1, t2))})
    t3 = copy.deepcopy(t)
    t3["rows"][1]["receipt"] = {"kind": "always", "unless_custom": "kept", "when": {"prop": "mode", "in": ["A"]}}
    e3 = lt.evaluate(t3, [{"locus": {}, "values": {"box:bevel": 0, "box:mode": "A"}},
                          {"locus": {}, "values": {"box:bevel": 0, "box:mode": "B"}},
                          {"locus": {}, "values": {"box:bevel": 0, "box:mode": "A"}, "custom": {"kept": 1}}])
    if len(e3) != 1:
        raise RuntimeError(f"WHEN_UNLESS: {len(e3)} entries, expected 1")
    rows.append({"case": "when limits to mode A; unless_custom skips a kept value", "result": "1 of 3"})
    return rows


def shipped_controls() -> list[dict]:
    rows = []
    for name in ("urdf", "blender"):
        t = lt.load(TABLES / f"{name}.loss.json")
        o = json.loads((TABLES / f"{name}.observed.json").read_text())
        m = lt.gate(t, o)
        rows.append({"case": f"{name} table against its observed run", "result": "pass", "rows": m["rows"],
                     "sources": m["coverage"]["sources"], "targets": m["coverage"]["targets"],
                     "plants_caught": len(m["plants"]), "levels": sorted(m["matrix"])})
    for f in sorted((TABLES / "receipts").glob("*.receipt.json")):
        lt.verify_receipt(json.loads(f.read_text()), lt.load(TABLES / "urdf.loss.json"))
        rows.append({"case": f"receipt {f.name} intact against the current table", "result": "pass"})
    return rows


def cli_controls() -> list[dict]:
    rows = []
    with tempfile.TemporaryDirectory(prefix="loomkit-loss-") as d:
        root, ev = Path(d) / "cand", Path(d) / "evidence"
        root.mkdir()
        t, o = synthetic()
        (root / "t.json").write_text(json.dumps(t)); (root / "o.json").write_text(json.dumps(o))
        ok = cli.main(["losstable", str(root), "--evidence", str(ev), "--table", "t.json", "--observed", "o.json"])
        rec = json.loads((ev / "loss-table.json").read_text())
        o["target"].append("Box.solid"); (root / "o.json").write_text(json.dumps(o))
        bad = cli.main(["losstable", str(root), "--evidence", str(ev), "--table", "t.json", "--observed", "o.json", "--name", "loss-2"])
        if (ok, bad, rec["status"], rec["grade"]) != (0, 1, "pass", "C") or (ev / "loss-2.json").exists():
            raise RuntimeError(f"LOSSTABLE_CLI: {(ok, bad, rec['status'])}")
        rows.append({"case": "cli: covered run writes a pass witness (exit 0); an unclaimed write is rejected (exit 1), no record",
                     "result": "0, 1", "caught": "UNDECLARED_WRITE"})
    return rows


def run_all() -> dict:
    return {"table": table_controls(), "receipt": receipt_controls(), "shipped": shipped_controls(),
            "cli": cli_controls(), "optimized": bool(sys.flags.optimize)}


if __name__ == "__main__":
    if "--child" in sys.argv:
        import contextlib, io
        with contextlib.redirect_stdout(io.StringIO()):
            res = run_all()
        print(json.dumps(res))
        sys.exit(0)
    report = {"schema": "loomkit.self-test/1", "scope": "loss tables: synthetic fixtures plus the two shipped tables", "modes": []}
    for flags in ([], ["-O"]):
        p = subprocess.run([sys.executable, "-I", *flags, __file__, "--child"], capture_output=True, text=True)
        if p.returncode != 0:
            print(p.stdout, p.stderr, file=sys.stderr)
            sys.exit(1)
        res = json.loads(p.stdout)
        caught = sum(1 for k in ("table", "receipt", "cli") for row in res[k] if "caught" in row)
        report["modes"].append({"optimized": res["optimized"], "negative_controls_caught": caught, "detail": res})
    (KIT / "tests/losstable-last-run.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    for m in report["modes"]:
        shipped = "; ".join(f"{r['case']}: {r.get('plants_caught', '-')} plants" for r in m["detail"]["shipped"] if "plants_caught" in r)
        print(f"optimized={m['optimized']}: {m['negative_controls_caught']} negative controls caught with the intended code; {shipped}")
