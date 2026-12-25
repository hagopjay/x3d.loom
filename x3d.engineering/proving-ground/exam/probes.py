"""What an exam may ask of a run. Each probe takes times [n], poses [n, bodies, 7], the name to index map and its own arguments."""
from __future__ import annotations

import numpy as np

from .scene import rot

AXIS = {"x": 0, "y": 1, "z": 2}


def _cross(t, x, level, nth=1):
    s = np.sign(x - level)
    k = np.flatnonzero(s[:-1] * s[1:] < 0)
    if len(k) < nth:
        return float("nan")
    k = k[nth - 1]
    return float(t[k] + (t[k + 1] - t[k]) * (level - x[k]) / (x[k + 1] - x[k]))


def passes(t, P, at, body, axis, level, nth="1"):
    """When the body's centre passes a level, for the nth time."""
    return _cross(t, P[:, at[body], AXIS[axis]], float(level), int(nth))


def tips(t, P, at, body, degrees):
    """When the body has leaned this far from upright."""
    up = rot(P[:, at[body], 3:], np.array([0, 1.0, 0]))[:, 1]
    return _cross(t, np.degrees(np.arccos(np.clip(up, -1, 1))), float(degrees))


def pace(t, P, at, first, last, degrees):
    """Metres a second at which a falling front runs from one body to another."""
    a, b = tips(t, P, at, first, degrees), tips(t, P, at, last, degrees)
    return float(np.linalg.norm(P[0, at[last], :3] - P[0, at[first], :3]) / (b - a))


def pace_ratio(t, P, at, a0, a1, b0, b1, degrees):
    return pace(t, P, at, b0, b1, degrees) / pace(t, P, at, a0, a1, degrees)


def flips(t, P, at, body, axis, nth="1"):
    """Seconds between two flips of a body's own axis, seen from the side it first pointed to."""
    e = np.eye(3)[AXIS[axis]]
    d = rot(P[:, at[body], 3:], e)
    c = d @ (np.eye(3)[AXIS[axis]])
    return _cross(t, c, 0.0, int(nth) + 1) - _cross(t, c, 0.0, int(nth))


def moved(t, P, at, *bodies):
    """The farthest any of these bodies has gone from where it began, at the end. Not a number counts as gone."""
    k = [at[b] for b in bodies]
    d = np.linalg.norm(P[-1, k, :3] - P[0, k, :3], axis=1).max()
    return float(d) if np.isfinite(d) else 1e9


def sway(t, P, at, load, hook, after):
    """Largest distance sideways between two bodies after a time."""
    k = t >= float(after)
    d = P[k, at[load]] - P[k, at[hook]]
    return float(np.hypot(d[:, 0], d[:, 2]).max())


def near(t, P, at, body, x, y, z):
    """How close the body's centre comes to a point."""
    p, g = P[:, at[body], :3], np.array([float(x), float(y), float(z)])
    a, d = p[:-1], np.diff(p, axis=0)
    s = np.clip(((g - a) * d).sum(1) / np.maximum((d * d).sum(1), 1e-30), 0, 1)
    return float(np.linalg.norm(a + s[:, None] * d - g, axis=1).min())


def beat(t, P, at, body, base, axis, after):
    """Swings a second of one body against another, counted over whole swings after a time."""
    k = t >= float(after)
    x = (P[:, at[body]] - P[:, at[base]])[k, AXIS[axis]]
    x, t = x - x.mean(), t[k]
    i = np.flatnonzero((x[:-1] < 0) & (x[1:] >= 0))
    z = t[i] - x[i] * (t[i + 1] - t[i]) / (x[i + 1] - x[i])
    return float((len(z) - 1) / (z[-1] - z[0]))


def runs(surface, level, after, until):
    """How fast a front runs along x: the last place where the surface is above a level, at each moment between two times."""
    t, p, _ = surface
    top = [q[:, 0][q[:, 1] > float(level)].max() for q in p]
    x = []
    for q, a in zip(p, top):                    # between two points, by the straight line that joins them
        u = np.unique(q[:, 0])
        h = np.array([q[q[:, 0] == v, 1].max() for v in u])
        i = np.searchsorted(u, a)
        x.append(a if i + 1 >= len(u) else a + (h[i] - float(level)) / (h[i] - h[i + 1]) * (u[i + 1] - a))
    k = (t >= float(after)) & (t <= float(until) + 1e-6)
    return float(np.polyfit(t[k], np.array(x)[k], 1)[0])


def holds(surface):
    """Volume inside a closed surface."""
    _, p, index = surface
    p, v, f = p[0], 0.0, []
    for i in index:
        if i >= 0:
            f.append(i)
            continue
        for k in range(1, len(f) - 1):
            v += np.dot(p[f[0]], np.cross(p[f[k]], p[f[k + 1]])) / 6
        f = []
    return float(v)


PROBES = {f.__name__: f for f in (passes, tips, pace, pace_ratio, flips, moved, sway, near, beat)}
SURFACE = {f.__name__: f for f in (runs, holds)}
