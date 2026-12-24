"""Exact CAD in X3D: a STEP solid as trimmed NURBS faces, and back, with no triangles on the way.

A CAD solid is a set of faces. Each face is a smooth surface with a boundary drawn on it. X3D 4.0 has a node for
exactly that: NurbsTrimmedSurface, with Contour2D loops made of NurbsCurve2D. Its CADGeometry component has the tree
to hang them on: CADAssembly, CADPart, CADFace. So one CAD face becomes one CADFace, and only standard nodes are used.

What each face also says, in metadata (a viewer ignores it, a CAD reader uses it):
  kind       plane, cylinder, cone, sphere, torus or nurbs: what the face was before it became a NURBS
  numbers    the axis and radii of that kind, so a hole stays a hole with a diameter

Weights: the X3D text does not say whether `controlPoint` is already multiplied by `weight`. X_ITE, X3DOM, FreeWRL,
Castle and x3d.wgpu all read it as multiplied (finding NRB-4 in x3d.wgpu), so that is how it is written and read here.
Getting this wrong still passes every schema check and turns a cylinder into a tulip.
"""
from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

import numpy as np
from nanocct.BRep import BRep_Builder, BRep_Tool
from nanocct.BRepAdaptor import BRepAdaptor_Surface
from nanocct.BRepBuilderAPI import (BRepBuilderAPI_MakeVertex, BRepBuilderAPI_NurbsConvert,
                                BRepBuilderAPI_Sewing)
from nanocct.BRepCheck import BRepCheck_Analyzer
from nanocct.BRepGProp import BRepGProp
from nanocct.BRepLib import BRepLib
from nanocct.BRepTools import BRepTools
from nanocct.Geom import Geom_BSplineSurface, Geom_RectangularTrimmedSurface
from nanocct.Geom2d import Geom2d_BSplineCurve, Geom2d_TrimmedCurve
from nanocct.Geom2dConvert import Geom2dConvert
from nanocct.GeomAbs import GeomAbs_SurfaceType as T
from nanocct.GeomConvert import GeomConvert
from nanocct.GeomLProp import GeomLProp_SLProps
from nanocct.gp import gp_Pnt, gp_Pnt2d
from nanocct.GProp import GProp_GProps
from nanocct.IFSelect import IFSelect_RetDone
from nanocct.ShapeFix import ShapeFix_Shape, ShapeFix_Solid
from nanocct.ShapeUpgrade import (ShapeUpgrade_ShapeDivideAngle, ShapeUpgrade_ShapeDivideClosed,
                                  ShapeUpgrade_UnifySameDomain)
from nanocct.STEPControl import STEPControl_AsIs, STEPControl_Reader, STEPControl_Writer
from nanocct.NCollection import (NCollection_Array1__double as Reals, NCollection_Array1__gp_Pnt2d as Points2,
                                 NCollection_Array1__int as Ints, NCollection_Array2__double as RealGrid,
                                 NCollection_Array2__gp_Pnt as PointGrid)
from nanocct.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_FORWARD, TopAbs_REVERSED, TopAbs_SHELL, TopAbs_SOLID, TopAbs_WIRE
from nanocct.TopExp import TopExp, TopExp_Explorer
from nanocct.TopLoc import TopLoc_Location
from nanocct.TopoDS import Edge as as_edge, Face as as_face, Shell as as_shell
from nanocct.TopoDS import TopoDS_Edge, TopoDS_Face, TopoDS_Shell, TopoDS_Solid, TopoDS_Wire

from .weigh import weigh

KIND = {T.GeomAbs_Plane: "plane", T.GeomAbs_Cylinder: "cylinder", T.GeomAbs_Cone: "cone", T.GeomAbs_Sphere: "sphere",
        T.GeomAbs_Torus: "torus"}
num = lambda v: repr(round(float(v), 15) + 0.0) if float(v) != int(v) or abs(v) > 1e15 else str(int(v))
nums = lambda vs: " ".join(num(v) for v in vs)


# ---------------------------------------------------------------- measuring
def explore(shape, what):
    """Every sub-shape of one type, in file order."""
    out, ex = [], TopExp_Explorer(shape, what)
    while ex.More():
        out.append(ex.Current())
        ex.Next()
    return out


def rough(shape) -> dict:
    """OpenCASCADE's own numbers. Quick, and good to about 0.02 % on spline faces however fine a tolerance it is given."""
    v, a = GProp_GProps(), GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, v, 1e-9)
    BRepGProp.SurfaceProperties_s(shape, a, 1e-9)
    return {"volume": v.Mass(), "area": a.Mass()}


