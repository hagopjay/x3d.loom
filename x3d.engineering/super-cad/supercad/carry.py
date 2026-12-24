"""Take edits made somewhere else (Blender, a web page, an agent) back into an exact X3D file without touching a curve.

An edit list says what changed, part by part: where it stands, how it looks, or which slider of its recipe moved. The exact
faces are never sent through the other program, so it cannot hurt them. Anything that would change a machine part behind the
kernel's back (stretching it, pulling its triangles) is refused and written down.

    python -m supercad.carry exact.x3d edits.json out.x3d"""
from __future__ import annotations

import copy
import hashlib
import json
import pathlib
import re
import sys
import xml.etree.ElementTree as ET
from dataclasses import replace

from . import weigh

LOOK = ("baseColor", "metallic", "roughness", "transparency", "emissiveColor")


def _nums(v):
    return " ".join(repr(round(float(x), 7)) for x in v) if isinstance(v, (list, tuple)) else repr(round(float(v), 7))


def fingerprint(part) -> str:
    """Of the shape alone: control points, weights, knots and boundaries. Not of its place or paint."""
    h = hashlib.sha256()
    for s in part.iter("NurbsTrimmedSurface"):
        for e in s.iter():
            h.update(json.dumps([e.tag, sorted(e.attrib.items())]).encode())
    return h.hexdigest()


def _said(part, name):
    return next((m.get("value") for m in part.findall("./MetadataSet/*") if m.get("name") == name), None)


def rehang(rules, old, new, name):
    """Tolerance rules onto a part that was cut again, whose faces have new numbers. A rule follows its face when the new
    part has one on the same plane or round the same axis, facing the same way. Returns (rules, those that lost their face)."""
    from . import exact
    from .tolerance import WHOLE

    def facing(shape):
        rows = []
        for f in exact.explore(shape, exact.TopAbs_FACE):
            kind, n = exact.face_facts(exact.as_face(f))
            n = [float(x) for x in n]
            back = bool(n) and (f.Orientation() == exact.TopAbs_REVERSED) != bool(n[9])
            if kind == "plane" and back:                   # a plane has one outward side, however it was written down
                n[3:6], back = [-x for x in n[3:6]], False
            rows.append((kind, n, back))
        return rows

    def same(a, b):
        """How far apart two faces are in size, or None when they are not the same feature."""
        (k, p, s), (q, r, t) = a, b
        if k != q or s != t or k not in ("plane", "cylinder"):
            return None
        along = sum(x * y for x, y in zip(p[3:6], r[3:6]))
        gap = [x - y for x, y in zip(p[:3], r[:3])]
        if k == "plane":
            return 0.0 if along > 1 - 1e-9 and abs(sum(x * y for x, y in zip(gap, p[3:6]))) < 1e-6 else None
        off = [x - sum(u * v for u, v in zip(gap, p[3:6])) * y for x, y in zip(gap, p[3:6])]
        return abs(p[10] - r[10]) if abs(along) > 1 - 1e-9 and max(map(abs, off)) < 1e-6 else None

    was, now = facing(old), facing(new)

    def follow(faces):
        out = []
        for f in faces:
            if f == WHOLE:
                out.append(f)
                continue
            near = {i: d for i, x in enumerate(now) if (d := same(was[int(f.rsplit("_f", 1)[1])], x)) is not None}
            if near:
                best = min(near.values())
                out += [g for i, d in near.items() if d < best + 1e-6 and (g := f"{name}_f{i}") not in out]
        return out
    kept, lost = [], []
    for r in rules:
        a, b = follow(r.faces), follow(r.otherFaces)
        if (r.faces and not a) or (r.otherFaces and not b):
            lost.append(r.id)
            continue
        if r.rule == "dimension" and r.kind.endswith("Diameter") and len(a) == 1:
            r = replace(r, nominal=round(2 * now[int(a[0].rsplit("_f", 1)[1])][1][10], 9))
        kept.append(replace(r, faces=a, otherFaces=b))
    return kept, lost


