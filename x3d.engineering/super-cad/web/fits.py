"""The page where you pick a machine shop and see whether the gearbox still goes together.

    python web/fits.py OUT_FOLDER        after stack.py and stack.py --first (about a minute)

Everything on the page is worked out here from the two X3D files, the first design and the changed one: the room left in
each fit at any allowed error, the crank's free play, the true outlines the page draws, and a light 3D gearbox whose faces
are grouped by the fits they take part in.
"""
import json
import sys
import xml.etree.ElementTree as ET
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
import shapely
from build123d import Plane, Shape, section
from nanocct.BRep import BRep_Tool
from nanocct.BRepMesh import BRepMesh_IncrementalMesh
from nanocct.TopLoc import TopLoc_Location

import gearbox
import stack
from design import FIRST, NOW, SHOPS
from supercad import exact, fits

MOST, STEP = 0.8, 0.05                               # mm: the slider's range, plus or minus on a size
# the fits of this machine: who takes part, what a person would call it, and where to cut to see it (plane, window centre, half height)
FITS = {
    "crank": (("crank", "sun"), "Crank on the shaft", ("z", 46, 0, 0, 7.6)),
    "pins": (("carrier", "pin"), "Pins in the carrier", ("z", 16.5, 27, 0, 5.6)),
    "bolt": (("bolt", "crank"), "Bolt through the crank", ("z", 46, 60, 0, 4.4)),
    "teeth": (("housing", "planet", "sun"), "Gear teeth", ("z", 6, 13.5, 0, 3.6)),
    "floor": (("housing", "sun"), "Shaft through the housing", ("z", -3, 0, 0, 7.6)),
    "nut": (("knob", "nut"), "Nut in the knob", ("z", 73, 60, 0, 7.4)),
    "planets": (("pin", "planet"), "Planets on their pins", ("z", 6, 27, 0, 5.6)),
    "stack": (("bolt", "crank", "knob", "nut"), "Knob between crank and nut", ("y", 0, 64.4, 71.0, 1.6)),
    "knob": (("bolt", "knob"), "Bolt through the knob", ("z", 58, 60, 0, 4.4)),
    "drum": (("drum", "sun"), "Shaft through the drum", ("z", 28, 0, 0, 7.6)),
    "carrier": (("carrier", "sun"), "Shaft through the carrier", ("z", 16.5, 0, 0, 7.6)),
}
def load(path):
    parts, rules, held, bought = stack.read(path)
    m = fits.Machine(parts, "housing", held["joined"])
    own = {}
    for n in parts:
        own |= fits.allowances(n, m.skins[n], rules[n])
    return parts, m, own, bought, held["glued"]


def belongs(m, c):
    """The fits a touch point counts for. The axial faces along the bolt make the stack; everything else goes by its parts."""
    pair, on = {stack.plain(c.a, "")[0], stack.plain(c.b, "")[0]}, _feature(m, c.a, c.fa)
    if on.kind not in ("hole", "shaft", "teeth") and abs(m.skins[c.a].outward(on.faces[0])[2]) > 0.5:
        return ["stack"] if pair <= set(FITS["stack"][0]) else []
    return [k for k, (who, _, _) in FITS.items() if k != "stack" and pair <= set(who) and (k != "teeth" or "planet" in pair)]


def alone(m, parts):
    """Each fit as a small machine of its own: only its parts, only its touch points."""
    out = {}
    for k, (who, _, _) in FITS.items():
        names = [n for n in parts if stack.plain(n, "")[0] in who]
        still = "housing" if "housing" in names else names[0]
        out[k] = fits.Machine({n: parts[n] for n in names}, still, gearbox.JOINED if {"bolt", "nut"} <= set(names) else [], [c for c in m.found if k in belongs(m, c)])
    return out


def rooms(small, allow):
    """The room left in each fit when every surface stands as proud as `allow` lets it."""
    grow = {k: v[0] for k, v in allow.items()}
    return {k: round(s.room(s.gap - s.shrink(grow))[0], 4) for k, s in small.items()}