_weighed = []


def measure(shape) -> dict:
    """Volume, area, centre and inertia by the separate ruler in weigh.py, plus the kernel's opinion of the solid."""
    for s, m in _weighed:
        if s.IsEqual(shape):
            return m
    m = _measure(shape)
    _weighed.append((shape, m))
    return m


def _measure(shape):
    return weigh(_part(shape, "it", "it")) | {"faces": len(explore(shape, TopAbs_FACE)), "solids": len(explore(shape, TopAbs_SOLID)),
                                              "valid": BRepCheck_Analyzer(shape).IsValid()}


def read_step(path):
    r = STEPControl_Reader()
    if r.ReadFile(str(path)) != IFSelect_RetDone:
        raise ValueError(f"cannot read {path}")
    r.TransferRoots()
    return r.OneShape()


def write_step(shape, path):
    w = STEPControl_Writer()
    w.Transfer(shape, STEPControl_AsIs)
    if w.Write(str(path)) != IFSelect_RetDone:
        raise ValueError(f"cannot write {path}")


# ---------------------------------------------------------------- CAD -> X3D
def face_facts(face) -> tuple[str, list[float]]:
    """What this face is to a machinist: the kind, its axis point, its direction and its radii."""
    s = BRepAdaptor_Surface(face)
    kind = KIND.get(s.GetType(), "nurbs")
    if kind == "nurbs":
        return _plain(face)
    g = {"plane": s.Plane, "cylinder": s.Cylinder, "cone": s.Cone, "sphere": s.Sphere, "torus": s.Torus}[kind]()
    ax = g.Position()
    p, z, x = ax.Location(), ax.Direction(), ax.XDirection()
    left = 0.0 if ax.Direct() else 1.0
    r = {"plane": lambda: [], "cylinder": lambda: [g.Radius()], "cone": lambda: [g.RefRadius(), g.SemiAngle()],
         "sphere": lambda: [g.Radius()], "torus": lambda: [g.MajorRadius(), g.MinorRadius()]}[kind]()
    return kind, [p.X(), p.Y(), p.Z(), z.X(), z.Y(), z.Z(), x.X(), x.Y(), x.Z(), left, *r]


def _plain(face):
    """Some CAD programs hand over a drilled hole or a flat as a NURBS. If every sampled point and normal says plane or
    cylinder to a millionth of a millimetre, it is one."""
    s = BRep_Tool.Surface_s(face)
    pts, out = [], []
    u0, u1, v0, v1 = BRepTools.UVBounds_s(face)
    for u in np.linspace(u0, u1, 6):
        for v in np.linspace(v0, v1, 5):
            q = GeomLProp_SLProps(s, float(u), float(v), 1, 1e-9)
            if q.IsNormalDefined():
                p, d = q.Value(), q.Normal()
                pts.append((p.X(), p.Y(), p.Z()))
                out.append((d.X(), d.Y(), d.Z()))
    if len(pts) < 8:
        return "nurbs", []
    p, n = np.array(pts), np.array(out)
    if np.abs(n - n[0]).max() < 1e-9 and np.abs((p - p[0]) @ n[0]).max() < 1e-6:
        x = p[np.argmax(np.linalg.norm(p - p[0], axis=1))] - p[0]
        return "plane", [*p[0], *n[0], *(x / np.linalg.norm(x)), 0.0]
    z = np.linalg.svd(n - n.mean(axis=0))[2][2]
    z = z * np.sign(z[np.argmax(np.abs(z))])
    if np.ptp(n @ z) > 1e-8:
        return "nurbs", []
    if abs(float(n[0] @ z)) > 1e-6:
        return _cone(p, n, z)
    x = n[0] / np.linalg.norm(n[0])
    y = np.cross(z, x)
    a, b = p @ x, p @ y
    fit, *_ = np.linalg.lstsq(np.column_stack([2 * a, 2 * b, np.ones(len(a))]), a * a + b * b, rcond=None)
    r = math.sqrt(max(fit[2] + fit[0] ** 2 + fit[1] ** 2, 0.0))
    if r > 1e4 or np.abs(np.hypot(a - fit[0], b - fit[1]) - r).max() > 1e-6:
        return "nurbs", []
    c = fit[0] * x + fit[1] * y + z * float(p[0] @ z)
    snap = [round(v, 9) + 0.0 for v in (*c, *z)]
    return "cylinder", [*snap, *x, 0.0, round(r, 9)]


