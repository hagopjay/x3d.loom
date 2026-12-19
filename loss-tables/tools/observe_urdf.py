"""Observe the URDF bridge on real robots: every URDF property it met, every X3D field it wrote, every refusal.

    python3 -I loss-tables/tools/observe_urdf.py --mesh-root DIR --out loss-tables/urdf.observed.json URDF...

Source ids are element paths under <robot> with the attribute after @ (``joint/limit@effort``), and joint types as
``joint@type=planar``. Target ids are ``Node.field`` for what urdf2x3d.py writes, ``Metadata:<set>/<name>`` for its
typed Metadata, ``meta:<name>`` for head lines. Refusals are observed by converting planted copies of the first robot
(a planar joint, a floating joint, a non-STL collision mesh, a second root link) and requiring the converter to stop.
Standard library only; imports the bridge from x3d.physics/urdf-bridge.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

LOOM = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(LOOM / "x3d.physics" / "urdf-bridge"))
import urdf2x3d  # noqa: E402

STRUCT_ATTRS = {"DEF", "USE", "containerField"}
XSI = "{http://www.w3.org/2001/XMLSchema-instance}"


def sources(urdf: Path) -> set[str]:
    out: set[str] = set()

    def walk(el, path):
        for k, v in el.attrib.items():
            out.add(f"{path}@{k}")
            if path == "joint" and k == "type":
                out.add(f"joint@type={v}")
        if not el.attrib and not len(el):
            out.add(path)
        for c in el:
            walk(c, f"{path}/{c.tag}")

    for child in ET.parse(urdf).getroot():
        walk(child, child.tag)
    return out


def targets(x3d: Path) -> set[str]:
    out: set[str] = set()
    for el in ET.parse(x3d).iter():
        if el.tag == "MetadataSet":
            out.add(f"MetadataSet:{el.get('name')}")
            for c in el:
                if c.tag.startswith("Metadata"):
                    out.add(f"Metadata:{el.get('name')}/{c.get('name')}")
            continue
        if el.tag.startswith("Metadata"):
            continue                                      # counted under its set above
        if el.tag == "meta":
            out.add(f"meta:{el.get('name')}")
            continue
        attrs = [k for k in el.attrib if k not in STRUCT_ATTRS and not k.startswith(XSI)]
        out.update(f"{el.tag}.{k}" for k in attrs)
        if not attrs:
            out.add(el.tag)
    return out


def refuses(tree: ET.ElementTree, mesh_root: Path, tmp: Path, name: str) -> bool:
    u = tmp / f"{name}.urdf"
    tree.write(u)
    try:
        urdf2x3d.convert(u, tmp / f"{name}.x3d", mesh_root)
    except SystemExit as e:
        return "refused" in str(e)
    return False


def planted_refusals(urdf: Path, mesh_root: Path) -> dict[str, bool]:
    base = ET.parse(urdf)
    res = {}
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        for jt in ("planar", "floating"):
            t = copy.deepcopy(base)
            j = next(j for j in t.getroot().iter("joint") if j.get("type") in ("revolute", "continuous"))
            j.set("type", jt)
            res[f"joint@type={jt}"] = refuses(t, mesh_root, tmp, jt)
        t = copy.deepcopy(base)
        m = next(m for m in t.getroot().iter("mesh") if m.get("filename", "").endswith(".stl"))
        stl = urdf2x3d.resolve(m.get("filename"), mesh_root, urdf.parent)
        dae = tmp / (stl.stem + ".dae"); dae.write_bytes(stl.read_bytes())
        m.set("filename", str(dae))
        res["link/collision/geometry/mesh@filename=non-stl"] = refuses(t, mesh_root, tmp, "nonstl")
        t = copy.deepcopy(base)
        ET.SubElement(t.getroot(), "link", {"name": "planted_second_root"})
        res["robot/link=second-root"] = refuses(t, mesh_root, tmp, "tworoots")
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("urdf", nargs="+")
    ap.add_argument("--mesh-root", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    mesh_root = Path(a.mesh_root)
    src: set[str] = set(); tgt: set[str] = set(); robots = []
    with tempfile.TemporaryDirectory() as d:
        for u in map(Path, a.urdf):
            out = Path(d) / (u.stem + ".x3d")
            stats = urdf2x3d.convert(u, out, mesh_root)
            src |= sources(u); tgt |= targets(out)
            robots.append({"urdf": u.name, "sha256": hashlib.sha256(u.read_bytes()).hexdigest(),
                           "x3d_sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
                           "links": stats["links"], "joints": stats["joints"], "triangles": stats["triangles"]})
    planted = planted_refusals(Path(a.urdf[0]), mesh_root)
    src |= set(planted)
    doc = {"schema": "loom.loss-observed/1", "run": "urdf2x3d.py on " + ", ".join(r["urdf"] for r in robots),
           "bridge": {"source": "URDF", "target": "X3D 4.0"},
           "instrument": {"tool": "loss-tables/tools/observe_urdf.py",
                          "bridge_sha256": hashlib.sha256(Path(urdf2x3d.__file__).read_bytes()).hexdigest()},
           "robots": robots, "source": sorted(src), "target": sorted(tgt),
           "refused": sorted(k for k, v in planted.items() if v), "planted_refusals": planted}
    Path(a.out).write_text(json.dumps(doc, indent=1) + "\n")
    print(json.dumps({"sources": len(src), "targets": len(tgt), "refused": doc["refused"]}))


if __name__ == "__main__":
    main()