def outline(shape, cut):
    """The cut through a part as SVG path data in mm, y up, only as much as the window needs."""
    axis, level, cx, cy, half = cut
    plane = Plane.XY.offset(level) if axis == "z" else Plane((0, level, 0), x_dir=(1, 0, 0), z_dir=(0, -1, 0))
    faces = section(obj=Shape.cast(shape), section_by=plane)
    polys = []
    for f in faces.faces() if faces else []:
        loops = []
        for w in (f.outer_wire(), *f.inner_wires()):
            pts = []
            for e in w.order_edges():
                n = 1 if e.geom_type.name == "LINE" else 48
                pts += [e.position_at(i / n) for i in range(n)]
            loops.append([(p.X, p.Y if axis == "z" else p.Z) for p in pts])
        polys.append(shapely.Polygon(loops[0], loops[1:]).buffer(0))
    seen = shapely.union_all(polys).intersection(shapely.box(cx - 3 * half, cy - 2 * half, cx + 3 * half, cy + 2 * half)).simplify(0.0008)
    path = ""
    for g in getattr(seen, "geoms", [seen]):
        for ring in (g.exterior, *g.interiors) if not g.is_empty else ():
            path += "M" + "L".join(f"{x - cx:.4g} {cy - y:.4g}" for x, y in ring.coords[:-1]) + "Z"
    return path


def design(job):
    path, first = job
    parts, m, own, bought, glued = load(path)
    grid, play, whole, small = {k: [] for k in FITS}, [], [], alone(m, parts)
    for e in np.arange(0, MOST + 1e-9, STEP):
        a = {k: v if k[0] in bought else (e / 2, -e / 2) for k, v in own.items()}
        for k, r in rooms(small, a).items():
            grid[k].append(r)
        whole.append(round(m.room(m.gap - m.shrink({k: v[0] for k, v in a.items()}))[0], 4))
        loose = m.play({k: v[1] for k, v in a.items()}, "sun", ["drum"], glued)
        play.append(None if np.isinf(loose) else round(loose, 2))
    shops = {s: rooms(small, stack.for_shop(m, own, bought, s)) for s in SHOPS}
    views = {}
    for k, (who, _, cut) in FITS.items():
        rows = []
        for n, s in parts.items():
            box = Shape.cast(s).bounding_box()
            axis, level, cx, cy, half = cut
            lo, hi = (box.min.Z, box.max.Z) if axis == "z" else (box.min.Y, box.max.Y)
            if lo < level < hi and stack.plain(n, "")[0] in who:
                d = outline(s, cut)
                if d:
                    rows.append([stack.plain(n, "")[0], n in bought, d])
        views[k] = rows
    touching = {}
    if not first:
        for c in m.found:
            for key in belongs(m, c):
                for part, f in ((c.a, c.fa), (c.b, c.fb)):
                    for i in _feature(m, part, f).faces:
                        touching.setdefault((part, i), set()).add(key)
        touching = [[*k, sorted(v)] for k, v in touching.items()]
    return grid, play, shops, views, touching, whole


def _feature(m, part, name):
    return next(f for f in m.skins[part].features.values() if f.name == name)


