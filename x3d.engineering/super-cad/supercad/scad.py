"""OpenSCAD to exact X3D and back, with the sliders kept.

OpenSCAD works in flat facets: `cylinder(d=8)` is a polygon with a few dozen sides, so a printed hole comes out small.
But the program text says "cylinder". This module reads that text (through OpenSCAD's own .csg dump), builds true
cylinders, spheres and extrusions in a CAD kernel, and writes them as exact X3D. Three things travel in the one file:

  the shape      CADFace with NurbsTrimmedSurface, as in exact.py
  the sliders    every Customizer variable as a field of an X3D prototype, with its range in `appinfo`
  the recipe     the .scad program itself, so `rebuild(file, d=50)` needs nothing else

What cannot be made exact (minkowski, twisted extrusions, most hulls) is taken from OpenSCAD as facets and listed in the
loss receipt by name. A cylinder with 12 sides or fewer was meant as a polygon (a hex nut), so it stays one.
"""
from __future__ import annotations

import json
import math
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from nanocct.BRepAlgoAPI import BRepAlgoAPI_Common, BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from nanocct.BRepBuilderAPI import (BRepBuilderAPI_GTransform, BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeFace,
                                    BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeWire, BRepBuilderAPI_Sewing,
                                    BRepBuilderAPI_Transform)
from nanocct.BRepOffsetAPI import BRepOffsetAPI_MakeOffset, BRepOffsetAPI_ThruSections
from nanocct.BRepPrimAPI import (BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCone, BRepPrimAPI_MakeCylinder,
                                 BRepPrimAPI_MakePrism, BRepPrimAPI_MakeRevol, BRepPrimAPI_MakeSphere)
from nanocct.BRepTools import BRepTools
from nanocct.GeomAbs import GeomAbs_JoinType
from nanocct.gp import gp_Ax1, gp_Ax2, gp_Circ, gp_Dir, gp_GTrsf, gp_Mat, gp_Pnt, gp_Trsf, gp_Vec, gp_XYZ
from nanocct.NCollection import NCollection_List__TopoDS_Shape as Shapes
from nanocct.ShapeFix import ShapeFix_Solid
from nanocct.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
from nanocct.TopAbs import TopAbs_FACE, TopAbs_SHELL, TopAbs_WIRE
from nanocct.TopoDS import Face as as_face, Shell as as_shell, Wire as as_wire

from . import exact

POLYGON_UP_TO = 12


# ---------------------------------------------------------------- the sliders
def customizer(text: str) -> list[dict]:
    """The Customizer variables of a .scad file: name, value, range or choices, group and the comment above."""
    out, group, note = [], "Parameters", ""
    for line in text.splitlines():
        s = line.strip()
        if g := re.fullmatch(r"/\*\s*\[(.+?)\]\s*\*/", s):
            group = g[1]
        elif s.startswith("//"):
            note = s[2:].strip()
        elif m := re.match(r"([A-Za-z_]\w*)\s*=\s*([^;]+);\s*(?://\s*(.*))?$", s):
            name, raw, hint = m[1], m[2].strip(), (m[3] or "").strip()
            value = {"true": True, "false": False}.get(raw)
            if value is None:
                try:
                    value = json.loads(raw)
                except ValueError:                      # an expression, not a slider
                    note = ""
                    continue
            p = {"name": name, "value": value, "group": group, "note": note}
            if h := re.fullmatch(r"\[(.*)\]", hint):
                nums = re.split(r"\s*:\s*", h[1])
                if len(nums) in (2, 3) and all(re.fullmatch(r"-?[\d.]+", n) for n in nums):
                    p |= {"min": float(nums[0]), "max": float(nums[-1])}
                    if len(nums) == 3:
                        p["step"] = float(nums[1])
                else:
                    p["choices"] = [c.strip().strip('"') for c in h[1].split(",")]
            if group != "Hidden":
                out.append(p)
            note = ""
        elif re.match(r"(module|function)\b", s) or "{" in s:
            break
        elif s:
            note = ""
    return out


