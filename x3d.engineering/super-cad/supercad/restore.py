"""Give a rebuilt solid its machinist's shapes back: a cylinder that was written as a NURBS becomes a cylinder again.

A NURBS cylinder is the same surface to the last digit, but a CAM program looks for the word "cylinder" to find the hole
it has to drill. Every CADFace says what it was (kind and numbers), so the reader can put the plane, cylinder, cone,
sphere or torus back. The result is only used if it is a valid solid with the same area; if not, the NURBS version stays.
"""
from __future__ import annotations

from nanocct.BRep import BRep_Builder, BRep_Tool
from nanocct.BRepCheck import BRepCheck_Analyzer
from nanocct.Geom import (Geom_ConicalSurface, Geom_CylindricalSurface, Geom_Plane, Geom_SphericalSurface,
                          Geom_ToroidalSurface)
from nanocct.GeomConvert import GeomConvert_CurveToAnaCurve
from nanocct.gp import gp_Ax3, gp_Dir, gp_Pnt
from nanocct.ShapeFix import ShapeFix_Edge, ShapeFix_Face
from nanocct.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_FORWARD, TopAbs_SHELL, TopAbs_VERTEX, TopAbs_WIRE
from nanocct.TopLoc import TopLoc_Location
from nanocct.TopoDS import (Edge as as_edge, Face as as_face, TopoDS_Edge, TopoDS_Face, TopoDS_Shell, TopoDS_Solid,
                            TopoDS_Wire, Vertex as as_vertex)

from .exact import explore, rough


def surface_of(kind, n):
    ax = gp_Ax3(gp_Pnt(*n[0:3]), gp_Dir(*n[3:6]), gp_Dir(*n[6:9]))
    if n[9]:
        ax.YReverse()
    return {"plane": lambda: Geom_Plane(ax), "cylinder": lambda: Geom_CylindricalSurface(ax, n[10]),
            "cone": lambda: Geom_ConicalSurface(ax, n[11], n[10]), "sphere": lambda: Geom_SphericalSurface(ax, n[10]),
            "torus": lambda: Geom_ToroidalSurface(ax, n[10], n[11])}[kind]()


def restore(solid, facts_of, tol=1e-6):
    """`facts_of(face)` gives (kind, numbers). Returns (solid, how many faces are analytic again)."""
    b, here = BRep_Builder(), TopLoc_Location()
    edges = []                                                          # (old edge, new edge)

    def new_edge(old):
        for o, n in edges:
            if o.IsSame(old):
                return n
        c, a, z = BRep_Tool.Curve_s(old)
        done, ana, a2, z2 = GeomConvert_CurveToAnaCurve(c).ConvertToAnalytical(tol, a, z)
        if done and ana is not None:
            c, a, z = ana, a2, z2
        e = TopoDS_Edge()
        b.MakeEdge(e, c, tol)
        b.Range(e, a, z)
        for v in explore(old.Oriented(TopAbs_FORWARD), TopAbs_VERTEX):
            b.Add(e, as_vertex(v))
        edges.append((old, e))
        return e

    count, so = 0, TopoDS_Solid()
    b.MakeSolid(so)
    todo = [(sh, as_face(f)) for sh in explore(solid, TopAbs_SHELL) for f in explore(sh, TopAbs_FACE)]
    skins = {}
    for skin, f in todo:
        kind, numbers = facts_of(f)
        fwd = as_face(f.Oriented(TopAbs_FORWARD))
        g = TopoDS_Face()
        ana = kind != "nurbs"
        s = surface_of(kind, numbers) if ana else BRep_Tool.Surface_s(fwd)
        count += ana
        b.MakeFace(g, s, 1e-7)
        for w in explore(fwd, TopAbs_WIRE):
            nw, seen = TopoDS_Wire(), []
            b.MakeWire(nw)
            for e in explore(w, TopAbs_EDGE):
                e = as_edge(e)
                if BRep_Tool.Degenerated_s(e):
                    continue
                n = new_edge(e)
                seam = sum(1 for x in explore(w, TopAbs_EDGE) if x.IsSame(e)) > 1
                if not any(n.IsSame(x) for x in seen):
                    seen.append(n)
                    if kind != "plane":
                        ShapeFix_Edge().FixAddPCurve(n, s, here, seam)
                b.Add(nw, n.Oriented(e.Orientation()))
            nw.Closed(True)
            b.Add(g, nw)
        if kind != "plane":
            fix = ShapeFix_Face(g)
            fix.Perform()
            g = as_face(fix.Face())
        skins.setdefault(hash(skin), []).append(g.Oriented(f.Orientation()))
    for faces in skins.values():
        sh = TopoDS_Shell()
        b.MakeShell(sh)
        for g in faces:
            b.Add(sh, g)
        sh.Closed(True)
        b.Add(so, sh)
    m, was = rough(so), rough(solid)
    if BRepCheck_Analyzer(so).IsValid() and abs(m["area"] - was["area"]) < 1e-5 * was["area"] and abs(m["volume"] - was["volume"]) < 1e-5 * abs(was["volume"]):
        return so, count
    return solid, 0
