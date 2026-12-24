"""Does it still go together when every part is at its worst? Worked out from the shapes and their tolerances alone.

`stack.py` does it for the gearbox.

Nobody lists the fits. They are found: wherever a face of one part looks at a face of another across a small gap, the
two can touch, and that is a contact. Each contact says one simple thing: moving the parts may not close this gap.

The worst case. Give every surface its whole allowance outwards, so that each part is as fat as it may be. If parts that
fat can be placed without overlap, every set of parts within tolerance can be, because each real part lies inside its fat
twin. And the fat parts are themselves allowed, so if they do not go together, some allowed set does not either.

The search. Parts may shift and tilt a little to make room, as they do in your hands. Finding the placement that leaves
the most room is a linear programme: one unknown for the room, six for every loose part, one row per contact. What it
gives back besides the answer is the proof: the few contacts that hold each other in a ring and cannot all have room.
That ring is what a tolerance engineer calls the chain, found here by arithmetic and not by eye.
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from multiprocessing import get_context

import numpy as np
from nanocct.Bnd import Bnd_Box
from nanocct.BRep import BRep_Tool
from nanocct.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
from nanocct.BRepBndLib import BRepBndLib
from nanocct.BRepExtrema import BRepExtrema_DistShapeShape
from nanocct.BRepTools import BRepTools
from nanocct.BRepTopAdaptor import BRepTopAdaptor_FClass2d
from nanocct.GeomAPI import GeomAPI_ProjectPointOnSurf
from nanocct.GeomLProp import GeomLProp_SLProps
from nanocct.gp import gp_Pnt, gp_Pnt2d
from nanocct.TopAbs import TopAbs_IN, TopAbs_ON, TopAbs_REVERSED
from nanocct.TopoDS import Wire as as_wire
from scipy.optimize import linprog
from scipy.sparse import csr_matrix, hstack, identity, vstack
from shapely import MultiPolygon, Polygon
from shapely.ops import unary_union

from . import exact

REACH = 1.6                                          # mm. Faces further apart than this are not a fit
ROUND = 16                                           # directions in which a pin can touch its hole


@dataclass
class Contact:
    a: str                                           # part and feature on one side
    fa: str
    b: str
    fb: str
    p: np.ndarray                                    # where, on a
    q: np.ndarray                                    # and on b
    n: np.ndarray                                    # from a to b
    gap: float


@dataclass
class Feature:
    """The faces of a part that are one thing to a machinist: a hole, a flat, the teeth."""
    part: str
    name: str
    kind: str                                        # hole, shaft, flat, teeth, other
    faces: list = field(default_factory=list)
    size: float | None = None                        # a diameter
    axis: tuple | None = None


# ---------------------------------------------------------------- what the parts are made of
def _unit(v):
    return v / np.linalg.norm(v)


def _normal(face, p):
    """The outward normal of a face at the point on it nearest to p."""
    s = BRep_Tool.Surface_s(face)
    u, v = GeomAPI_ProjectPointOnSurf(p, s).LowerDistanceParameters()
    q = GeomLProp_SLProps(s, u, v, 1, 1e-9)
    if not q.IsNormalDefined():
        return None
    d = q.Normal()
    n = np.array([d.X(), d.Y(), d.Z()])
    return -n if face.Orientation() == TopAbs_REVERSED else n


class Skin:
    """One part's faces with what the search needs to know about each."""

    def __init__(self, name, shape):
        self.name = name
        self.faces = [exact.as_face(f) for f in exact.explore(shape, exact.TopAbs_FACE)]
        self.facts = [exact.face_facts(f) for f in self.faces]
        self.box = []
        for f in self.faces:
            b = Bnd_Box()
            BRepBndLib.AddOptimal_s(f, b, False, False)
            x = b.Get()
            self.box.append((np.array([x.Xmin, x.Ymin, x.Zmin]), np.array([x.Xmax, x.Ymax, x.Zmax])))
        self.dots = [self._dots(f) for f in self.faces]
        self.stride = [0.2 + 0.35 * float(np.linalg.norm(hi - lo)) for lo, hi in self.box]
        self.features, self.of = {}, {}
        teeth = self._teeth()
        for i, (kind, n) in enumerate(self.facts):
            p, z = (np.array(n[:3]), np.array(n[3:6])) if n else (None, None)
            if i in teeth:
                key, word, k = ("teeth",), "teeth", "teeth"
            elif kind == "cylinder":
                hollow = self._hollow(i)
                foot = p - z * (p @ z)
                key = ("hole" if hollow else "shaft", round(n[10], 6), *np.round(foot, 4) + 0.0, *np.round(np.abs(z), 4))
                word = f"{'hole' if hollow else 'outside'} \u2300{2 * n[10]:.4g}"
                k = "hole" if hollow else "shaft"
            elif kind == "plane":
                out = z * (-1 if self.faces[i].Orientation() == TopAbs_REVERSED else 1) * (-1 if n[9] else 1)
                key = ("flat", *np.round(out, 5) + 0.0, round(float(p @ out), 5))
                ax = int(np.argmax(np.abs(out)))
                word = f"face {'xyz'[ax]}={float(p[ax]):.4g}" if abs(out[ax]) > 0.9999 else f"slanted face {i}"
                k = "flat"
            elif kind == "cone":
                axis = p - z * (p @ z)
                tip = float(p @ z) - n[10] / math.tan(n[11])
                key, word, k = ("cone", *np.round(axis, 4) + 0.0, *np.round(z, 4) + 0.0, round(tip, 4), round(n[11], 6)), f"cone at z={p[2]:.4g}", "other"
            else:
                key, word, k = (kind, i), f"{kind} {i}", "other"
            f = self.features.get(key)
            if f is None:
                f = self.features[key] = Feature(name, word, k, size=2 * n[10] if kind == "cylinder" else None)
            f.faces.append(i)
            self.of[i] = f
        # holes of one size in different places need names of their own
        seen = defaultdict(list)
        for key, f in self.features.items():
            seen[f.name].append((key, f))
        for name, same in seen.items():
            if len(same) > 1:
                for key, f in same:
                    where = key[2:5] if f.kind in ("hole", "shaft") else None
                    f.name = f"{name} at ({', '.join(f'{v:.3g}' for v in where[:2])})" if where else f"{name} #{f.faces[0]}"

    def _teeth(self):
        """The faces that make up a toothed outline: the curved flanks, and every wall that hangs on to them side by side
        (tips, roots and their corners). A part with fewer than twelve flanks has no teeth."""
        flanks = {i for i, (k, _) in enumerate(self.facts) if k == "nurbs"}
        if len(flanks) < 12:
            return set()
        upright = {i for i, (_, n) in enumerate(self.dots) if len(n) and np.abs(n[:, 2]).max() < 1e-6}
        lines = defaultdict(list)
        for i in upright:
            for e in exact.explore(self.faces[i], exact.TopAbs_EDGE):
                c = BRepAdaptor_Curve(exact.as_edge(e))
                p, q = c.Value(c.FirstParameter()), c.Value(c.LastParameter())
                if math.hypot(p.X() - q.X(), p.Y() - q.Y()) < 1e-6:
                    lines[(round(p.X(), 4), round(p.Y(), 4))].append(i)
        out, todo = set(), [i for i in flanks if i in upright]
        beside = defaultdict(set)
        for same in lines.values():
            for i in same:
                beside[i] |= set(same)
        while todo:
            i = todo.pop()
            if i not in out:
                out.add(i)
                todo += beside[i]
        return out

    @staticmethod
    def _dots(f, n=7, m=4):
        """A few points on a face with their outward normals: enough to see which way it looks."""
        s, flip = BRep_Tool.Surface_s(f), -1 if f.Orientation() == TopAbs_REVERSED else 1
        u0, u1, v0, v1 = BRepTools.UVBounds_s(f)
        pts, out = [], []
        for u in np.linspace(u0, u1, n):
            for v in np.linspace(v0, v1, m):
                q = GeomLProp_SLProps(s, float(u), float(v), 1, 1e-9)
                if q.IsNormalDefined():
                    p, d = q.Value(), q.Normal()
                    pts.append((p.X(), p.Y(), p.Z()))
                    out.append((flip * d.X(), flip * d.Y(), flip * d.Z()))
        return np.array(pts), np.array(out)

    def _hollow(self, i):
        """Is this tube the inside of a hole? Its outward normal then points at its own axis."""
        f, n = self.faces[i], self.facts[i][1]
        u0, u1, v0, v1 = BRepTools.UVBounds_s(f)
        p = BRepAdaptor_Surface(f).Value((u0 + u1) / 2, (v0 + v1) / 2)
        out = _normal(f, p)
        foot = np.array([p.X(), p.Y(), p.Z()]) - np.array(n[:3])
        return float(out @ foot) < 0

    def outward(self, i):
        n = self.facts[i][1]
        return np.array(n[3:6]) * (-1 if self.faces[i].Orientation() == TopAbs_REVERSED else 1) * (-1 if n[9] else 1)

    def outline(self, i, e1, e2):
        """A flat face as a polygon on the axes e1 and e2."""
        rings = []
        fwd = exact.as_face(self.faces[i].Oriented(exact.TopAbs_FORWARD))
        for w in exact.explore(fwd, exact.TopAbs_WIRE):
            pts = []
            for _, e, _ in next(iter(exact._loops(_only(fwd, w)))):
                c = BRepAdaptor_Curve(exact.as_edge(e))
                a, b = c.FirstParameter(), c.LastParameter()
                steps = 1 if "Line" in str(c.GetType()) else 24
                run = [c.Value(a + (b - a) * k / steps) for k in range(steps + 1)]
                if e.Orientation() == TopAbs_REVERSED:
                    run.reverse()
                pts += [(p.X() * e1[0] + p.Y() * e1[1] + p.Z() * e1[2], p.X() * e2[0] + p.Y() * e2[1] + p.Z() * e2[2]) for p in run[:-1]]
            if len(pts) > 2:
                rings.append(Polygon(pts).buffer(0))
        rings.sort(key=lambda r: -r.area)
        return rings[0].difference(unary_union(rings[1:])) if len(rings) > 1 else rings[0]


