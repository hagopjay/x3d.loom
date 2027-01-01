"""Run the file's physics, ask its questions, mark the answers."""
from __future__ import annotations

import math
from pathlib import Path

from . import engines
from .probes import PROBES, SURFACE
from .scene import read, replay


def mark(e, got):
    ok = {"within": abs(got - e.expected) <= e.tolerance, "below": got <= e.expected + e.tolerance, "above": got >= e.expected - e.tolerance}[e.rule]
    return bool(ok and math.isfinite(got))


def ask(sc, t, P):
    at = {b.name: i for i, b in enumerate(sc.bodies)}
    return [(e, PROBES[e.probe](t, P, at, *e.args)) for e in sc.exams]


def look(path):
    """Mark the motion recorded in the file. No engine runs."""
    exams, t, P, names, surfaces = replay(path)
    at = {n: i for i, n in enumerate(names)}
    out = []
    for e in exams:
        got = SURFACE[e.probe](surfaces[e.args[0]], *e.args[1:]) if e.probe in SURFACE else PROBES[e.probe](t, P, at, *e.args)
        out.append({"file": Path(path).name, "engine": "replay", "step": None, "question": e.name, "measured": got, "expected": e.expected, "tolerance": e.tolerance, "unit": e.unit, "rule": e.rule, "pass": mark(e, got)})
    return out


def sit(path, engine="mujoco", step=None, scene=None, **kw):
    if engine == "replay":
        return look(path)
    sc = scene or read(path)
    t, P = engines.run(engine, sc, h=step, **kw)
    return [{"file": Path(path).name, "engine": engine, "step": step or sc.step, "question": e.name, "measured": got, "expected": e.expected, "tolerance": e.tolerance, "unit": e.unit, "rule": e.rule, "pass": mark(e, got)}
            for e, got in ask(sc, t, P)]
