"""A loom.loss-receipt/1 for one URDF -> X3D conversion: what urdf2x3d.py left out, per link, from urdf.loss.json.

    python3 -I loss-tables/tools/urdf_receipt.py ROBOT.urdf --out ROBOT.receipt.json [--prev PREV.receipt.json]

One owner per link: its collision primitives, visual meshes and mass (the rows with receipt rules). The head line is
what a converter would write as <meta name="loom.loss-receipt" content="...">.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

LOOM = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(LOOM / "kit"))
from loomkit import losstable as lt  # noqa: E402


def owners(urdf: Path) -> list[dict]:
    out = []
    for link in ET.parse(urdf).getroot().iter("link"):
        values = {}
        boxes = [b.get("size") for b in link.findall("collision/geometry/box")]
        if boxes:
            values["link/collision/geometry/box@size"] = boxes
        vis = [m.get("filename") for m in link.findall("visual/geometry/mesh")]
        if vis:
            values["link/visual/geometry/mesh@filename"] = vis
        mass = link.find("inertial/mass")
        if mass is not None:
            values["link/inertial/mass@value"] = float(mass.get("value"))
        out.append({"locus": {"link": link.get("name"), "node": f"Transform DEF={link.get('name')}"}, "values": values})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("urdf"); ap.add_argument("--out", required=True); ap.add_argument("--prev")
    a = ap.parse_args()
    table = lt.load(LOOM / "loss-tables" / "urdf.loss.json")
    u = Path(a.urdf)
    entries = lt.evaluate(table, owners(u))
    prev = json.loads(Path(a.prev).read_text())["sha256"] if a.prev else None
    rec = lt.receipt(table, entries, subject={"urdf": u.name, "sha256": hashlib.sha256(u.read_bytes()).hexdigest()}, prev=prev)
    lt.verify_receipt(rec, table)
    Path(a.out).write_text(json.dumps(rec, indent=1) + "\n")
    print(lt.head_line(table, entries))


if __name__ == "__main__":
    main()
