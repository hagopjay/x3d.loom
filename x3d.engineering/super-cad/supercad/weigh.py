"""Volume, area, centre and inertia of an exact CADPart, from the X3D text alone. Needs numpy and no CAD program.

    python -m supercad.weigh scene.x3d

Why it exists: OpenCASCADE has two integrators, and on this folder's parts each is wrong somewhere. The plain one is off by
0.9 % on a cylinder written as a rational NURBS. The adaptive one, asked for 1e-9, is off by 0.02 % on a spline-sided gear.
Both report no trouble. So the ruler here is a separate one, and `test_weigh.py` holds it to shapes with a known answer.

How: the volume inside a skin is a sum over its faces (divergence theorem), and each face is a sum over its own boundary
(Green's theorem). The boundary is what Contour2D already holds, so nothing is ever cut into triangles.
"""
from __future__ import annotations

import sys
import xml.etree.ElementTree as ET

import numpy as np

X, W = np.polynomial.legendre.leggauss(14)
X, W = (X + 1) / 2, W / 2
nums = lambda s: np.array((s or "").replace(",", " ").split(), float)


def basis(knots, order, t):
    """All B-spline basis values and first derivatives at every t. Shape (len(t), control points)."""
    t = np.asarray(t, float)
    n = len(knots) - order
    span = np.clip(np.searchsorted(knots, t, side="right") - 1, order - 1, n - 1)
    N = np.zeros((len(t), len(knots) - 1))
    N[np.arange(len(t)), span] = 1.0
    low = N
    for k in range(2, order + 1):
        low = N
        m = len(knots) - k
        a, b = knots[k - 1:k - 1 + m] - knots[:m], knots[k:k + m] - knots[1:1 + m]
        with np.errstate(divide="ignore", invalid="ignore"):
            left = np.where(a > 0, (t[:, None] - knots[:m]) / a, 0.0)
            right = np.where(b > 0, (knots[k:k + m] - t[:, None]) / b, 0.0)
        N = left * low[:, :m] + right * low[:, 1:m + 1]
    p = order - 1
    a, b = knots[p:p + n] - knots[:n], knots[order:order + n] - knots[1:1 + n]
    with np.errstate(divide="ignore", invalid="ignore"):
        D = p * (np.where(a > 0, 1 / a, 0.0) * low[:, :n] - np.where(b > 0, 1 / b, 0.0) * low[:, 1:n + 1])
    return N[:, :n], D


class Sheet:
    """The surface of one NurbsTrimmedSurface: points and the normal that carries the area with it."""

    def __init__(self, g):
        self.nu, self.nv = int(g.get("uDimension")), int(g.get("vDimension"))
        self.ou, self.ov = int(g.get("uOrder", 3)), int(g.get("vOrder", 3))
        c = next(c for c in g if c.tag in ("Coordinate", "CoordinateDouble"))
        w = nums(g.get("weight"))
        w = w if len(w) else np.ones(self.nu * self.nv)
        self.net = np.concatenate([nums(c.get("point")).reshape(-1, 3), w[:, None]], 1).reshape(self.nv, self.nu, 4)
        self.ku, self.kv = nums(g.get("uKnot")), nums(g.get("vKnot"))

    def __call__(self, u, v):
        (Nu, Du), (Nv, Dv) = basis(self.ku, self.ou, u), basis(self.kv, self.ov, v)
        mix = lambda a, b: np.einsum("ti,tij->tj", a, np.einsum("tj,jik->tik", b, self.net))
        h, hu, hv = mix(Nu, Nv), mix(Du, Nv), mix(Nu, Dv)
        p = h[:, :3] / h[:, 3:]
        return p, np.cross((hu[:, :3] - p * hu[:, 3:]) / h[:, 3:], (hv[:, :3] - p * hv[:, 3:]) / h[:, 3:])


