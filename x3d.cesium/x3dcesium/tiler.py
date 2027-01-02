"""The neutral tile tree: which occurrences, at which error, inside which box. No 3D Tiles word appears here on purpose;
serialize.py turns the tree into 3D Tiles 1.1 today and is the only file that changes for 2.0.

Splits follow the scene graph: an occurrence goes to one side whole. Only an occurrence too big for a tile by itself (a
ground, a hull) is cut, by triangle, and its pieces keep its one identity.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .lod import Levels
from .scene import Mesh, Prim, Scene


@dataclass
class Item:
    row: int                       # index into scene.occurrences: the identity
    mesh: Mesh
    matrix: np.ndarray
    center: np.ndarray
    piece: bool = False            # a cut of a larger occurrence: its border is locked when simplified


@dataclass
class Tile:
    name: str
    error: float                   # metres a viewer may be off when this tile is drawn instead of its children; 0 at a leaf
    draws: list                    # [Item], empty when a coarse version would not be worth its bytes
    measured: float = 0.0
    children: list = field(default_factory=list)

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()


def cost(items):
    """What a tile weighs: unique triangles (bytes), drawn triangles (GPU) and instances, in triangle units."""
    unique = {i.mesh.key: i.mesh.triangles for i in items}
    return sum(unique.values()) + sum(i.mesh.triangles for i in items) / 8 + 2 * len(items)


def _items(scene: Scene):
    return [Item(r, m, o.matrix, (o.matrix @ [*(q.min(0) + q.max(0)) / 2, 1])[:3])
            for r, o in enumerate(scene.occurrences) for m in [scene.meshes[o.mesh]] for q in [m.points()]]


def _cut(item: Item, axis_row):
    """One occurrence in two, by triangle centre along a world axis."""
    sides = ([], [])
    mids = [(p.attrs["POSITION"][p.index].reshape(-1, 3, 3).mean(1) @ axis_row[:3]) for p in item.mesh.prims]
    at = np.median(np.concatenate(mids))
    for p, d in zip(item.mesh.prims, mids):
        t = p.index.reshape(-1, 3)
        for side, keep in zip(sides, (d <= at, d > at)):
            if keep.any():
                used, back = np.unique(t[keep], return_inverse=True)
                side.append(Prim({k: v[used] for k, v in p.attrs.items()}, back.ravel().astype("<u4"), p.material))
    if not all(sides):
        return [item]
    out = []
    for s in sides:
        m = Mesh(s)
        q = m.points()
        out.append(Item(item.row, m, item.matrix, (item.matrix @ [*(q.min(0) + q.max(0)) / 2, 1])[:3], True))
    return out


def _halve(items, limit):
    c = np.array([i.center for i in items])
    size = [np.abs(i.matrix[:3, :3]) @ np.ptp(i.mesh.points(), axis=0) / 2 for i in items]
    span = (c + size).max(0) - (c - size).min(0)
    axis = int(np.argmax(span))
    heavy = [i for i in items if cost([i]) > limit]
    if heavy:
        return _flat([_cut(i, i.matrix[axis]) if any(i is h for h in heavy) else [i] for i in items], axis, limit)
    return _flat([[i] for i in items], axis, limit)


def _flat(groups, axis, limit):
    items = [i for g in groups for i in g]
    if len(items) < 2:
        return [items]
    order = sorted(items, key=lambda i: (i.center[axis], i.row))
    w = np.cumsum([i.mesh.triangles / 8 + 2 for i in order])
    at = int(np.clip(np.searchsorted(w, w[-1] / 2), 0, len(order) - 2)) + 1
    return [order[:at], order[at:]]


def build(scene: Scene, max_cost=60_000, max_depth=8, ratio=48.0, log=lambda *a: None):
    """-> (root Tile, diagonal of the scene in metres, Levels)."""
    items = _items(scene)
    lo, hi = bounds(items)
    diag = float(np.linalg.norm(hi - lo))
    levels = Levels()

    def make(its, depth, name):
        if depth >= max_depth or cost(its) <= max_cost:
            return Tile(name, 0.0, its)
        parts = [q for h in _halve(its, max_cost) for q in _halve(h, max_cost) if q]
        if len(parts) < 2:
            return Tile(name, 0.0, its)
        error = diag / ratio / 2 ** depth
        coarse, worst = [], 0.0
        scale = {}
        for i in its:
            scale[i.mesh.key] = max(scale.get(i.mesh.key, 0), float(np.linalg.norm(i.matrix[:3, :3], 2)))
        for i in its:
            m, d = levels.get(i.mesh, error / scale[i.mesh.key], i.piece)
            coarse.append(Item(i.row, m, i.matrix, i.center, i.piece))
            worst = max(worst, d * float(np.linalg.norm(i.matrix[:3, :3], 2)))
        kids = [make(p, depth + 1, f"{name}-{k}") for k, p in enumerate(parts)]
        worth = cost(coarse) < 0.7 * cost(its)
        log(f"{name}: {len(its)} occurrences, cost {cost(its):.0f} -> {cost(coarse):.0f}, error {error:.3f} m, measured {worst:.3f} m"
            + ("" if worth else ", left empty"))
        return Tile(name, error, coarse if worth else [], worst if worth else 0.0, kids)
    root = make(items, 0, "0")
    levels.simplify.close()
    return root, diag, levels


def bounds(items):
    lo, hi = np.full(3, np.inf), np.full(3, -np.inf)
    for i in items:
        q = i.mesh.points() @ i.matrix[:3, :3].T + i.matrix[:3, 3]
        lo, hi = np.minimum(lo, q.min(0)), np.maximum(hi, q.max(0))
    return lo, hi