def recut(part, changes):
    """The same part from its own OpenSCAD program with some sliders moved, standing where the old one stood."""
    from . import exact, scad, tolerance                   # only here is a kernel needed
    from build123d import Pos, Solid

    lines = re.findall(r'"(?:[^"\\]|\\.)*"', _said(part, "recipe") or "")
    if not lines:
        raise ValueError("this part carries no recipe")
    text = "\n".join(json.loads(s) for s in lines) + "\n"
    known = {p["name"]: p for p in scad.customizer(text)}
    for k, v in changes.items():
        if k not in known:
            raise ValueError(f"its recipe has no slider called {k}")
        p = known[k]
        if "min" in p and not p["min"] <= v <= p["max"]:
            raise ValueError(f"{k} = {v} is outside {p['min']} to {p['max']}")
    text = scad.with_values(text, {k: type(known[k]["value"])(v) for k, v in changes.items()})
    shape, said = scad.solidify(text)
    at = Pos(*(float(v) for v in (_said(part, "recipePlacedAt") or "0 0 0").split()))
    solid = at * Solid(exact.explore(shape, exact.TopAbs_SOLID)[0])
    rules, lost = tolerance.read_rules(part), []
    if rules:
        rules, lost = rehang(rules, exact.read_part(part).shape, solid.wrapped, part.get("DEF"))
    new = exact.part_node(solid.wrapped, part.get("name"), part.get("DEF"))
    was = float(_said(part, "volume"))
    old_meta, fresh = part.find("MetadataSet"), new.find("MetadataSet")
    # keep what the scene said about the part, and take the measured facts from the new cut
    now = {m.get("name"): m for m in fresh}
    for i, m in enumerate(list(old_meta)):
        if m.get("name") in now:
            old_meta[i] = now[m.get("name")]
        elif m.get("name") == "recipe":
            m.set("value", " ".join(json.dumps(x, ensure_ascii=False) for x in text.splitlines()))
        elif m.get("name") == "massKg":
            m.set("value", repr(float(m.get("value")) * float(now["volume"].get("value")) / was))
    paint = part.find(".//Appearance")
    for f in part.findall("CADFace"):
        part.remove(f)
    for f in new.findall("CADFace"):
        shape_node = f.find("Shape")
        for a in shape_node.findall("Appearance"):
            shape_node.remove(a)
        if paint is not None:
            shape_node.insert(0, copy.deepcopy(paint))
        part.append(f)
    if rules or lost:
        for m in [m for m in old_meta if m.get("name") == "tolerances"]:
            old_meta.remove(m)
        tolerance.write_rules(part, rules)
        said["rules_that_lost_their_face"] = lost
    return said


def apply(exact_path, edits, out_path) -> dict:
    tree = ET.parse(exact_path, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))
    root = tree.getroot()
    parts = {p.get("DEF"): p for p in root.iter("CADPart") if p.get("DEF")}
    routes = [(r.get("fromNode"), r.get("toNode"), r.get("toField")) for r in root.iter("ROUTE")]
    rows, refused = {}, list(edits.get("refused", []))
    for name, e in edits["parts"].items():
        part = parts.get(name)
        if part is None:
            refused.append({"part": name, "why": "no such part in the exact file"})
            continue
        row = rows[name] = {"shape_before": fingerprint(part), "volume_before": weigh.weigh(part)["volume"], "did": []}
        if e.get("recipe"):
            try:
                said = recut(part, e["recipe"])
                row["did"].append({"recut": e["recipe"]})
                if said.get("rules_that_lost_their_face"):
                    row["rules_that_lost_their_face"] = said["rules_that_lost_their_face"]
                row["note"] = "the part's own mass is brought up to date; a RigidBody that sums several parts is not"
            except ValueError as x:
                refused.append({"part": name, "why": str(x)})
        if "translation" in e or "rotation" in e:
            for k in ("translation", "rotation"):
                if k in e:
                    was = [float(v) for v in part.get(k, "0 0 0" if k == "translation" else "0 0 1 0").split()]
                    part.set(k, _nums(e[k]))
                    row["did"].append({k: e[k]})
                    if k == "translation":                 # an animation that starts from the old place now starts here
                        for a, b, f in routes:
                            node = next((n for n in root.iter("PositionInterpolator") if n.get("DEF") == a), None)
                            if b == name and f == "set_translation" and node is not None:
                                v = [float(x) for x in node.get("keyValue").split()]
                                node.set("keyValue", _nums([x + e[k][i % 3] - was[i % 3] for i, x in enumerate(v)]))
        if e.get("look"):
            first = True
            for s in part.iter("Shape"):
                for a in s.findall("Appearance"):
                    s.remove(a)
                a = ET.Element("Appearance", {"DEF": f"Look_{name}"} if first else {"USE": f"Look_{name}"})
                if first:
                    m = ET.SubElement(a, "PhysicalMaterial")
                    for k in LOOK:
                        if k in e["look"]:
                            m.set(k, _nums(e["look"][k]))
                    first = False
                s.insert(0, a)
            row["did"].append({"look": e["look"]})
        row["shape_after"], row["volume_after"] = fingerprint(part), weigh.weigh(part)["volume"]
        row["shape_untouched"] = row["shape_before"] == row["shape_after"]
    ET.indent(root, " ")
    head = '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE X3D PUBLIC "ISO//Web3D//DTD X3D 4.0//EN" "https://www.web3d.org/specifications/x3d-4.0.dtd">\n'
    pathlib.Path(out_path).write_text(head + ET.tostring(root, encoding="unicode") + "\n", encoding="utf-8")
    return {"parts": rows, "refused": refused}


if __name__ == "__main__":
    print(json.dumps(apply(sys.argv[1], json.loads(pathlib.Path(sys.argv[2]).read_text()), sys.argv[3]), indent=1))