def shine(touching, out):
    """The gearbox in triangles for the page, with one Shape for each group of faces that work in the same fits."""
    root = ET.parse(HERE / "scenes" / "gearbox.x3d").getroot()
    gearbox.drop_notes(root)
    sc = root.find("Scene")
    seat = next(v for v in sc.findall("Viewpoint") if v.get("DEF") == "Exploded")
    sc.remove(seat)                                  # the first viewpoint is the one a viewer starts at
    seat.set("fieldOfView", "0.66")
    sc.insert(0, seat)
    group = {}
    for part, i, keys in touching:
        group.setdefault(part, {})[i] = "-".join(keys)
    names = {}
    for p in root.iter("CADPart"):
        n = p.get("name")
        s = exact.read_part(p).shape
        BRepMesh_IncrementalMesh(s, 0.03, False, 0.16, True)
        for x in list(p):
            p.remove(x)
        lumps = {}
        for i, f in enumerate(exact.explore(s, exact.TopAbs_FACE)):
            at = TopLoc_Location()
            mesh = BRep_Tool.Triangulation_s(exact.as_face(f), at)
            pts, tris = lumps.setdefault(group.get(n, {}).get(i, ""), ([], []))
            base, turned = len(pts), f.Orientation() == exact.TopAbs_REVERSED
            move = at.Transformation()
            for k in range(1, mesh.NbNodes() + 1):
                q = mesh.Node(k).Transformed(move)
                pts.append((q.X(), q.Y(), q.Z()))
            for k in range(1, mesh.NbTriangles() + 1):
                a, b, c = mesh.Triangle(k).Get()
                tris.append((base + a - 1, base + (c if turned else b) - 1, base + (b if turned else c) - 1))
        for k, (pts, tris) in lumps.items():
            face = ET.SubElement(p, "CADFace")
            shape = ET.SubElement(face, "Shape", containerField="shape")
            look = ET.SubElement(shape, "Appearance")
            tag = f"M_{n}_{k}".replace("-", "_") if k else "M_rest"
            if k or "M_rest" not in names:
                ET.SubElement(look, "PhysicalMaterial", DEF=tag, baseColor="0.86 0.88 0.95", metallic="0", roughness="0.55")
                names[tag] = k.split("-") if k else []
            else:
                ET.SubElement(look, "PhysicalMaterial", USE="M_rest")
            key, at = {}, []
            for q in pts:
                r = tuple(round(x, 3) for x in q)
                at.append(key.setdefault(r, len(key)))
            g = ET.SubElement(shape, "IndexedFaceSet", solid="true", creaseAngle="0.6", coordIndex=" ".join(f"{at[a]} {at[b]} {at[c]} -1" for a, b, c in tris))
            ET.SubElement(g, "Coordinate", point=" ".join(f"{x:g}" for q in key for x in q))
    exact.save(root, out)
    return names


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(2) as pool:
        a, b = pool.map(design, [(HERE / ".work" / "gearbox-first.x3d", True), (HERE / "scenes" / "gearbox.x3d", False)])
    first, now = (json.loads((HERE / "results" / f).read_text()) for f in ("fits-first.json", "fits.json"))
    for mine, kept in ((a, first), (b, now)):        # the page may not say anything the kept results do not
        for s, r in mine[2].items():
            room = kept["shops"][s]["room_mm"]
            assert abs(min(r.values()) - room) < 2e-3, (s, r, room)
        for r in zip(mine[5], *mine[0].values(), strict=True):
            assert (r[0] >= 0) == (min(r[1:]) >= 0), r
    data = {"step": STEP, "fits": {k: v[1] for k, v in FITS.items()}, "half": {k: v[2][4] for k, v in FITS.items()}, "shops": SHOPS,
            "designs": [{"grid": g, "whole": w, "play": p, "shops": s, "views": v, "sizes": z.__dict__,
                         "usual": {n: x["crank_play_deg"] for n, x in kept["shops"].items()}, "sets": {n: x["sets_that_fit"] for n, x in kept["shops"].items()}}
                        for (g, p, s, v, _, w), kept, z in ((a, first, FIRST), (b, now, NOW))],
            "cut": first["cut_back_mm"], "materials": shine(b[4], out / "gearbox-fits.x3d")}
    (out / "fits-data.json").write_text(json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n")
    page = (HERE / "web" / "fits.html")
    if page.exists():
        (out / "index.html").write_text(page.read_text().replace("HOT\n", (HERE / "web" / "keep.html").read_text()))
    print({p.name: p.stat().st_size for p in out.iterdir()})


if __name__ == "__main__":
    main()
