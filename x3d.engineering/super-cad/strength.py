"""The two places a hand-crank gearbox breaks, each worked out twice: a formula from the book and a finite element run.

    python strength.py       writes results/strength.json

  tooth   Lewis' beam (1892) on this tooth's own outline, against plane-stress finite elements of the whole sun gear
  shaft   the round-bar torsion formula, against Prandtl's stress function solved on the true D-shaped section
"""
import json
import math
import sys
from pathlib import Path

import gmsh
import numpy as np
from skfem import Basis, BilinearForm, ElementTriP2, ElementVector, LinearForm, MeshTri, asm, condense, solve
from skfem.helpers import ddot, dot, eye, grad, sym_grad, trace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from design import FIRST, NOW, planetary  # noqa: E402
from supercad.gear import Planetary  # noqa: E402

E, NU, YIELD = 1900.0, 0.4, 47.0           # MPa. MJF PA12, weakest direction: Protolabs data sheet, 11/2024. NU assumed
HAND, CRANK = 50.0, 60.0                   # N and mm
PROMISE = 0.3                              # mm, what a powder printer may take off a size


def mesh_of(loops, size, near=(), fine=None):
    """Triangles inside the first outline and outside the others, small near the points in `near`."""
    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    geo, lines = gmsh.model.geo, []
    for pts in loops:
        ids = [geo.addPoint(x, y, 0, size) for x, y in pts]
        lines.append(geo.addCurveLoop([geo.addLine(ids[i], ids[(i + 1) % len(ids)]) for i in range(len(ids))]))
    geo.addPlaneSurface(lines)
    geo.synchronize()
    if len(near):
        f = gmsh.model.mesh.field
        tags = [gmsh.model.geo.addPoint(x, y, 0) for x, y in near]
        geo.synchronize()
        d = f.add("Distance")
        f.setNumbers(d, "PointsList", tags)
        t = f.add("Threshold")
        for k, v in dict(InField=d, SizeMin=fine, SizeMax=size, DistMin=0.5, DistMax=4.0).items():
            f.setNumber(t, k, v)
        f.setAsBackgroundMesh(t)
        for o in ("MeshSizeFromPoints", "MeshSizeExtendFromBoundary", "MeshSizeFromCurvature"):
            gmsh.option.setNumber(f"Mesh.{o}", 0)
    gmsh.model.mesh.generate(2)
    tag, xyz, _ = gmsh.model.mesh.getNodes()
    kinds, _, conn = gmsh.model.mesh.getElements(2)
    gmsh.finalize()
    at = np.zeros(int(tag.max()) + 1, int)
    at[tag.astype(int)] = np.arange(len(tag))
    p, t = xyz.reshape(-1, 3)[:, :2].T, at[conn[0].astype(int)].reshape(-1, 3).T
    used = np.unique(t)
    back = np.zeros(p.shape[1], int)
    back[used] = np.arange(len(used))
    return MeshTri(p[:, used], back[t])


def lewis(gear, force, width):
    """The tooth as a short beam with the push at its tip corner: bending at each height, the worst one counts."""
    rt, a = gear.tip, gear.lean(gear.tip)
    slope = math.acos(gear.rb / rt) - a                  # angle between the push and the tooth's own base line
    ft, fr = force * math.cos(slope), force * math.sin(slope)
    reach = rt * math.cos(a) - rt * math.sin(a) * math.tan(slope)     # where the push crosses the tooth's middle line
    pts = gear.outline(0.0, steps=60)
    ang = np.arctan2(pts[:, 1], pts[:, 0])
    half = pts[(ang > 0) & (ang < math.pi / gear.z)]
    out = [(6 * ft * (reach - x) / (width * (2 * y) ** 2) - fr / (width * 2 * y)) for x, y in half if x < reach]
    return max(out)