def _only(face, wire):
    """The same flat face with one of its loops, so that each loop can be walked by itself."""
    from nanocct.BRepBuilderAPI import BRepBuilderAPI_MakeFace
    return BRepBuilderAPI_MakeFace(BRep_Tool.Surface_s(face), as_wire(wire), False).Face()


# ---------------------------------------------------------------- where they can touch
def _covers(face, u, v):
    where = BRepTopAdaptor_FClass2d(face, 1e-6).Perform(gp_Pnt2d(u, v))
    return where in (TopAbs_IN, TopAbs_ON)


def _tube(A, i, B, j):
    """A pin in a hole. The gap is the same all round, so ask at each end and in every direction both faces cover."""
    (_, m), (_, n) = A.facts[i], B.facts[j]
    pin, hole = (A, i, m), (B, j, n)
    if A.of[i].kind == B.of[j].kind:
        return []
    if A.of[i].kind == "hole":
        pin, hole = hole, pin
    P, z = np.array(pin[2][:3]), np.array(pin[2][3:6])
    H, w = np.array(hole[2][:3]), np.array(hole[2][3:6])
    if abs(abs(z @ w) - 1) > 1e-9:
        return []
    off = (P - H) - z * ((P - H) @ z)
    room = hole[2][10] - pin[2][10]
    if room < -0.2 or room > REACH or np.linalg.norm(off) > REACH:
        return []
    span = [sorted((float(box @ z) for box in _corners(s.box[k]))) for s, k, _ in (pin, hole)]
    lo, hi = max(span[0][0], span[1][0]), min(span[0][-1], span[1][-1])
    if hi - lo < 0.2:
        return []
    out = []
    x = np.array(pin[2][6:9])
    y = np.cross(z, x)
    for k in range(ROUND):
        d = math.cos(2 * math.pi * k / ROUND) * x + math.sin(2 * math.pi * k / ROUND) * y
        there = []
        for (s, f, n), base in ((pin, P), (hole, H)):
            hx, hz = np.array(n[6:9]), np.array(n[3:6])
            hy = np.cross(hz, hx) * (-1 if n[9] else 1)
            u = math.atan2(d @ hy, d @ hx)
            u0, u1, v0, v1 = BRepTools.UVBounds_s(s.faces[f])
            u += 2 * math.pi * math.ceil((u0 - 1e-9 - u) / (2 * math.pi))
            v = (P + z * ((lo + hi) / 2 - P @ z) - base) @ hz
            there.append(u <= u1 + 1e-9 and _covers(s.faces[f], u, v))
        if all(there):
            for h in (lo + 0.02 * (hi - lo), hi - 0.02 * (hi - lo)):
                at = P + z * (h - P @ z)
                p, q = at + d * pin[2][10], at - off + d * hole[2][10]
                out.append(Contact(pin[0].name, pin[0].of[pin[1]].name, hole[0].name, hole[0].of[hole[1]].name, p, q, d, float((q - p) @ d)))
    return out