def literal(v):
    return "true" if v is True else "false" if v is False else json.dumps(v)


def with_values(text: str, values: dict) -> str:
    """The program with new defaults, so a person who opens it in OpenSCAD sees the part they have."""
    for k, v in values.items():
        text, n = re.subn(rf"(?m)^(\s*{re.escape(k)}\s*=\s*)([^;]+)(;)", lambda m: m[1] + literal(v) + m[3], text, count=1)
        if not n:
            raise KeyError(f"the program has no variable called {k}")
    return text


# ---------------------------------------------------------------- OpenSCAD's own dump
def run(text: str, kind: str) -> str | bytes:
    with tempfile.TemporaryDirectory() as d:
        src, dst = Path(d) / "part.scad", Path(d) / f"part.{kind}"
        src.write_text(text)
        r = subprocess.run(["openscad", "-o", str(dst), str(src)], capture_output=True, text=True, timeout=110)
        if not dst.exists():
            raise ValueError(r.stderr[-400:])
        return dst.read_text()


TOKEN = re.compile(r'\s*(?:([A-Za-z_$]\w*)|(-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)|("(?:[^"\\]|\\.)*")|(.))', re.S)


def parse(csg: str):
    """The .csg text as nested (name, arguments, children)."""
    toks = [(m.lastindex, m[m.lastindex]) for m in TOKEN.finditer(csg) if m[m.lastindex].strip()]
    at = 0

    def peek(v):
        return at < len(toks) and toks[at][1] == v

    def take(v=None):
        nonlocal at
        k, t = toks[at]
        if v is not None and t != v:
            raise ValueError(f"expected {v}, found {t}")
        at += 1
        return k, t

    def value():
        k, t = take()
        if t == "[":
            out = []
            while not peek("]"):
                out.append(value())
                if peek(","):
                    take()
            take("]")
            return out
        if k == 2:
            return float(t)
        if k == 3:
            return json.loads(t)
        return {"true": True, "false": False, "undef": None}.get(t, t)

    def node():
        while toks[at][1] in "%#*!":
            take()
        name, args, kids, plain = take()[1], {}, [], 0
        take("(")
        while not peek(")"):
            if toks[at + 1][1] == "=":
                key = take()[1]
                take("=")
            else:
                key, plain = plain, plain + 1
            args[key] = value()
            if peek(","):
                take()
        take(")")
        if peek("{"):
            take()
            while not peek("}"):
                kids.append(node())
            take("}")
        else:
            take(";")
        return name, args, kids

    out = []
    while at < len(toks):
        out.append(node())
    return "group", {}, out


# ---------------------------------------------------------------- the tree as true shapes
class Faceted(Exception):
    """This piece has no exact form here."""


def _sides(a, r):
    if a.get("$fn", 0) > 0:
        return int(max(a["$fn"], 3))
    return int(math.ceil(max(min(360 / a.get("$fa", 12), r * 2 * math.pi / a.get("$fs", 2)), 5)))


def _meant_flat(a):
    """The author asked for a few sides by number: a hex, a square, an octagon."""
    return 0 < a.get("$fn", 0) <= POLYGON_UP_TO


def _fuse(shapes):
    shapes = [s for s in shapes if s is not None]
    if len(shapes) < 2:
        return shapes[0] if shapes else None
    return _many(BRepAlgoAPI_Fuse(), shapes[:1], shapes[1:])


def _many(op, first, rest):
    a, b = Shapes(), Shapes()
    for s in first:
        a.Append(s)
    for s in rest:
        b.Append(s)
    op.SetArguments(a)
    op.SetTools(b)
    op.Build()
    if not op.IsDone():
        raise ValueError("the kernel could not combine two shapes")
    return op.Shape()


def _polygon(points):
    m = BRepBuilderAPI_MakePolygon()
    for p in points:
        m.Add(gp_Pnt(*p))
    m.Close()
    return m.Wire()


def _disc(r):
    e = BRepBuilderAPI_MakeEdge(gp_Circ(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), r)).Edge()
    return BRepBuilderAPI_MakeFace(BRepBuilderAPI_MakeWire(e).Wire(), True).Face()