def _cone(p, n, z):
    """The normals keep one angle to the axis: a cone, if they also agree on its tip."""
    tip, *_ = np.linalg.lstsq(n, np.einsum("ij,ij->i", n, p), rcond=None)
    if np.abs(np.einsum("ij,ij->i", n, p - tip)).max() > 1e-6:
        return "nurbs", []
    if (p.mean(axis=0) - tip) @ z < 0:
        z = -z
    foot = p[np.argmin((p - tip) @ z)]
    c = tip + z * ((foot - tip) @ z)
    r = float(np.linalg.norm(foot - c))
    if r < 1e-9:
        return "nurbs", []
    snap = [round(v, 9) + 0.0 for v in (*c, *z)]
    return "cone", [*snap, *((foot - c) / r), 0.0, round(r, 9), round(math.atan2(r, float((foot - tip) @ z)), 12)]


def _surface_node(s: Geom_BSplineSurface, tess):
    s.SetUNotPeriodic()
    s.SetVNotPeriodic()
    # start and end the knots on the surface itself. A periodic surface opens into knots that run past both ends, which
    # is legal NURBS, but viewers take the first knot as the edge of the sheet and draw three quarters of a tube
    s.Segment(*s.Bounds())
    nu, nv = s.NbUPoles(), s.NbVPoles()
    ku = [s.UKnot(i) for i in range(1, s.NbUKnots() + 1) for _ in range(s.UMultiplicity(i))]
    kv = [s.VKnot(i) for i in range(1, s.NbVKnots() + 1) for _ in range(s.VMultiplicity(i))]
    n = ET.Element("NurbsTrimmedSurface", uDimension=str(nu), vDimension=str(nv), uOrder=str(s.UDegree() + 1),
                   vOrder=str(s.VDegree() + 1), uKnot=nums(ku), vKnot=nums(kv), solid="false")
    if tess:
        n.set("uTessellation", str(tess[0]))
        n.set("vTessellation", str(tess[1]))
    w = [s.Weight(i, j) for j in range(1, nv + 1) for i in range(1, nu + 1)]
    if s.IsURational() or s.IsVRational():
        n.set("weight", nums(w))
    pts = [c * s.Weight(i, j) for j in range(1, nv + 1) for i in range(1, nu + 1) for c in
           (s.Pole(i, j).X(), s.Pole(i, j).Y(), s.Pole(i, j).Z())]
    ET.SubElement(n, "CoordinateDouble", containerField="controlPoint", point=nums(pts))
    return n


def _curve_node(c: Geom2d_BSplineCurve):
    c.SetNotPeriodic()
    c.Segment(c.FirstParameter(), c.LastParameter())
    k = [c.Knot(i) for i in range(1, c.NbKnots() + 1) for _ in range(c.Multiplicity(i))]
    poles = [(c.Pole(i), c.Weight(i)) for i in range(1, c.NbPoles() + 1)]
    n = ET.Element("NurbsCurve2D", containerField="children", order=str(c.Degree() + 1), knot=nums(k),
                   controlPoint=nums(v * w for p, w in poles for v in (p.X(), p.Y())))
    if len(poles) > 2:                              # screen detail only: how many steps a viewer walks round the bend
        n.set("tessellation", str(12 * (c.NbKnots() - 1)))
    if c.IsRational():
        n.set("weight", nums(c.Weight(i) for i in range(1, c.NbPoles() + 1)))
    return n


def _tess(s):
    """How finely a viewer may draw the face, in steps along u and v. A hint for the screen only: the shape is exact.
    A straight direction needs one step, which is what makes a gear with a thousand faces quick to open."""
    steps = lambda degree, poles, spans: 1 if degree == 1 and poles == 2 else max(12, 8 * spans)
    return steps(s.UDegree(), s.NbUPoles(), s.NbUKnots() - 1), steps(s.VDegree(), s.NbVPoles(), s.NbVKnots() - 1)


class Ids:
    """A number for every edge and corner of a solid, so two faces can say that they share one."""

    def __init__(self):
        self.seen = {}

    def __call__(self, shape):
        same = self.seen.setdefault(shape.HashCode() if hasattr(shape, "HashCode") else hash(shape), [])
        for other, k in same:
            if other.IsSame(shape):
                return k
        self.count = getattr(self, "count", -1) + 1
        same.append((shape, self.count))
        return self.count