def tooth(planet, torque, size):
    g = planet.sun
    n = planet.n
    force = torque / (n * g.rb)                            # along the line of action, shared by the planets
    b = planet.width
    rim = g.outline(0.0, steps=24)
    hole = [(3.0 * math.cos(t), 3.0 * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 49)[:-1]]
    # push on the tip corner of the tooth at angle 0; feet of that tooth get the fine mesh
    foot = [(g.root * math.cos(s), g.root * math.sin(s)) for s in (-g.lean(g.rb) - 0.03, g.lean(g.rb) + 0.03)]
    m = mesh_of([rim, hole], 0.7, foot + [(g.tip, 0)], size)
    vb = Basis(m, ElementVector(ElementTriP2()))
    lam, mu = E * NU / (1 - NU ** 2), E / (2 * (1 + NU))   # plane stress
    K = asm(BilinearForm(lambda u, v, w: lam * trace(sym_grad(u)) * trace(sym_grad(v)) + 2 * mu * ddot(sym_grad(u), sym_grad(v))), vb)
    a = g.lean(g.tip)
    corner = np.array([g.tip * math.cos(a), g.tip * math.sin(a)])
    lean = math.acos(g.rb / g.tip) - a
    push = -np.array([math.sin(lean), math.cos(lean)])        # across the tooth and a little inwards
    # spread over a small patch of the flank next to the corner, so the push does not dent one node to infinity
    patch = m.facets_satisfying(lambda x: np.hypot(x[0] - corner[0], x[1] - corner[1]) < 0.35, boundaries_only=True)
    flank = [f for f in patch if abs(np.hypot(*m.p[:, m.facets[0, f]]) - g.tip) > 1e-6 or abs(np.hypot(*m.p[:, m.facets[1, f]]) - g.tip) > 1e-6]
    fb = vb.boundary(np.array(flank))
    length = asm(LinearForm(lambda v, w: 1.0 * v[0]), fb).sum()
    F = asm(LinearForm(lambda v, w: dot(np.multiply.outer(push * force / (b * length), np.ones_like(v[0])).reshape(2, *v[0].shape), v)), fb)
    held = vb.get_dofs(lambda x: np.hypot(x[0], x[1]) < 3.05)
    u = solve(*condense(K, F, D=held))
    q = Basis(m, ElementVector(ElementTriP2()), intorder=2)
    e = sym_grad(q.interpolate(u))
    s = lam * eye(trace(e), 2) + 2 * mu * e
    vm = np.sqrt(s[0, 0] ** 2 + s[1, 1] ** 2 - s[0, 0] * s[1, 1] + 3 * s[0, 1] ** 2)
    x = q.global_coordinates().value
    r, th = np.hypot(x[0], x[1]), np.arctan2(x[1], x[0])
    root = (r < g.rb + 0.2) & (np.abs(th) < math.pi / g.z)
    pull = root & (th > 0)                                  # the side being stretched, where a tooth starts to crack
    tension = (s[0, 0] + s[1, 1]) / 2 + np.sqrt(((s[0, 0] - s[1, 1]) / 2) ** 2 + s[0, 1] ** 2)
    return {"force_per_tooth_N": force, "lewis_MPa": lewis(g, force, b), "fea_tension_MPa": float(tension[pull].max()),
            "fea_mises_MPa": float(vm[root].max()), "triangles": int(m.t.shape[1])}, (m, vm)


def shaft(torque, r, flat, size=0.15):
    t0 = math.acos(flat / r)
    pts = [(r * math.cos(t), r * math.sin(t)) for t in np.linspace(t0, 2 * math.pi - t0, 160)]
    out = {}
    for name, outline in (("round", [(r * math.cos(t), r * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 181)[:-1]]), ("D", pts)):
        m = mesh_of([outline], size)
        b = Basis(m, ElementTriP2())
        K = asm(BilinearForm(lambda u, v, w: dot(grad(u), grad(v))), b)
        f = asm(LinearForm(lambda v, w: 2.0 * v), b)
        phi = solve(*condense(K, f, D=b.get_dofs()))
        g = grad(b.interpolate(phi))
        J = 2 * float((b.interpolate(phi).value * b.dx).sum())             # torque per unit of twist and stiffness
        out[name] = float(np.sqrt(g[0] ** 2 + g[1] ** 2).max()) * torque / J
    return {"formula_round_MPa": 2 * torque / (math.pi * r ** 3), "fea_round_MPa": out["round"], "fea_D_MPa": out["D"]}


def run():
    P, T = planetary(), HAND * CRANK
    a, field = tooth(P, T, 0.06)
    coarse, _ = tooth(P, T, 0.12)
    shear = YIELD / math.sqrt(3)

    def judged(r, flat):
        s = shaft(T, r, flat)
        return {"radius_mm": r, "flat_mm": flat} | s | {"shear_strength_MPa": shear, "safety": shear / s["fea_D_MPa"]}
    return {"load": {"hand_N": HAND, "crank_mm": CRANK, "torque_in_Nm": T / 1000, "torque_out_Nm": T * P.ratio / 1000},
            "material": {"name": "PA12, HP Multi Jet Fusion", "strength_MPa": YIELD, "modulus_MPa": E, "poisson_assumed": NU,
                         "source": "Protolabs PA12 Black data sheet, 11/2024, z direction"},
            "tooth": a | {"fea_tension_coarse_MPa": coarse["fea_tension_MPa"], "safety": YIELD / a["fea_tension_MPa"]},
            "tooth_at_its_thinnest": {"thin_mm": NOW.thin + PROMISE / math.cos(math.radians(20)),
                                      "safety": YIELD / tooth(Planetary(thin=NOW.thin + PROMISE / math.cos(math.radians(20))), T, 0.06)[0]["fea_tension_MPa"]},
            "shaft_at_its_thinnest": judged(NOW.shaft - PROMISE / 2, NOW.flat - PROMISE / 2),
            "tooth_before_the_fit_check": {"thin_mm": FIRST.thin, "safety": YIELD / tooth(planetary(FIRST), T, 0.06)[0]["fea_tension_MPa"]},
            "shaft_first_design": judged(5.0, 4.0), "shaft": judged(NOW.shaft, NOW.flat)}, field


if __name__ == "__main__":
    out, _ = run()
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "strength.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))
