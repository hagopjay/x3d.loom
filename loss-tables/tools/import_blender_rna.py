"""x3d-blender-io's two mapping halves as one loom.loss-table/1 (the Blender add-on's table, Blender parts taken out).

    python3 -I loss-tables/tools/import_blender_rna.py BLENDER_IO_CHECKOUT --out loss-tables/blender.loss.json
    python3 -I loss-tables/tools/import_blender_rna.py BLENDER_IO_CHECKOUT --observed loss-tables/blender.observed.json

Rows: source/mapping/blender_rna.json, unchanged except x3d -> target, a clamped row's limit taken from its receipt
rule, and a fidelity level from the row's group (editor_only F0, object.animation F3, the rest F1: the probe's
datablocks are structure and appearance). The level is the importer's assignment, not the sweep's.
Written-field claims: every field mapping/x3d_fields.json marks export "written" is a structural claim with its X3D-half
class as the reason. That is check_parity.py --fields: a written attribute with no "written" row is UNDECLARED_WRITE.
Observed: sources = the rows the perturbation sweep recorded (grade Confirmed), targets = every attribute in the
add-on's checked-in golden exports (tests/golden/*.x3d).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

STRUCT = {"DEF", "USE", "containerField", "class", "id", "style"}


def level(row: dict) -> str:
    if row["class"] == "editor_only":
        return "F0"
    return "F3" if row["id"].startswith("object.animation") else "F1"


def convert_row(r: dict) -> dict:
    out = {"id": r["id"], "class": r["class"], "level": level(r), "reason": r["reason"], "grade": r["grade"]}
    if r.get("x3d"):
        # a dropped row may name the X3D field that would hold it: a counterpart, not a write
        out["target" if r["class"] in ("carried", "approximated", "clamped") else "counterpart"] = r["x3d"]
    if r["class"] == "clamped":
        out["limit"] = (r.get("receipt") or {}).get("value", "see reason")
    if r.get("receipt"):
        out["receipt"] = dict(r["receipt"])
        out["receipt"].setdefault("kind", "neq")
    if r.get("before"):
        out["before"] = r["before"]           # Blender-version overrides, kept for the add-on's own reader
    return out


def table(root: Path) -> dict:
    b = json.loads((root / "source/mapping/blender_rna.json").read_text())
    x = json.loads((root / "mapping/x3d_fields.json").read_text())
    rev = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    written = sorted((f"{n}.{f}", v["class"]) for n, node in x["nodes"].items() for f, v in node["fields"].items()
                     if v.get("export") == "written" and f not in STRUCT)
    written += sorted((f"{n}.{a}", "statement") for n, st in x["statements"].items() if st.get("export") == "written"
                      for a in st.get("attributes_written") or [])
    return {
        "schema": "loom.loss-table/1",
        "bridge": {"source": "Blender", "target": "X3D 4.0", "tool": "x3d-blender-io export",
                   "from": {"repo": "hagopjay/x3d-blender-io", "commit": rev,
                            "blender_rna_sha256": hashlib.sha256((root / "source/mapping/blender_rna.json").read_bytes()).hexdigest(),
                            "x3d_fields_sha256": hashlib.sha256((root / "mapping/x3d_fields.json").read_bytes()).hexdigest()}},
        "about": "Imported by loss-tables/tools/import_blender_rna.py; levels assigned by group (Likely). "
                 "Classes, grades and receipt rules are the add-on's own.",
        "rows": [convert_row(r) for r in b["rows"]],
        "patterns": [{"match": p["match"], "class": p["class"], "level": "F0" if p["class"] == "editor_only" else "F1",
                      "reason": p["reason"], "grade": p["grade"]} for p in b["patterns"]],
        "structural": [{"target": t, "reason": f"x3d_fields.json: export written, X3D-half class {c}"} for t, c in written],
        "plants": [
            {"name": "sun-strength-forgotten", "op": "drop_row", "row": "light.sun:energy", "expect": "UNMAPPED_SOURCE"},
            {"name": "clamped-row-without-target", "op": "reclass", "row": "camera:lens_unit", "to": "clamped", "expect": "ROW_TARGET"},
            {"name": "export-writes-a-new-field", "op": "unlisted_write", "field": "PhysicalMaterial.planted", "expect": "UNDECLARED_WRITE"},
        ],
    }


def observed(root: Path, t: dict) -> dict:
    tg: set[str] = set()
    files = sorted((root / "tests/golden").glob("*.x3d"))
    for f in files:
        for el in ET.parse(f).iter():
            if not isinstance(el.tag, str):
                continue
            tg.update(f"{el.tag}.{k}" for k in el.attrib if k not in STRUCT and not k.startswith("{"))
    return {"schema": "loom.loss-observed/1", "run": f"the add-on's perturbation sweep rows and {len(files)} golden exports",
            "bridge": {"source": "Blender", "target": "X3D 4.0"},
            "instrument": {"tool": "loss-tables/tools/import_blender_rna.py", "golden": [f.name for f in files]},
            "source": sorted(r["id"] for r in t["rows"] if r["grade"] == "Confirmed"),
            "target": sorted(tg), "refused": []}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--out")
    ap.add_argument("--observed")
    a = ap.parse_args()
    t = table(Path(a.root))
    if a.out:
        Path(a.out).write_text(json.dumps(t, indent=1) + "\n")
    if a.observed:
        Path(a.observed).write_text(json.dumps(observed(Path(a.root), t), indent=1) + "\n")
    print(json.dumps({"rows": len(t["rows"]), "structural": len(t["structural"])}))