def number(shape, edge_id, corner_id):
    """Give every edge and corner its number, in the same order as `face_node` does."""
    for f in explore(shape, TopAbs_FACE):
        fwd = as_face(f.Oriented(TopAbs_FORWARD))
        for _, e, v in (p for loop in _loops(fwd) for p in loop):
            edge_id(e)
            corner_id(v)


def _loops(fwd):
    """The boundary of a face as walks: outer first, each piece starting where the last one ended."""
    outer = BRepTools.OuterWire_s(fwd)
    for w in sorted(explore(fwd, TopAbs_WIRE), key=lambda w: not w.IsSame(outer)):
        pieces = []
        for e in explore(w, TopAbs_EDGE):
            c, a, b = BRep_Tool.CurveOnSurface_s(as_edge(e), fwd)
            bs = Geom2dConvert.CurveToBSplineCurve_s(Geom2d_TrimmedCurve(c, a, b))
            if e.Orientation() == TopAbs_REVERSED:
                bs.Reverse()
            pieces.append((bs, e, TopExp.FirstVertex_s(as_edge(e), True)))
        yield _chain(pieces)


def face_node(face, name, facts, appearance=None, edge_id=None, corner_id=None):
    """One CADFace: the exact surface, its boundary loops (outer first, counter-clockwise), and what it was."""
    kind, numbers = facts
    # the geometry, in the face's own forward sense, so loops keep to the left
    fwd = as_face(face.Oriented(TopAbs_FORWARD))
    s = BRep_Tool.Surface_s(fwd)
    if not isinstance(s, Geom_BSplineSurface):
        umin, umax, vmin, vmax = BRepTools.UVBounds_s(fwd)
        s = GeomConvert.SurfaceToBSplineSurface_s(Geom_RectangularTrimmedSurface(s, umin, umax, vmin, vmax))
    s = Geom_BSplineSurface(s)
    node = ET.Element("CADFace", DEF=name, name=name)
    meta = ET.SubElement(node, "MetadataSet", containerField="metadata", name="cadFace", reference="super-cad/1")
    ET.SubElement(meta, "MetadataString", containerField="value", name="kind", value=f'"{kind}"')
    ET.SubElement(meta, "MetadataBoolean", containerField="value", name="reversed",
                  value="true" if face.Orientation() == TopAbs_REVERSED else "false")
    if numbers:
        ET.SubElement(meta, "MetadataDouble", containerField="value", name="numbers", value=nums(numbers))
    shape = ET.SubElement(node, "Shape", containerField="shape")
    if appearance is not None:
        shape.append(appearance)
    surf = _surface_node(s, _tess(s))
    shape.append(surf)
    walk = []
    for pieces in _loops(fwd):
        loop = ET.SubElement(surf, "Contour2D", containerField="trimmingContour")
        for bs, e, v in pieces:
            loop.append(_curve_node(bs))
            if edge_id:
                walk += [edge_id(e), corner_id(v)]
    if walk:
        ET.SubElement(meta, "MetadataInteger", containerField="value", name="edges", value=" ".join(map(str, walk[0::2])))
        ET.SubElement(meta, "MetadataInteger", containerField="value", name="corners", value=" ".join(map(str, walk[1::2])))
    return node


def _chain(pieces):
    """Boundary pieces in walking order, each starting where the last one ended (on the paper, not in space)."""
    left, out = list(pieces), []
    while left:
        at = out[-1][0].EndPoint() if out else left[0][0].StartPoint()
        best = min(range(len(left)), key=lambda i: left[i][0].StartPoint().Distance(at))
        out.append(left.pop(best))
    return out


def opened(shape, degrees=120):
    """The same solid with no face bending further round than this. Some CAD kernels, monsterTruck among them, want no
    face that closes on itself, and lose their way on one that nearly does. `whole` undoes it."""
    for cut in (ShapeUpgrade_ShapeDivideClosed(shape), None):
        cut = cut or ShapeUpgrade_ShapeDivideAngle(math.radians(degrees), shape)
        cut.Perform()
        shape = cut.Result()
    return shape


def whole(shape):
    """Join neighbouring faces that lie on the same surface."""
    one = ShapeUpgrade_UnifySameDomain(shape, True, True, False)
    one.Build()
    return one.Shape()