def _ngon(r, n, z=0.0):
    return _polygon([(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n), z) for i in range(n)])


def _matrix(m, shape):
    """OpenSCAD prints six digits. A turn is put back to a true turn, so faces that met still meet."""
    if shape is None:
        return None
    a = [row[:3] for row in m[:3]]
    t = [row[3] for row in m[:3]]
    col = [[a[i][j] for i in range(3)] for j in range(3)]
    dot = lambda p, q: sum(x * y for x, y in zip(p, q))
    det = dot(col[0], [col[1][1] * col[2][2] - col[1][2] * col[2][1], col[1][2] * col[2][0] - col[1][0] * col[2][2],
                       col[1][0] * col[2][1] - col[1][1] * col[2][0]])
    n = [math.sqrt(dot(c, c)) for c in col]
    rigid = max(abs(x - n[0]) for x in n) < 3e-5 * n[0] and all(abs(dot(col[i], col[j])) < 3e-5 * n[0] ** 2 for i, j in ((0, 1), (0, 2), (1, 2)))
    if rigid:
        s = 1.0 if abs(n[0] - 1) < 3e-6 else n[0]
        x = [v / n[0] for v in col[0]]
        y = [v - dot(col[1], x) * w for v, w in zip(col[1], x)]
        k = math.sqrt(dot(y, y))
        y = [v / k for v in y]
        z = [x[1] * y[2] - x[2] * y[1], x[2] * y[0] - x[0] * y[2], x[0] * y[1] - x[1] * y[0]]
        if det < 0:
            flip = gp_Trsf()                               # a mirrored part: mirror it first, then only turn and move it
            flip.SetMirror(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)))
            shape = BRepBuilderAPI_Transform(shape, flip, True).Shape()
        tr = gp_Trsf()
        tr.SetValues(*[v for i in range(3) for v in (x[i], y[i], z[i], t[i] / s)])
        if s != 1.0:
            up = gp_Trsf()
            up.SetScale(gp_Pnt(0, 0, 0), s)
            tr = up.Multiplied(tr)
        return BRepBuilderAPI_Transform(shape, tr, True).Shape()
    return BRepBuilderAPI_GTransform(shape, gp_GTrsf(gp_Mat(*[v for r in a for v in r]), gp_XYZ(*t)), True).Shape()


def _faces(shape):
    return [as_face(f) for f in exact.explore(shape, TopAbs_FACE)] if shape is not None else []


def _wires(face):
    outer = BRepTools.OuterWire_s(face)
    ws = [as_wire(w) for w in exact.explore(face, TopAbs_WIRE)]
    return outer, [w for w in ws if not w.IsSame(outer)]


def _solid(shell):
    s = ShapeFix_Solid().SolidFromShell(as_shell(shell))
    return s