def _corners(box):
    lo, hi = box
    return [np.array([(lo, hi)[a][0], (lo, hi)[b][1], (lo, hi)[c][2]]) for a in (0, 1) for b in (0, 1) for c in (0, 1)]


def _flats(A, i, B, j):
    """Two flat faces looking at each other: a contact at every corner of the patch where they overlap."""
    n, m = A.outward(i), B.outward(j)
    if n @ m > -1 + 1e-9:
        return []
    p, q = np.array(A.facts[i][1][:3]), np.array(B.facts[j][1][:3])
    gap = float((q - p) @ n)
    if gap < -0.2 or gap > REACH:
        return []
    e1 = _unit(np.cross(n, [0, 0, 1.0]) if abs(n[2]) < 0.9 else np.cross(n, [0, 1.0, 0]))
    e2 = np.cross(n, e1)
    both = A.outline(i, e1, e2).intersection(B.outline(j, e1, e2))
    if both.is_empty or both.area < 0.05:
        return []
    hull = (MultiPolygon([g for g in getattr(both, "geoms", [both]) if g.geom_type == "Polygon"])).convex_hull.simplify(0.05)
    pts = list(hull.exterior.coords)[:-1]
    pts = pts[::max(1, len(pts) // 8)]
    return [Contact(A.name, A.of[i].name, B.name, B.of[j].name, x + n * (p @ n), x + n * (q @ n), n, gap)
            for x in (e1 * a + e2 * b for a, b in pts)]


def _facing(A, i, B, j):
    """Can these two faces look at each other at all? A quick no saves the kernel a slow search."""
    (p, n), (q, m) = A.dots[i], B.dots[j]
    if not len(p) or not len(q):
        return True
    apart = np.linalg.norm(p[:, None] - q[None], axis=2)
    return bool(np.any((n @ m.T < -0.3) & (apart < REACH + A.stride[i] + B.stride[j])))


def _near(A, i, B, j):
    """Any other two faces: the place where they come closest, if they look at each other there."""
    if not _facing(A, i, B, j):
        return []
    d = BRepExtrema_DistShapeShape(A.faces[i], B.faces[j])
    if not d.IsDone() or d.Value() > REACH:
        return []
    P, Q = d.PointOnShape1(1), d.PointOnShape2(1)
    p, q = (np.array([v.X(), v.Y(), v.Z()]) for v in (P, Q))
    na, nb = _normal(A.faces[i], P), _normal(B.faces[j], Q)
    n = (q - p) / d.Value() if d.Value() > 1e-7 else na
    if na is None or nb is None or n @ na < 0.8 or n @ nb > -0.8:
        return []
    make = lambda s: Contact(A.name, A.of[i].name, B.name, B.of[j].name, p + s, q + s, n, d.Value())
    # upright walls touch along a line: ask at both of its ends
    ax = int(np.argmin(np.abs(n)))
    if abs(n[ax]) < 1e-6 and abs(na[ax]) < 1e-6 and abs(nb[ax]) < 1e-6:
        lo, hi = max(A.box[i][0][ax], B.box[j][0][ax]), min(A.box[i][1][ax], B.box[j][1][ax])
        if hi - lo < 0.2:                            # one above the other: they pass, and the flat ends do the touching
            return []
        e = np.eye(3)[ax]
        ok = []
        for h in np.linspace(lo + 0.02 * (hi - lo), hi - 0.02 * (hi - lo), 7):       # where both walls are really there
            where = _where(A.faces[i], p + e * (h - p[ax])), _where(B.faces[j], q + e * (h - q[ax]))
            if where[0] and where[1] and 2 in where:
                ok.append(h)
        return [make(e * (h - p[ax])) for h in {min(ok), max(ok)}] if ok else []
    return [make(np.zeros(3))] if 2 in (_where(A.faces[i], p), _where(B.faces[j], q)) else []


def _where(face, p):
    """2 on the face, 1 on its rim, 0 beside it. Two rims that pass each other are not a contact."""
    u, v = GeomAPI_ProjectPointOnSurf(gp_Pnt(*map(float, p)), BRep_Tool.Surface_s(face)).LowerDistanceParameters()
    return {TopAbs_IN: 2, TopAbs_ON: 1}.get(BRepTopAdaptor_FClass2d(face, 1e-6).Perform(gp_Pnt2d(u, v)), 0)


def _between(A, B):
    la, ha = (np.array([x[k] for x in A.box]) for k in (0, 1))
    lb, hb = (np.array([x[k] for x in B.box]) for k in (0, 1))
    close = np.all((la[:, None] - REACH < hb[None]) & (lb[None] - REACH < ha[:, None]), axis=2)
    out = []
    for i, j in zip(*np.nonzero(close)):
        ka, kb = A.facts[i][0], B.facts[j][0]
        if ka == kb == "plane":
            out += _flats(A, i, B, j)
        elif ka == kb == "cylinder" and {A.of[i].kind, B.of[j].kind} == {"hole", "shaft"}:
            out += _tube(A, i, B, j) or _near(A, i, B, j)
        else:
            out += _near(A, i, B, j)
    return out


_skins = []


def _task(ab):
    return _between(_skins[ab[0]], _skins[ab[1]])


def contacts(skins, workers=4):
    """Every place where two parts can touch."""
    global _skins
    _skins = skins
    size = lambda ab: -len(skins[ab[0]].faces) * len(skins[ab[1]].faces)
    pairs = sorted(((a, b) for a in range(len(skins)) for b in range(a + 1, len(skins))), key=size)
    if workers < 2:
        return [c for ab in pairs for c in _task(ab)]
    with get_context("fork").Pool(workers) as pool:          # forked, because CAD shapes cannot be sent between processes
        return [c for got in pool.imap(_task, pairs, chunksize=1) for c in got]


# ---------------------------------------------------------------- how proud a surface may stand
def allowances(name, skin, rules):
    """{(part, feature): (most, least)}: how far each surface may stand proud of its drawing, and how far shy, in mm.
    A rule on the feature itself wins over the rule for the whole part."""
    general = next((r for r in rules if r.kind == "ProfileOfSurface" and r.faces == ["WholePart"]), None)
    out = {}
    at = {f: int(f.rsplit("_f", 1)[1]) for r in rules for f in r.faces if "_f" in f}
    for f in skin.features.values():
        got = (general.zone / 2, -general.zone / 2) if general else None
        for r in rules:
            if not any(at.get(x) in f.faces for x in r.faces):
                continue
            if r.kind == "SizeDiameter" and r.allowed and f.size:
                lo, hi = (v / 2 + (r.nominal - f.size) / 2 for v in r.allowed)
                got = (-lo, -hi) if f.kind == "hole" else (hi, lo)
            elif r.kind == "SizeThickness" and r.allowed and f.kind == "flat":
                # two flats looking away from each other are a tab, two that face each other are a slot
                i = f.faces[0]
                j = next(at[x] for x in r.faces if at[x] not in f.faces)
                across = (np.array(skin.facts[j][1][:3]) - np.array(skin.facts[i][1][:3])) @ skin.outward(i)
                lo, hi = (v / 2 + (r.nominal - abs(across)) / 2 for v in r.allowed)
                got = (-lo, -hi) if across > 0 else (hi, lo)
            elif r.kind == "ProfileOfSurface":
                got = (r.zone / 2, -r.zone / 2)
        if got is None:
            raise ValueError(f"{name}: nothing says how wrong {f.name} may be")
        out[(name, f.name)] = got
    return out


# ---------------------------------------------------------------- the linear programme
class Machine:
    """Parts, their contacts, and how far each surface may stand proud."""

    def __init__(self, parts, fixed, together=(), found=None):
        """`parts` is {name: solid}. `fixed` never moves. `together` lists groups that move as one piece."""
        self.skins = {n: Skin(n, s) for n, s in parts.items()}
        self.fixed = fixed
        lead = {n: g[0] for g in together for n in g}
        self.body = {n: lead.get(n, n) for n in parts}
        self.found = found if found is not None else contacts(list(self.skins.values()))
        self.found = [c for c in self.found if self.body[c.a] != self.body[c.b]]
        self.loose = sorted({self.body[n] for n in parts} - {self.body[fixed]})
        self.column = {b: 1 + 6 * k for k, b in enumerate(self.loose)}
        self.gap = np.array([c.gap for c in self.found])
        rows, cols, vals = [], [], []
        for r, c in enumerate(self.found):
            for part, at, sign in ((c.b, c.q, 1.0), (c.a, c.p, -1.0)):
                k = self.column.get(self.body[part])
                if k is not None:
                    turn = np.cross(at, c.n) / 30.0          # a turn is counted by what it moves 30 mm out
                    for i, v in enumerate((*(sign * c.n), *(sign * turn))):
                        if v:
                            rows.append(r)
                            cols.append(k + i)
                            vals.append(v)
        self.A = csr_matrix((vals, (rows, cols)), shape=(len(self.found), 1 + 6 * len(self.loose)))
        ones = csr_matrix((np.ones(len(self.found)), (np.arange(len(self.found)), np.zeros(len(self.found), int))), shape=self.A.shape)
        self.up = ones - self.A

    def shrink(self, grow):
        """How much every gap loses when each feature stands proud by `grow[(part, feature)]`, or a number for all."""
        g = (lambda p, f: grow) if isinstance(grow, (int, float)) else (lambda p, f: grow.get((p, f), 0.0))
        return np.array([g(c.a, c.fa) + g(c.b, c.fb) for c in self.found])

    def room(self, gaps):
        """The best placement: the smallest gap made as large as it can be. Returns (room, placement, ring).
        The ring is [(contact, share)]: the contacts that hold each other, and how the blame divides."""
        n = self.A.shape[1]
        cost = np.zeros(n)
        cost[0] = -1.0
        r = linprog(cost, A_ub=self.up, b_ub=gaps, bounds=[(None, 1.0)] + [(-4.0, 4.0)] * (n - 1), method="highs")
        if r.status != 0:
            raise RuntimeError(r.message)
        share = -r.ineqlin.marginals
        return float(r.x[0]), r.x[1:].reshape(-1, 6), [(k, float(share[k])) for k in np.nonzero(share > 1e-7)[0]]

    def rest(self, gaps, room):
        """Of all placements with this much room, the one that moves the parts least. Many are equally good to the first
        search, and some of those spin a gear by ten degrees, where a straight-line picture of the teeth no longer holds."""
        n = self.A.shape[1] - 1
        A = self.A[:, 1:]
        i = identity(n, format="csr")
        r = linprog(np.r_[np.zeros(n), np.ones(n)], A_ub=vstack([hstack([-A, csr_matrix((A.shape[0], n))]), hstack([i, -i]), hstack([-i, -i])]).tocsr(),
                    b_ub=np.r_[gaps - room, np.zeros(2 * n)], bounds=[(-4.0, 4.0)] * n + [(0.0, 4.0)] * n, method="highs")
        if r.status != 0:
            raise RuntimeError(r.message)
        return r.x[:n].reshape(-1, 6)

    def judge(self, grow, need=0.0, most=60):
        """Every ring that is short of room, worst first. After one is found it is given the room it lacks, and the
        search goes on, so that one bad fit does not hide the others."""
        honest = self.gap - self.shrink(grow)
        gaps, out = honest.copy(), []
        first = None
        pair = [tuple(sorted(((c.a, c.fa), (c.b, c.fb)))) for c in self.found]
        for _ in range(most):
            t, x, ring = self.room(gaps)
            first = (t, x) if first is None else first
            if t >= need - 1e-9:
                break
            blame, met = defaultdict(float), defaultdict(float)
            for k, s in ring:
                met[pair[k]] += s
                for side in pair[k]:
                    blame[side] += s
            out.append({"room": t, "blame": dict(blame), "touching": dict(met), "honest": float(sum(s * honest[k] for k, s in ring))})
            for k in range(len(pair)):
                if pair[k] in met:
                    gaps[k] += need - t + 1e-6
        return {"room": first[0], "placement": dict(zip(self.loose, first[1])), "rings": out}

    def mend(self, grow, need, price):
        """The least to change so that everything has `need` of room at its worst. `price(part, feature)` gives a group
        and a price per mm for a surface that may be cut back, or None for one that may not. Features in one group are cut
        back together. Returns {group: mm}: a linear programme again, fed with one ring at a time until none is short."""
        tag = {}
        for c in self.found:
            for side in ((c.a, c.fa), (c.b, c.fb)):
                if side not in tag:
                    tag[side] = price(*side)
        groups = {g[0]: g[1] for g in tag.values() if g}
        names = sorted(groups)
        rows, least = [], []
        back = dict.fromkeys(names, 0.0)
        for _ in range(40):
            now = {side: grow.get(side, 0.0) - (back[g[0]] if g else 0.0) for side, g in tag.items()}
            rings = self.judge(now, need)["rings"]
            if not rings:
                return {g: v for g, v in back.items() if v > 1e-9}
            for r in rings:
                share = defaultdict(float)
                for side, b in r["blame"].items():
                    if tag[side]:
                        share[tag[side][0]] += b
                if not share:
                    raise ValueError(f"no allowed change helps here: {sorted(r['blame'])}")
                rows.append([-share[n] for n in names])
                least.append(-(need + 1e-5 - r["honest"] + sum(share[n] * back[n] for n in names)))
            # equally cheap ways exist; a small charge on the largest change spreads the work
            level = np.c_[np.eye(len(names)), -np.ones(len(names))]
            r = linprog([groups[n] for n in names] + [0.1], A_ub=np.vstack([np.c_[rows, np.zeros(len(rows))], level]), b_ub=[*least, *[0.0] * len(names)],
                        bounds=[(0, None)] * (len(names) + 1), method="highs")
            if r.status != 0:
                raise ValueError("no allowed change makes it fit")
            back = dict(zip(names, map(float, r.x)))
        raise RuntimeError("the changes did not settle")

    def play(self, grow, turn, hold, glued=(), axis=(0, 0, 1)):
        """How far `turn` can swing about an axis while `hold` does not turn, in degrees: the lost motion you feel.
        `glued` pairs keep the place they have to each other. Infinite when nothing stops the turn, None when the parts
        do not go together in the first place."""
        gaps = self.gap - self.shrink(grow)
        stuck = {frozenset(self.body[x] for x in g) for g in glued}
        gaps[[k for k, c in enumerate(self.found) if frozenset((self.body[c.a], self.body[c.b])) in stuck]] = 99.0
        n = self.A.shape[1]
        ends = []
        bounds = [(0.0, 0.0)] + [(-12.0, 12.0)] * (n - 1)
        for part in hold:
            k = self.column[self.body[part]]
            bounds[k + 3:k + 6] = [(0.0, 0.0) if v else (-12.0, 12.0) for v in axis]
        same = np.zeros((0, n))
        for a, b in glued:
            tie = np.zeros((6, n))
            for part, sign in ((a, 1.0), (b, -1.0)):
                tie[:, self.column[self.body[part]]:][:, :6] = sign * np.eye(6)
            same = np.vstack([same, tie])
        k = self.column[self.body[turn]] + 3
        for sign in (1.0, -1.0):
            cost = np.zeros(n)
            cost[k:k + 3] = -sign * np.array(axis)
            r = linprog(cost, A_ub=-self.A, b_ub=gaps, A_eq=same if len(same) else None, b_eq=np.zeros(len(same)) if len(same) else None,
                        bounds=bounds, method="highs")
            if r.status != 0:
                return None
            ends.append(float(r.x[k:k + 3] @ np.array(axis)) / 30.0)
            if abs(ends[-1]) > 11.99 / 30.0:
                return math.inf
        return math.degrees(ends[0] - ends[1])