def _part(shape, name, prefix, appearance=None):
    facts = [face_facts(as_face(f)) for f in explore(shape, TopAbs_FACE)]
    BRepTools.Clean_s(shape)                         # the conversion crashes on some solids that still carry a drawing mesh
    conv = BRepBuilderAPI_NurbsConvert(shape, True).Shape()
    faces = [as_face(f) for f in explore(conv, TopAbs_FACE)]
    assert len(faces) == len(facts)
    part = ET.Element("CADPart", DEF=prefix, name=name)
    edge_id, corner_id = Ids(), Ids()
    for i, (f, ff) in enumerate(zip(faces, facts)):
        ap = appearance(i, ff) if callable(appearance) else appearance
        part.append(face_node(f, f"{prefix}_f{i}", ff, ap, edge_id, corner_id))
    return part


def part_node(shape, name, prefix=None, appearance=None, split=False):
    """A CADPart holding every face of a solid, with the measured facts a reader can check itself against."""
    if split:
        shape = opened(shape)
    part = _part(shape, name, prefix or name, appearance)
    m = weigh(part)
    meta = ET.Element("MetadataSet", containerField="metadata", name="cadPart", reference="super-cad/1")
    ET.SubElement(meta, "MetadataString", containerField="value", name="unit", value='"mm"')
    for k in ("volume", "area"):
        ET.SubElement(meta, "MetadataDouble", containerField="value", name=k, value=num(m[k]))
    ET.SubElement(meta, "MetadataInteger", containerField="value", name="faces", value=str(len(part)))
    part.insert(0, meta)
    return part


def scene(parts, title, scale=0.001, extra=()):
    """An X3D 4.0 document, lengths in millimetres under one Transform that brings them to X3D's metres."""
    root = ET.Element("X3D", {"profile": "Immersive", "version": "4.0",
                              "xmlns:xsd": "http://www.w3.org/2001/XMLSchema-instance",
                              "xsd:noNamespaceSchemaLocation": "https://www.web3d.org/specifications/x3d-4.0.xsd"})
    head = ET.SubElement(root, "head")
    for c, l in (("CADGeometry", 2), ("NURBS", 4), ("Rendering", 4)):
        ET.SubElement(head, "component", name=c, level=str(l))
    ET.SubElement(head, "meta", name="title", content=title)
    ET.SubElement(head, "meta", name="generator", content="super-cad")
    sc = ET.SubElement(root, "Scene")
    for e in extra:
        sc.append(e)
    t = ET.SubElement(sc, "Transform", DEF="Millimetres", scale=nums([scale] * 3))
    a = ET.SubElement(t, "CADAssembly", DEF="Assembly", name="Assembly")
    for p in parts:
        a.append(p)
    return root


def save(root, path):
    ET.indent(root, " ")
    head = '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE X3D PUBLIC "ISO//Web3D//DTD X3D 4.0//EN" ' \
           '"https://www.web3d.org/specifications/x3d-4.0.dtd">\n'
    with open(path, "w", encoding="utf-8") as f:
        f.write(head + ET.tostring(root, encoding="unicode") + "\n")


# ---------------------------------------------------------------- X3D -> CAD
def _floats(node, key):
    return [float(v) for v in node.get(key, "").replace(",", " ").split()]


def _runs(knots):
    """A knot vector as OpenCASCADE wants it: distinct values and how often each repeats."""
    vals, mult = [], []
    for k in knots:
        if vals and abs(k - vals[-1]) < 1e-12 * max(1.0, abs(k)):
            mult[-1] += 1
        else:
            vals.append(k)
            mult.append(1)
    a, m = Reals(1, len(vals)), Ints(1, len(vals))
    for i, (v, c) in enumerate(zip(vals, mult), 1):
        a.SetValue(i, v)
        m.SetValue(i, c)
    return a, m


def _uniform(n, order):
    """The knot vector X3D assumes when none is written: clamped and even."""
    inner = n - order
    return [0.0] * order + [i / (inner + 1) for i in range(1, inner + 1)] + [1.0] * order


def _surface(node):
    nu, nv = int(node.get("uDimension")), int(node.get("vDimension"))
    ou, ov = int(node.get("uOrder", 3)), int(node.get("vOrder", 3))
    cp = next(c for c in node if c.tag in ("Coordinate", "CoordinateDouble"))
    p, w = _floats(cp, "point"), _floats(node, "weight") or [1.0] * (nu * nv)
    poles, weights = PointGrid(1, nu, 1, nv), RealGrid(1, nu, 1, nv)
    for j in range(nv):
        for i in range(nu):
            k = j * nu + i
            poles.SetValue(i + 1, j + 1, gp_Pnt(*(v / w[k] for v in p[3 * k:3 * k + 3])))
            weights.SetValue(i + 1, j + 1, w[k])
    (ku, mu), (kv, mv) = _runs(_floats(node, "uKnot") or _uniform(nu, ou)), _runs(_floats(node, "vKnot") or _uniform(nv, ov))
    return Geom_BSplineSurface(poles, weights, ku, kv, mu, mv, ou - 1, ov - 1, False, False)


