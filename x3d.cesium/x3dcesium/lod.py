"""Coarser meshes whose error is measured, never assumed.

meshoptimizer proposes, deviation() measures, and the proposal is kept only when the measured distance is inside the
error the tile will declare. Nothing is ever left out of a coarse tile: a part smaller than the error becomes its own
bounding box, so every DEF stays visible and pickable at every level.
"""
from __future__ import annotations

import struct
import subprocess
from pathlib import Path

import numpy as np

from .scene import Mesh, Prim

WEIGHT = {"NORMAL": 0.2, "TEXCOORD_0": 0.5, "COLOR_0": 0.5}
HELPER = Path(__file__).resolve().parents[1] / "tools" / "simplify.mjs"


class Simplifier:
    def __init__(self):
        self.p = None

    def __call__(self, prim: Prim, error: float, lock: bool) -> np.ndarray:
        if self.p is None:
            self.p = subprocess.Popen(["node", str(HELPER)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd=HELPER.parent)
        names = [k for k in WEIGHT if k in prim.attrs]
        pos = prim.attrs["POSITION"]
        size = float(np.linalg.norm(np.ptp(pos, axis=0))) or 1.0
        attr = np.concatenate([prim.attrs[k] for k in names], 1) if names else np.zeros((len(pos), 0), "<f4")
        weight = [WEIGHT[k] * size * 0.02 for k in names for _ in range(prim.attrs[k].shape[1])]
        self.p.stdin.write(struct.pack("<5Id", len(pos), len(prim.index), len(weight), int(lock), 0, error) + np.array(weight, "<f4").tobytes()
                           + pos.astype("<f4").tobytes() + attr.astype("<f4").tobytes() + prim.index.astype("<u4").tobytes())
        self.p.stdin.flush()
        head = self.p.stdout.read(4)
        if len(head) != 4:
            raise RuntimeError("tools/simplify.mjs stopped: run npm ci in x3d.cesium")
        return np.frombuffer(self.p.stdout.read(4 * struct.unpack("<I", head)[0]), "<u4").copy()

    def close(self):
        if self.p:
            self.p.stdin.close()
            self.p.wait()
            self.p = None


def surface_points(tri, n, rng):
    """n points spread over the triangles (m, 3, 3) by area."""
    area = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    if area.sum() <= 0:
        return tri[rng.integers(len(tri), size=n), 0]
    t = tri[rng.choice(len(tri), n, p=area / area.sum())]
    u = np.sqrt(rng.random((n, 1)))
    v = rng.random((n, 1))
    return t[:, 0] * (1 - u) + t[:, 1] * u * (1 - v) + t[:, 2] * u * v


def point_triangles(p, t):
    """Distances from one point to the triangles (m, 3, 3)."""
    a, b, c = t[:, 0], t[:, 1], t[:, 2]
    n = np.cross(b - a, c - a)
    nn = np.einsum("ij,ij->i", n, n)
    inside = nn > 1e-30
    for x, y in ((a, b), (b, c), (c, a)):
        inside &= np.einsum("ij,ij->i", np.cross(y - x, p - x), n) >= 0
    best = np.full(len(t), np.inf)
    best[inside] = np.abs(np.einsum("ij,ij->i", p - a[inside], n[inside])) / np.sqrt(nn[inside])
    for x, y in ((a, b), (b, c), (c, a)):
        e = y - x
        s = np.clip(np.einsum("ij,ij->i", p - x, e) / np.maximum(np.einsum("ij,ij->i", e, e), 1e-30), 0, 1)
        best = np.minimum(best, np.linalg.norm(x + e * s[:, None] - p, axis=1))
    return best


def one_way(points, tri):
    """Largest distance from the points to the surface: exact per point, far triangles skipped by their bounding spheres."""
    mid = tri.mean(1)
    rad = np.linalg.norm(tri - mid[:, None], axis=2).max(1)
    worst = 0.0
    for p in points:
        d = np.linalg.norm(mid - p, axis=1)
        near = d - rad <= d.min()
        worst = max(worst, float(point_triangles(p, tri[near]).min()))
    return worst


def deviation(a, b, n=160, seed=7) -> float:
    """Two-sided distance between surfaces a and b (m, 3, 3), sampled: corners of each and points on each."""
    rng = np.random.default_rng(seed)
    pick = lambda t: np.concatenate([t.reshape(-1, 3)[rng.integers(len(t) * 3, size=n)], surface_points(t, n, rng)])   # noqa: E731
    return max(one_way(pick(a), b), one_way(pick(b), a))


def soup(mesh: Mesh) -> np.ndarray:
    return np.concatenate([p.attrs["POSITION"][p.index].reshape(-1, 3, 3) for p in mesh.prims]).astype(float)


def box(mesh: Mesh):
    """The part's bounding box in the look of its largest primitive, or None when it is flat."""
    q = mesh.points()
    lo, hi = q.min(0), q.max(0)
    if np.any(hi - lo <= 1e-9 * max(1e-30, float(np.max(hi - lo)))):
        return None
    big = max(mesh.prims, key=lambda p: len(p.index))
    P, N, I = [], [], []
    for ax in range(3):
        u, v = (ax + 1) % 3, (ax + 2) % 3
        for side in (0, 1):
            k = len(P)
            for a, b in ((0, 0), (1, 0), (1, 1), (0, 1)):
                c = [0, 0, 0]
                c[ax], c[u], c[v] = side, a if side else 1 - a, b
                P.append([(lo, hi)[c[j]][j] for j in range(3)])
                N.append([(2 * side - 1) * (j == ax) for j in range(3)])
            I += [k, k + 1, k + 2, k, k + 2, k + 3]
    at = {"POSITION": np.array(P, "<f4")}
    if "NORMAL" in big.attrs:
        at["NORMAL"] = np.array(N, "<f4")
    for k in ("TEXCOORD_0", "COLOR_0"):
        if k in big.attrs:
            at[k] = np.repeat(big.attrs[k].mean(0, keepdims=True), 24, 0).astype("<f4")
    return Mesh([Prim(at, np.array(I, "<u4"), big.material)])


class Levels:
    """mesh + allowed error (in the mesh's own units) -> the coarsest mesh inside that error. Cached in steps of sqrt 2."""

    def __init__(self):
        self.simplify, self.cache, self.calls = Simplifier(), {}, 0

    def get(self, mesh: Mesh, allowed: float, lock=False) -> tuple[Mesh, float]:
        if not np.isfinite(allowed) or allowed <= 0:
            return mesh, 0.0
        step = int(np.floor(2 * np.log2(allowed)))
        ident = (mesh.key, step, lock)
        if ident not in self.cache:
            self.cache[ident] = self._make(mesh, 2.0 ** (step / 2), lock)
        return self.cache[ident]

    def _make(self, mesh, allowed, lock):
        if mesh.triangles <= 12:
            return mesh, 0.0
        q = mesh.points()
        if not lock and float(np.linalg.norm(np.ptp(q, axis=0))) <= allowed:
            b = box(mesh)
            if b is not None:
                return b, deviation(soup(mesh), soup(b))
        whole, ask = soup(mesh), allowed * 0.7
        for _ in range(4):
            prims = []
            for p in mesh.prims:
                idx = self.simplify(p, ask, lock)
                self.calls += 1
                if len(idx):
                    used, back = np.unique(idx, return_inverse=True)
                    prims.append(Prim({k: v[used] for k, v in p.attrs.items()}, back.ravel().astype("<u4"), p.material))
            if prims:
                m = Mesh(prims)
                d = deviation(whole, soup(m))
                if d <= allowed:
                    return (m, d) if m.triangles < 0.9 * mesh.triangles else (mesh, 0.0)
            ask *= 0.4
        return mesh, 0.0