def moments(p, n):
    """The ten numbers whose sum over the skin gives volume, first and second moments, and the area."""
    x, m = p, n
    q = x * x
    return np.stack([(x * m).sum(1) / 3, np.linalg.norm(n, axis=1),
                     q[:, 0] * m[:, 0] / 2, q[:, 1] * m[:, 1] / 2, q[:, 2] * m[:, 2] / 2,
                     q[:, 0] * x[:, 0] * m[:, 0] / 3, q[:, 1] * x[:, 1] * m[:, 1] / 3, q[:, 2] * x[:, 2] * m[:, 2] / 3,
                     q[:, 0] * x[:, 1] * m[:, 0] / 2, q[:, 0] * x[:, 2] * m[:, 0] / 2, q[:, 1] * x[:, 2] * m[:, 1] / 2], 1)


def face(cad_face):
    g = next(cad_face.iter("NurbsTrimmedSurface"))
    s = Sheet(g)
    turned = any(m.get("name") == "reversed" and "true" in m.get("value", "") for m in cad_face.iter("MetadataBoolean"))
    inner = 0 if len(np.unique(s.ku)) >= len(np.unique(s.kv)) else 1       # integrate straight across the busier direction
    cuts = np.unique(s.ku if inner == 0 else s.kv)
    ends, along = [], []
    for c in g.iter("NurbsCurve2D"):
        k, order = nums(c.get("knot")), int(c.get("order", 3))
        cp = nums(c.get("controlPoint")).reshape(-1, 2)
        w = nums(c.get("weight"))
        w = w if len(w) else np.ones(len(cp))
        q = np.unique(k)
        if order > 2 and len(q) < 24:                                      # long bends get a few more points
            q = np.unique(np.concatenate([np.linspace(a, b, 5) for a, b in zip(q[:-1], q[1:])]))
        t, dt = (q[:-1, None] + np.diff(q)[:, None] * X).ravel(), (np.diff(q)[:, None] * W).ravel()
        N, D = basis(k, order, t)
        h, dh = N @ np.column_stack([cp, w]), D @ np.column_stack([cp, w])
        p = h[:, :2] / h[:, 2:]
        ends.append(p)
        along.append(((dh[:, :2] - p * dh[:, 2:]) / h[:, 2:]) * dt[:, None])
    p, d = np.concatenate(ends), np.concatenate(along)
    x, y = p[:, inner], p[:, 1 - inner]
    step = d[:, 1 - inner] * (1 if inner == 0 else -1)
    keep = np.abs(step) > 0
    x, y, step = x[keep], y[keep], step[keep]
    total = np.zeros(11)
    for a, b in zip(cuts[:-1], cuts[1:]):
        reach = np.clip(x, a, b) - a
        on = reach > 0
        if not on.any():
            continue
        at = (a + reach[on][:, None] * X).ravel()
        other = np.repeat(y[on], len(X))
        uv = (at, other) if inner == 0 else (other, at)
        f = moments(*s(*uv)).reshape(on.sum(), len(X), 11)
        total += np.einsum("i,ijk,j->k", step[on] * reach[on], f, W)
    if turned:
        total = -total
        total[1] = -total[1]
    return total


def weigh(part) -> dict:
    """What `exact.measure` gives, for one CADPart element, in the file's own unit."""
    t = sum(face(f) for f in part.iter("CADFace"))
    v, c = t[0], t[2:5] / t[0]
    xx, yy, zz, xy, xz, yz = t[5:]
    a, b, d = xx - v * c[0] ** 2, yy - v * c[1] ** 2, zz - v * c[2] ** 2
    return {"volume": float(v), "area": float(t[1]), "centre": [float(q) for q in c],
            "inertia": [float(q) for q in (b + d, a + d, a + b, -(xy - v * c[0] * c[1]), -(xz - v * c[0] * c[2]), -(yz - v * c[1] * c[2]))]}


if __name__ == "__main__":
    for p in ET.parse(sys.argv[1]).getroot().iter("CADPart"):
        if p.get("USE"):                              # the same part shown again somewhere else
            continue
        m = weigh(p)
        print(f"{p.get('name'):12s} {m['volume']:.9g} mm3  {m['area']:.9g} mm2  centre {' '.join(f'{x:.6g}' for x in m['centre'])}")