def _curve(node):
    cp = _floats(node, "controlPoint")
    n, order = len(cp) // 2, int(node.get("order", 3))
    w = _floats(node, "weight") or [1.0] * n
    poles, weights = Points2(1, n), Reals(1, n)
    for i in range(n):
        poles.SetValue(i + 1, gp_Pnt2d(cp[2 * i] / w[i], cp[2 * i + 1] / w[i]))
        weights.SetValue(i + 1, w[i])
    k, m = _runs(_floats(node, "knot") or _uniform(n, order))
    return Geom2d_BSplineCurve(poles, weights, k, m, order - 1, False)


def _polyline(node):
    cp = _floats(node, "controlPoint")
    n = len(cp) // 2
    return [_line((cp[2 * i], cp[2 * i + 1]), (cp[2 * i + 2], cp[2 * i + 3])) for i in range(n - 1)]


def _line(a, b):
    poles = Points2(1, 2)
    poles.SetValue(1, gp_Pnt2d(*a))
    poles.SetValue(2, gp_Pnt2d(*b))
    k, m = _runs([0.0, 0.0, 1.0, 1.0])
    return Geom2d_BSplineCurve(poles, k, m, 1, False)


def _is_point(curve, surface, tol):
    """A boundary piece that is a line on the paper and a single point in space, such as the pole of a sphere."""
    a, b = curve.FirstParameter(), curve.LastParameter()
    pts = []
    for i in range(5):
        q = curve.Value(a + (b - a) * i / 4)
        pts.append(surface.Value(q.X(), q.Y()))
    return max(pts[0].Distance(p) for p in pts) < tol


def _meta(node):
    """The plain facts in a node's metadata. Sets inside the set, such as `tolerances`, have readers of their own."""
    out = {}
    for s in [node] if node.tag == "MetadataSet" else node.findall("MetadataSet"):
        for m in s:
            if m.tag != "MetadataSet":
                out[m.get("name")] = m.get("value")
    return out


def _same_run(a, b, s, tol):
    """Two pieces of one boundary that are the same line in space, walked in opposite directions: a seam."""
    for t in (0.0, 0.31, 0.5, 0.77, 1.0):
        p = a.Value(a.FirstParameter() + t * (a.LastParameter() - a.FirstParameter()))
        q = b.Value(b.LastParameter() - t * (b.LastParameter() - b.FirstParameter()))
        if s.Value(p.X(), p.Y()).Distance(s.Value(q.X(), q.Y())) > tol:
            return False
    return True


class Knit:
    """The edges and corners already made. A face that names one another face also names gets the same one."""

    def __init__(self):
        self.edges, self.corners = {}, {}
        self.uses = {}


def _pieces(loop):
    out = []
    for c in loop:
        if c.tag == "NurbsCurve2D":
            out.append(_curve(c))
        elif c.tag == "ContourPolyline2D":
            out += _polyline(c)
    return out