class Builder:
    def __init__(self):
        self.count, self.lost = {}, []

    def build(self, node):
        name, a, kids = node
        try:
            shape = getattr(self, "do_" + name)(a, kids)
        except (AttributeError, Faceted) as e:
            why = str(e) if isinstance(e, Faceted) else "no exact form here"
            shape = self.facets(node)
            self.lost.append({"operation": name, "why": why, "faces": len(_faces(shape))})
            return shape
        self.count[name] = self.count.get(name, 0) + 1
        return shape

    # -- combining
    def do_group(self, a, kids):
        return _fuse([self.build(k) for k in kids])

    do_union = do_render = do_color = do_group

    def do_difference(self, a, kids):
        got = [self.build(k) for k in kids]
        rest = [s for s in got[1:] if s is not None]
        if not got or got[0] is None or not rest:
            return got[0] if got else None
        return _many(BRepAlgoAPI_Cut(), got[:1], rest)

    def do_intersection(self, a, kids):
        got = [self.build(k) for k in kids]
        out = got[0] if got else None
        for s in got[1:]:
            if s is None or out is None:
                return None
            out = _many(BRepAlgoAPI_Common(), [out], [s])
        return out

    def do_multmatrix(self, a, kids):
        return _matrix(a[0], self.do_group(a, kids))

    # -- solids
    def do_cube(self, a, kids):
        x, y, z = a["size"]
        at = gp_Pnt(-x / 2, -y / 2, -z / 2) if a.get("center") else gp_Pnt(0, 0, 0)
        return BRepPrimAPI_MakeBox(at, x, y, z).Shape()

    def do_sphere(self, a, kids):
        if _meant_flat(a):
            raise Faceted("a ball asked for with few sides")
        return BRepPrimAPI_MakeSphere(a["r"]).Shape()

    def do_cylinder(self, a, kids):
        h, r1, r2 = a["h"], a["r1"], a["r2"]
        z = -h / 2 if a.get("center") else 0.0
        if _meant_flat(a):
            n = int(a["$fn"])
            if r1 == r2:
                f = BRepBuilderAPI_MakeFace(_ngon(r1, n, z), True).Face()
                return BRepPrimAPI_MakePrism(f, gp_Vec(0, 0, h)).Shape()
            t = BRepOffsetAPI_ThruSections(True, True)
            t.AddWire(_ngon(max(r1, 1e-6), n, z))
            t.AddWire(_ngon(max(r2, 1e-6), n, z + h))
            return t.Shape()
        ax = gp_Ax2(gp_Pnt(0, 0, z), gp_Dir(0, 0, 1))
        return (BRepPrimAPI_MakeCylinder(ax, r1, h) if r1 == r2 else BRepPrimAPI_MakeCone(ax, r1, r2, h)).Shape()

    def do_polyhedron(self, a, kids):
        sew = BRepBuilderAPI_Sewing(1e-6)
        for f in a["faces"]:
            m = BRepBuilderAPI_MakeFace(_polygon([a["points"][int(i)] for i in f]), True)
            if not m.IsDone():
                raise Faceted("a polyhedron face that is not flat")
            sew.Add(m.Face())
        sew.Perform()
        return _solid(exact.explore(sew.SewedShape(), TopAbs_SHELL)[0])

    # -- drawings
    def do_circle(self, a, kids):
        if _meant_flat(a):
            return BRepBuilderAPI_MakeFace(_ngon(a["r"], int(a["$fn"])), True).Face()
        return _disc(a["r"])

    def do_square(self, a, kids):
        x, y = a["size"]
        u, v = (-x / 2, -y / 2) if a.get("center") else (0.0, 0.0)
        return BRepBuilderAPI_MakeFace(_polygon([(u, v, 0), (u + x, v, 0), (u + x, v + y, 0), (u, v + y, 0)]), True).Face()

    def do_polygon(self, a, kids):
        pts = a["points"]
        paths = a.get("paths") or [list(range(len(pts)))]
        face = [BRepBuilderAPI_MakeFace(_polygon([(*pts[int(i)], 0) for i in p]), True).Face() for p in paths]
        out = face[0]
        for f in face[1:]:
            out = _many(BRepAlgoAPI_Cut(), [out], [f])
        return out

    def do_offset(self, a, kids):
        flat = self.do_group(a, kids)
        r = a.get("r", a.get("delta"))
        if a.get("chamfer"):
            raise Faceted("offset with a chamfer")
        join = GeomAbs_JoinType.GeomAbs_Arc if "r" in a else GeomAbs_JoinType.GeomAbs_Intersection
        out = []
        for f in _faces(self._one_face(flat)):
            m = BRepOffsetAPI_MakeOffset(f, join, False)
            m.Perform(r)
            ws = sorted((as_wire(w) for w in exact.explore(m.Shape(), TopAbs_WIRE)), key=self._size, reverse=True)
            g = BRepBuilderAPI_MakeFace(ws[0], True).Face()
            for w in ws[1:]:
                g = _many(BRepAlgoAPI_Cut(), [g], [BRepBuilderAPI_MakeFace(w, True).Face()])
            out.append(g)
        return _fuse(out)

    @staticmethod
    def _size(w):
        return exact.rough(BRepBuilderAPI_MakeFace(w, True).Face())["area"]

    @staticmethod
    def _one_face(shape):
        """Drawings that touch become one drawing."""
        one = ShapeUpgrade_UnifySameDomain(shape, True, True, False)
        one.Build()
        return one.Shape()

    def do_linear_extrude(self, a, kids):
        flat = self.do_group(a, kids)
        h, scale = a["height"], a.get("scale", [1.0, 1.0])
        scale = scale if isinstance(scale, list) else [scale, scale]
        if a.get("twist"):
            raise Faceted("a twisted extrusion")
        lift = gp_Trsf()
        lift.SetTranslation(gp_Vec(0, 0, -h / 2 if a.get("center") else 0.0))
        out = []
        for f in _faces(self._one_face(flat)):
            f = BRepBuilderAPI_Transform(f, lift, True).Shape()
            if scale == [1.0, 1.0]:
                out.append(BRepPrimAPI_MakePrism(f, gp_Vec(0, 0, h)).Shape())
                continue
            if scale[0] != scale[1] or scale[0] <= 0:
                raise Faceted("an extrusion that shrinks unevenly or to a point")
            outer, holes = _wires(as_face(f))
            out.append(self._taper(outer, scale[0], h))
            for w in holes:
                out[-1] = _many(BRepAlgoAPI_Cut(), [out[-1]], [self._taper(w, scale[0], h)])
        return _fuse(out)

    @staticmethod
    def _taper(wire, s, h):
        t = gp_Trsf()
        t.SetScale(gp_Pnt(0, 0, 0), s)
        up = gp_Trsf()
        up.SetTranslation(gp_Vec(0, 0, h))
        z = BRepOffsetAPI_ThruSections(True, True)
        z.AddWire(wire)
        top = _matrix([[s, 0, 0, 0], [0, s, 0, 0], [0, 0, 1, h], [0, 0, 0, 1]], wire)
        z.AddWire(as_wire(top))
        return z.Shape()

    def do_rotate_extrude(self, a, kids):
        flat = self._one_face(self.do_group(a, kids))
        turn = math.radians(a.get("angle", 360))
        if _meant_flat(a):
            raise Faceted("a turned shape asked for with few sides")
        up = gp_Trsf()                                          # OpenSCAD draws in x and y, then stands the drawing up
        up.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(1, 0, 0)), math.pi / 2)
        axis = gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1))
        out = []
        for f in _faces(flat):
            f = BRepBuilderAPI_Transform(f, up, True).Shape()
            out.append((BRepPrimAPI_MakeRevol(f, axis, True) if abs(turn) >= 2 * math.pi - 1e-9
                        else BRepPrimAPI_MakeRevol(f, axis, turn, True)).Shape())
        return _fuse(out)

    def do_hull(self, a, kids):
        """Rods of one height standing side by side: the rubber band around their circles. Anything else is facets."""
        rods = [self._rod(k) for k in _leaves(kids)]
        if len(rods) < 2 or None in rods or len({(round(z, 6), round(h, 6), round(r, 6)) for _, _, z, h, r in rods}) != 1:
            raise Faceted("a hull that is not a row of equal rods")
        _, _, z, h, r = rods[0]
        pts = _band([(x, y) for x, y, *_ in rods])
        if len(pts) == 2:
            (x0, y0), (x1, y1) = pts
            line = BRepBuilderAPI_MakeWire(BRepBuilderAPI_MakeEdge(gp_Pnt(x0, y0, z), gp_Pnt(x1, y1, z)).Edge()).Wire()
            ln = math.hypot(x1 - x0, y1 - y0)
            nx, ny = -(y1 - y0) / ln * r, (x1 - x0) / ln * r
            mid = BRepBuilderAPI_MakeFace(_polygon([(x0 + nx, y0 + ny, z), (x0 - nx, y0 - ny, z), (x1 - nx, y1 - ny, z), (x1 + nx, y1 + ny, z)]), True).Face()
            del line
            parts = [BRepPrimAPI_MakePrism(mid, gp_Vec(0, 0, h)).Shape()]
            parts += [BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, y, z), gp_Dir(0, 0, 1)), r, h).Shape() for x, y in pts]
            return self._one_face(_fuse(parts))
        f = BRepBuilderAPI_MakeFace(_polygon([(x, y, z) for x, y in pts]), True).Face()
        m = BRepOffsetAPI_MakeOffset(f, GeomAbs_JoinType.GeomAbs_Arc, False)
        m.Perform(r)
        w = as_wire(exact.explore(m.Shape(), TopAbs_WIRE)[0])
        return BRepPrimAPI_MakePrism(BRepBuilderAPI_MakeFace(w, True).Face(), gp_Vec(0, 0, h)).Shape()

    @staticmethod
    def _rod(leaf):
        m, (name, a, _) = leaf
        if name != "cylinder" or a["r1"] != a["r2"] or _meant_flat(a):
            return None
        if any(abs(m[i][j] - (i == j)) > 1e-5 for i in range(3) for j in range(3)):
            return None
        return m[0][3], m[1][3], m[2][3] - (a["h"] / 2 if a.get("center") else 0), a["h"], a["r1"]

    # -- what OpenSCAD itself has to draw
    def facets(self, node):
        off = run(unparse(node), "off")
        if not off.strip():
            return None
        return from_off(off)