def read_face(node, tol=1e-6, knit=None):
    """A CAD face from one CADFace: the surface, then each loop as edges that share their corners."""
    geom = next(g for g in node.iter("NurbsTrimmedSurface"))
    m = _meta(node)
    names = [int(v) for v in m.get("edges", "").split()] if knit else []
    marks = [int(v) for v in m.get("corners", "").split()] if knit else []
    s = _surface(geom)
    b = BRep_Builder()
    f = TopoDS_Face()
    b.MakeFace(f, s, 1e-7)
    here = TopLoc_Location()
    near = []

    def corner(p, name=None):
        """The corner at p: by its number when the file gives one, otherwise by being in the same place."""
        if name is not None:
            if name not in knit.corners:
                knit.corners[name] = BRepBuilderAPI_MakeVertex(p).Vertex()
            v = knit.corners[name]
            gap = BRep_Tool.Pnt_s(v).Distance(p)
            if gap > BRep_Tool.Tolerance_s(v):
                b.UpdateVertex(v, gap * 1.01 + 1e-9)
            return v
        for q, v in near:
            if p.Distance(q) < tol:
                return v
        near.append((p, BRepBuilderAPI_MakeVertex(p).Vertex()))
        return near[-1][1]

    at = 0
    for loop in geom.findall("Contour2D"):
        w = TopoDS_Wire()
        b.MakeWire(w)
        curves = _pieces(loop)
        n = len(curves)
        name = names[at:at + n] if names else [None] * n
        mark = marks[at:at + n] if names else [None] * n
        at += n
        done = set()
        for i, c in enumerate(curves):
            if i in done:
                continue
            p, q = c.StartPoint(), c.EndPoint()
            v0, v1 = corner(s.Value(p.X(), p.Y()), mark[i]), corner(s.Value(q.X(), q.Y()), mark[(i + 1) % n])
            flat = _is_point(c, s, tol) and (not names or mark[i] == mark[(i + 1) % n])
            if flat:
                twin = None
            elif names:
                twin = next((j for j in range(i + 1, n) if name[j] == name[i]), None)
            else:
                twin = next((j for j in range(i + 1, n) if j not in done and _same_run(c, curves[j], s, tol)), None)
            old = knit.edges.get(name[i]) if names and not flat else None
            if old is not None:                     # the neighbour made this edge: add how it looks on our paper
                e, first = old
                back = c
                if not _along(c, s, first):
                    back = Geom2d_BSplineCurve(c)
                    back.Reverse()
                    sense = TopAbs_REVERSED
                else:
                    sense = TopAbs_FORWARD
                b.UpdateEdge(e, _stretch(back, *BRep_Tool.Range_s(e)), s, here, 1e-7)
                b.Add(w, e.Oriented(sense))
                knit.uses[name[i]] += 1
                continue
            e = TopoDS_Edge()
            b.MakeEdge(e)
            if twin is None:
                b.UpdateEdge(e, c, s, here, tol if flat else 1e-7)
            else:                                   # the seam of a tube: one edge in space, drawn twice on the paper
                other = Geom2d_BSplineCurve(curves[twin])
                other.Reverse()
                b.UpdateEdge(e, c, _stretch(other, c.FirstParameter(), c.LastParameter()), s, here, 1e-7)
            b.Range(e, c.FirstParameter(), c.LastParameter())
            b.Add(e, v0.Oriented(TopAbs_FORWARD))
            b.Add(e, v1.Oriented(TopAbs_REVERSED))
            if flat:
                b.Degenerated(e, True)
            else:
                BRepLib.BuildCurve3d_s(e, 1e-7)
                if names:
                    knit.edges[name[i]] = (e, BRep_Tool.Curve_s(e))
                    knit.uses[name[i]] = 2 if twin is not None else 1
            b.Add(w, e)
            if twin is not None:
                b.Add(w, e.Reversed())
                done.add(twin)
        w.Closed(True)
        b.Add(f, w)
    if m.get("reversed", "false").strip('"') == "true":
        f.Reverse()
    return f, m


def _stretch(c, a, z):
    """The same drawn curve with its parameter running from a to z."""
    f, l = c.FirstParameter(), c.LastParameter()
    if abs(f - a) + abs(l - z) < 1e-14 * max(1.0, abs(a), abs(z)):
        return c
    c = Geom2d_BSplineCurve(c)
    n = c.NbKnots()
    k = Reals(1, n)
    for i in range(1, n + 1):
        k.SetValue(i, a + (c.Knot(i) - f) * (z - a) / (l - f))
    k.SetValue(1, a)
    k.SetValue(n, z)
    c.SetKnots(k)
    return c


def _along(c, s, first):
    """Does this drawn piece run the same way in space as the edge its neighbour made?"""
    curve, a, z = first
    d = lambda t, u: s.Value(c.Value(t).X(), c.Value(t).Y()).Distance(curve.Value(u))
    f, l = c.FirstParameter(), c.LastParameter()
    q = lambda k: (f + k * (l - f), a + k * (z - a))
    same = sum(d(q(k)[0], q(k)[1]) for k in (0.1, 0.3, 0.9))
    opposite = sum(d(q(k)[0], q(1 - k)[1]) for k in (0.1, 0.3, 0.9))
    return same <= opposite


@dataclass
class Part:
    name: str
    shape: object
    facts: list = field(default_factory=list)
    said: dict = field(default_factory=dict)
    faces: list = field(default_factory=list)        # the CAD face made from each CADFace, in the file's order
    edges: dict = field(default_factory=dict)        # the CAD edge behind each number in `edges`
    corners: dict = field(default_factory=dict)