def _leaves(kids, m=None):
    m = m or [[float(i == j) for j in range(4)] for i in range(4)]
    for k in kids:
        name, a, sub = k
        if name == "multmatrix":
            yield from _leaves(sub, [[sum(m[i][k] * a[0][k][j] for k in range(4)) for j in range(4)] for i in range(4)])
        elif name in ("group", "union"):
            yield from _leaves(sub, m)
        else:
            yield m, k


def _band(pts):
    """The corners of the rubber band, walked counter-clockwise."""
    pts = sorted(set(pts))
    if len(pts) < 3:
        return pts
    side = lambda o, a, b: (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    out = []
    for run_ in (pts, pts[::-1]):
        half = []
        for p in run_:
            while len(half) > 1 and side(half[-2], half[-1], p) <= 1e-12:
                half.pop()
            half.append(p)
        out += half[:-1]
    return out


def unparse(node) -> str:
    name, a, kids = node
    say = lambda v: "undef" if v is None else "[" + ", ".join(map(say, v)) + "]" if isinstance(v, list) else literal(v)
    args = ", ".join(say(v) if isinstance(k, int) else f"{k} = {say(v)}" for k, v in a.items())
    return f"{name}({args}) {{\n" + "".join(map(unparse, kids)) + "}\n" if kids else f"{name}({args});\n"


def from_off(text):
    """A closed facet mesh as a solid with flat faces, neighbours in one plane joined."""
    t = [ln for ln in text.split("\n") if ln.strip() and not ln.startswith("#")]
    head = t[0].split()
    body = t[1:] if len(head) > 1 else t[2:]
    nv, nf = (int(v) for v in (head[1:3] if len(head) > 1 else t[1].split()[:2]))
    pts = [tuple(map(float, ln.split()[:3])) for ln in body[:nv]]
    sew = BRepBuilderAPI_Sewing(1e-5)
    for ln in body[nv:nv + nf]:
        ix = [int(v) for v in ln.split()]
        m = BRepBuilderAPI_MakeFace(_polygon([pts[i] for i in ix[1:1 + ix[0]]]), True)
        if m.IsDone():
            sew.Add(m.Face())
    sew.Perform()
    out = [_solid(s) for s in exact.explore(sew.SewedShape(), TopAbs_SHELL)]
    one = ShapeUpgrade_UnifySameDomain(_fuse(out), True, True, False)
    one.Build()
    return one.Shape()


def solidify(text: str):
    """The program as an exact solid, and a receipt of what was exact and what was not."""
    b = Builder()
    shape = b.build(parse(run(text, "csg")))
    one = ShapeUpgrade_UnifySameDomain(shape, True, True, False)
    one.Build()
    return one.Shape(), {"exact_operations": b.count, "faceted_operations": b.lost}


# ---------------------------------------------------------------- one X3D file with shape, sliders and recipe
TYPE = {bool: "SFBool", int: "SFDouble", float: "SFDouble", str: "SFString"}


def _range(p):
    if "choices" in p:
        return "choices " + ", ".join(p["choices"])
    if "min" in p:
        return f"{p['min']:g} to {p['max']:g}" + (f" in steps of {p['step']:g}" if "step" in p else "")
    return ""


def to_x3d(text: str, name: str, appearance=None):
    """A prototype whose fields are the sliders and whose body is the exact shape, used once."""
    shape, receipt = solidify(text)
    params = [p for p in customizer(text) if type(p["value"]) in TYPE]
    part = exact.part_node(shape, name, f"{name}_shape", appearance)
    meta = part.find("MetadataSet")
    ET.SubElement(meta, "MetadataString", containerField="value", name="recipeLanguage", value='"OpenSCAD 2021.01"')
    ET.SubElement(meta, "MetadataString", containerField="value", name="recipe",
                  value=" ".join(json.dumps(ln, ensure_ascii=False) for ln in text.splitlines()))
    ET.SubElement(meta, "MetadataString", containerField="value", name="not-exact",
                  value=" ".join(json.dumps(f"{x['operation']}: {x['why']}") for x in receipt["faceted_operations"]) or '""')
    decl = ET.Element("ProtoDeclare", name=name, appinfo="A parametric CAD part: change a field and rebuild from the recipe inside")
    face = ET.SubElement(decl, "ProtoInterface")
    for p in params:
        v = p["value"]
        ET.SubElement(face, "field", accessType="initializeOnly", name=p["name"], type=TYPE[type(v)],
                      value=literal(v) if isinstance(v, bool) else str(v),
                      appinfo="; ".join(x for x in (p["group"], p["note"], _range(p)) if x))
    ET.SubElement(decl, "ProtoBody").append(part)
    use = ET.Element("ProtoInstance", name=name, DEF=f"{name}_1")
    for p in params:
        v = p["value"]
        ET.SubElement(use, "fieldValue", name=p["name"], value=literal(v) if isinstance(v, bool) else str(v))
    return exact.scene([use], name, extra=[decl]), receipt


def recipe_of(root) -> tuple[str, dict]:
    """The program inside an X3D file, and the slider values its first instance asks for."""
    m = next(m for m in root.iter("MetadataString") if m.get("name") == "recipe")
    text = "\n".join(json.loads(s) for s in re.findall(r'"(?:[^"\\]|\\.)*"', m.get("value"))) + "\n"
    kinds = {p["name"]: type(p["value"]) for p in customizer(text)}
    vals = {}
    for f in root.iter("fieldValue"):
        k, v = f.get("name"), f.get("value")
        if k in kinds:
            vals[k] = v == "true" if kinds[k] is bool else v if kinds[k] is str else kinds[k](float(v))
    return text, vals


def rebuild(path, **change):
    """Open an X3D part, move its sliders, get the new exact part. Only the X3D file is needed."""
    root = ET.parse(path).getroot()
    text, vals = recipe_of(root)
    name = next(root.iter("ProtoDeclare")).get("name")
    known = {p["name"]: p for p in customizer(text)}
    for k, v in change.items():
        p = known.get(k)
        if p is None:
            raise KeyError(f"no slider called {k}")
        if "min" in p and not p["min"] <= v <= p["max"]:
            raise ValueError(f"{k} = {v} is outside {_range(p)}")
        if "choices" in p and str(v) not in p["choices"]:
            raise ValueError(f"{k} = {v} is not one of {', '.join(p['choices'])}")
    return to_x3d(with_values(text, vals | change), name)


def to_scad(path) -> str:
    """The .scad program back out of an X3D file, with the values the file is using."""
    text, vals = recipe_of(ET.parse(path).getroot())
    return with_values(text, vals)