def _sewn(faces, tol):
    """For files that do not number their edges: join faces whose borders lie on each other."""
    sew = BRepBuilderAPI_Sewing(tol)
    for f in faces:
        sew.Add(f)
    sew.Perform()
    shells = [as_shell(s) for s in explore(sew.SewedShape(), TopAbs_SHELL)]
    now = [sew.ModifiedSubShape(f) if sew.IsModifiedSubShape(f) else f for f in faces]
    if not shells and len(faces) == 1:              # a ball or a ring is one face that closes on itself
        shells = [_shell(explore(sew.SewedShape(), TopAbs_FACE))]
    return shells, now, sew.NbFreeEdges()


def _shell(faces):
    b, sh = BRep_Builder(), TopoDS_Shell()
    b.MakeShell(sh)
    for f in faces:
        b.Add(sh, f)
    sh.Closed(True)
    return sh


def _knitted(faces, knit):
    """For files that do: the faces already share their edges, so gather them into connected shells."""
    for e, _ in knit.edges.values():
        BRepLib.SameParameter_s(e, 1e-7)
    group = list(range(len(faces)))

    def root(i):
        while group[i] != i:
            group[i] = group[group[i]]
            i = group[i]
        return i
    owner = {}
    for i, f in enumerate(faces):
        for e in explore(f, TopAbs_EDGE):
            if not BRep_Tool.Degenerated_s(as_edge(e)):
                group[root(i)] = root(owner.setdefault(hash(e), i))
    shells = [_shell([f for i, f in enumerate(faces) if root(i) == r]) for r in sorted({root(i) for i in range(len(faces))})]
    return shells, faces, sum(1 for n in knit.uses.values() if n != 2)


def read_part(node, tol=1e-4, analytic=True, numbered=True) -> Part:
    """Rebuild the solid: every face from its own node, joined along shared edges."""
    cad = list(node.iter("CADFace"))
    knit = Knit() if numbered and all("edges" in _meta(c) for c in cad) else None
    got = [read_face(c, knit=knit) for c in cad]
    faces, facts = [f for f, _ in got], [m for _, m in got]
    shells, now, loose = _knitted(faces, knit) if knit else _sewn(faces, tol)
    if not shells:
        raise ValueError(f"{node.get('name')}: the faces did not close into a shell")
    if len(shells) == 1:
        shape = ShapeFix_Solid().SolidFromShell(shells[0])
    else:                                           # one outside skin and the skins of the hollows inside it
        size = lambda sh: abs(rough(ShapeFix_Solid().SolidFromShell(sh))["volume"])
        b, shape = BRep_Builder(), TopoDS_Solid()
        b.MakeSolid(shape)
        for sh in sorted(shells, key=size, reverse=True):
            b.Add(shape, sh)
    said = {}
    for m in node.findall("MetadataSet"):
        said.update(_meta(m))
    mended = False
    lines = {k: e for k, (e, _) in knit.edges.items()} if knit else {}
    dots = dict(knit.corners) if knit else {}
    if not BRepCheck_Analyzer(shape).IsValid():
        fix = ShapeFix_Shape(shape)
        fix.Perform()
        if BRepCheck_Analyzer(fix.Shape()).IsValid():
            shape, mended = fix.Shape(), True
            now = [fix.Context().Apply(f) for f in now]
            lines = {k: fix.Context().Apply(e) for k, e in lines.items()}
            dots = {k: fix.Context().Apply(v) for k, v in dots.items()}
    back = 0
    if analytic:
        from .restore import restore

        def facts_of(face):
            m = next((m for f, m in zip(now, facts) if f.IsSame(face)), {"kind": "nurbs"})
            numbers = [float(v) for v in m.get("numbers", "").split()]
            return m["kind"].strip('"') if numbers else "nurbs", numbers
        shape, back, pairs = restore(shape, facts_of)
        if pairs:
            new = {}
            for a, b in pairs:
                new.setdefault(hash(a), []).append((a, b))
            swap = lambda s: next((b.Oriented(s.Orientation()) for a, b in new.get(hash(s), []) if a.IsSame(s)), s)
            now, lines = [swap(f) for f in now], {k: swap(e) for k, e in lines.items()}
    return Part(node.get("name"), shape, facts, {"free_edges": loose, "analytic_faces": back, "mended": mended, **said}, now, lines, dots)


def load(path, **how) -> list[Part]:
    return [read_part(p, **how) for p in ET.parse(path).getroot().iter("CADPart") if not p.get("USE")]
