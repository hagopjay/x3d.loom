"""Finite elements for the forge: three benchmarks with exact answers, then the tower's own joint, drawn from its loads.

The joint is generated: a plug that fits the strut tube, and one stub for each rope, pointing the way that rope pulls. So the
simulation decides the shape, gmsh's CAD kernel builds it (STEP), scikit-fem finds the stress, and Blender and X3D show it."""
from __future__ import annotations
import math
import numpy as np
from . import scene as S


def _elastic(mesh, E, nu, clamp, pushes, quad=True):
    """Linear elasticity on tetrahedra. pushes: [(facet test, traction N/m2)]. Returns basis, displacement, stress at the corners."""
    from skfem import Basis, BilinearForm, ElementTetP1, ElementTetP2, ElementVector, FacetBasis, LinearForm, condense, solve
    from skfem.helpers import ddot, div, dot, eye, grad, sym_grad, trace  # noqa: F401
    e = ElementVector(ElementTetP2() if quad else ElementTetP1()); b = Basis(mesh, e, intorder=2); lam, mu = E * nu / ((1 + nu) * (1 - 2 * nu)), E / 2 / (1 + nu)
    K = BilinearForm(lambda u, v, w: lam * div(u) * div(v) + 2 * mu * ddot(sym_grad(u), sym_grad(v))).assemble(b); f = np.zeros(b.N)
    for where, tr in pushes:
        fb = FacetBasis(mesh, e, facets=where if isinstance(where, np.ndarray) else mesh.facets_satisfying(where, boundaries_only=True)); tr = np.asarray(tr, float)
        f += LinearForm(lambda v, w: tr[0] * v[0] + tr[1] * v[1] + tr[2] * v[2]).assemble(fb)
    D = b.get_dofs(clamp); I = b.complement_dofs(D)
    if b.N > 20000: x = np.zeros(b.N); x[I] = _cg(K[I][:, I].tocsr(), f[I], b, I)
    else: x = solve(*condense(K, f, D=D))
    G = b.interpolate(x).grad; eps = (G + np.swapaxes(G, 0, 1)) / 2; tr = eps[0, 0] + eps[1, 1] + eps[2, 2]; sig = 2 * mu * eps + lam * np.einsum("ij,...->ij...", np.eye(3), tr)
    s = sig - np.einsum("ij,...->ij...", np.eye(3), (sig[0, 0] + sig[1, 1] + sig[2, 2]) / 3); vm = np.sqrt(1.5 * (s * s).sum((0, 1))); vol = b.dx
    cell = (vm * vol).sum(1) / vol.sum(1); at = np.zeros(mesh.p.shape[1]); w = np.zeros_like(at)
    for c in mesh.t: np.add.at(at, c, cell * vol.sum(1)); np.add.at(w, c, vol.sum(1))
    return b, x, f, K, vm, at / w


def _cg(A, f, b, I):
    """Conjugate gradients with algebraic multigrid that knows the six rigid motions, so 200,000 unknowns take seconds."""
    import pyamg
    P = b.doflocs[:, I]; comp = np.zeros(b.N, int)
    for k in range(3):
        comp[b.nodal_dofs[k]] = k
        if b.edge_dofs.size: comp[b.edge_dofs[k]] = k
    c = comp[I]; x = P - P.mean(1, keepdims=True); R = np.zeros((len(I), 6)); R[np.arange(len(I)), c] = 1
    for k in range(3): a, d = (k + 1) % 3, (k + 2) % 3; R[c == d, 3 + k] = x[a, c == d]; R[c == a, 3 + k] = -x[d, c == a]
    ml = pyamg.smoothed_aggregation_solver(A, B=R, strength=("symmetric", {"theta": .0}), max_coarse=300); x, info = ml.solve(f, tol=1e-9, maxiter=300, accel="cg", return_info=True)
    if info or np.linalg.norm(A @ x - f) > 1e-6 * np.linalg.norm(f): raise RuntimeError("the linear solver did not converge")
    return x


# ------------------------------------------------------------------------------------------------- benchmarks
def cantilever():
    """A steel bar 1 m x 40 x 40 mm, 500 N at the tip: Timoshenko's beam formula against solid elements."""
    from skfem import MeshTet
    L, h, E, nu, P = 1.0, .04, 200e9, .3, 500.0; m = MeshTet.init_tensor(np.linspace(0, L, 41), np.linspace(0, h, 4), np.linspace(0, h, 4))
    b, x, f, *_ = _elastic(m, E, nu, lambda q: q[0] < 1e-9, [(lambda q: q[0] > L - 1e-9, (0, -P / h / h, 0))]); I = h ** 4 / 12; k = 10 * (1 + nu) / (12 + 11 * nu); exact = P * L ** 3 / 3 / E / I + P * L / (k * E / 2 / (1 + nu) * h * h)
    tip = m.nodes_satisfying(lambda q: q[0] > L - 1e-9); got = -x[b.nodal_dofs[1, tip]].mean(); return {"got_mm": 1000 * got, "exact_mm": 1000 * exact, "error_pct": 100 * abs(got / exact - 1)}


def hole():
    """A round hole in a wide stretched plate concentrates the stress three times (Kirsch, 1898)."""
    from skfem import Basis, BilinearForm, ElementTriP2, ElementVector, FacetBasis, LinearForm, MeshTri, condense, solve
    from skfem.helpers import ddot, div, sym_grad
    a, R, E, nu = 1.0, 6.0, 1.0, .3; nr, nt = 40, 32; r = a * (R / a) ** np.linspace(0, 1, nr + 1); th = np.linspace(0, np.pi / 2, nt + 1); P = np.array([(q * np.cos(t), q * np.sin(t)) for q in r for t in th]).T
    T = []
    for i in range(nr):
        for j in range(nt): p = i * (nt + 1) + j; q = p + nt + 1; T += [(p, q, q + 1), (p, q + 1, p + 1)]
    m = MeshTri(P, np.array(T).T); e = ElementVector(ElementTriP2()); b = Basis(m, e); mu = E / 2 / (1 + nu); lam = E * nu / (1 - nu * nu)                                         # plane stress
    K = BilinearForm(lambda u, v, w: lam * div(u) * div(v) + 2 * mu * ddot(sym_grad(u), sym_grad(v))).assemble(b)
    def kirsch(x):
        q, t = np.hypot(*x), np.arctan2(x[1], x[0]); s = (a / q) ** 2; c2, c4, s2, s4 = np.cos(2 * t), np.cos(4 * t), np.sin(2 * t), np.sin(4 * t)
        return 1 - s * (1.5 * c2 + c4) + 1.5 * s * s * c4, -s * (.5 * c2 - c4) - 1.5 * s * s * c4, -s * (.5 * s2 + s4) + 1.5 * s * s * s4
    fb = FacetBasis(m, e, facets=m.facets_satisfying(lambda x: np.hypot(*x) > R * .995, boundaries_only=True))
    def pull(v, w): sx, sy, t = kirsch(w.x); n = w.n; return (sx * n[0] + t * n[1]) * v[0] + (t * n[0] + sy * n[1]) * v[1]
    f = LinearForm(pull).assemble(fb); D = np.r_[b.get_dofs(lambda x: x[0] < 1e-9).all("u^1"), b.get_dofs(lambda x: x[1] < 1e-9).all("u^2")]; x = solve(*condense(K, f, D=D))
    at = np.array([[1e-9], [a + 1e-6]]); cell = m.element_finder()(np.array([1e-4]), np.array([a * 1.0005])); X = m.mapping().invF(np.array([[[1e-9]], [[a * 1.0001]]]), tind=cell)  # noqa: F841
    pb = Basis(m, e, quadrature=(X[:, 0], np.ones(1)), elements=cell); g = pb.interpolate(x).grad; got = float((2 * mu * g[0, 0] + lam * (g[0, 0] + g[1, 1])).ravel()[0]); return {"got": got, "exact": 3.0, "error_pct": 100 * abs(got / 3 - 1)}


def buckling(E=70e9, r=.030, wall=.003, L=1.85, n=12):
    """The strut as beam elements: at which push does it bow out? Against Euler's pi^2 EI / L^2."""
    from scipy.linalg import eigh
    I = math.pi / 4 * (r ** 4 - (r - wall) ** 4); h = L / n; N = 2 * (n + 1); K, G = np.zeros((N, N)), np.zeros((N, N))
    k = E * I / h ** 3 * np.array([[12, 6 * h, -12, 6 * h], [6 * h, 4 * h * h, -6 * h, 2 * h * h], [-12, -6 * h, 12, -6 * h], [6 * h, 2 * h * h, -6 * h, 4 * h * h]]); g = 1 / 30 / h * np.array([[36, 3 * h, -36, 3 * h], [3 * h, 4 * h * h, -3 * h, -h * h], [-36, -3 * h, 36, -3 * h], [3 * h, -h * h, -3 * h, 4 * h * h]])
    for i in range(n): s = slice(2 * i, 2 * i + 4); K[s, s] += k; G[s, s] += g
    free = [i for i in range(N) if i not in (0, N - 2)]; got = 1 / eigh(G[np.ix_(free, free)], K[np.ix_(free, free)], eigvals_only=True)[-1]; exact = math.pi ** 2 * E * I / L ** 2
    return {"got_kN": got / 1000, "exact_kN": exact / 1000, "error_pct": 100 * abs(got / exact - 1)}


# ------------------------------------------------------------------------------------------------- the joint
def joint_loads(sc, F, body, end):
    """Every rope on one end of a strut: [(direction in the strut's frame with +y out of the tube, newtons)] at tension row F."""
    B = {b["id"]: b for b in sc["bodies"]}; me = B[body]; y = end * me["size"][1] / 2; out = []; q = np.array(me["q"]) * [-1, -1, -1, 1]
    X = lambda c, s: np.array(c["p" + s]) if c[s] is None else np.array(B[c[s]]["p"]) + S.rot(np.array(B[c[s]]["q"]), c["p" + s])
    for c, f in zip(sc["cables"], F):
        for s, o in (("a", "b"), ("b", "a")):
            if c[s] == body and abs(c["p" + s][1] - y) < 1e-6: d = X(c, o) - X(c, s); d = S.rot(q, d / np.linalg.norm(d)); out.append((np.array([d[0], d[1] * end, d[2] * end]), float(f), c["id"]))       # turned so the tube is always below
    return out


PLUG, BALL = .08, .034                                              # how far the plug goes into the tube, and the ball the stubs grow from


def joint_mesh(loads, tube=.027, stub=.0075, reach=.062, size=.0035, step=None):
    """Plug, ball and one stub per rope. Returns (mesh, faces at each stub's end). Metres; +y points out of the tube."""
    import gmsh
    from skfem import MeshTet
    gmsh.initialize(interruptible=False); gmsh.option.setNumber("General.Terminal", 0); gmsh.model.add("joint"); o = gmsh.model.occ; k = 1000.0          # the CAD kernel likes millimetres
    parts = [(3, o.addCylinder(0, -PLUG * k, 0, 0, PLUG * k, 0, tube * k)), (3, o.addSphere(0, 0, 0, BALL * k))] + [(3, o.addCylinder(0, 0, 0, *(d * reach * k), stub * k)) for d, _, _ in loads]
    whole, _ = o.fuse(parts[:1], parts[1:]); o.synchronize()
    try: root = [e for e in gmsh.model.getEntities(1) if gmsh.model.occ.getMass(*e) < 2 * math.pi * stub * k * 2.2 and np.linalg.norm(o.getCenterOfMass(*e)) < BALL * k * 1.05 and gmsh.model.occ.getMass(*e) > 10]; whole = o.fillet([whole[0][1]], [e[1] for e in root], [2.0]); o.synchronize()
    except Exception: pass                                                                                                                                     # two stubs too close together to round the corner
    if step: gmsh.write(str(step))
    gmsh.option.setNumber("Mesh.MeshSizeMax", size * k * 1.6); gmsh.option.setNumber("Mesh.MeshSizeMin", size * k * .5); gmsh.option.setNumber("Mesh.MeshSizeFromCurvature", 14); gmsh.option.setNumber("Mesh.Algorithm3D", 10); gmsh.model.mesh.generate(3)
    tag, xyz, _ = gmsh.model.mesh.getNodes(); at = np.zeros(int(tag.max()) + 1, int); at[tag.astype(int)] = np.arange(len(tag)); et, _, en = gmsh.model.mesh.getElements(3); T = at[en[list(et).index(4)].astype(int)].reshape(-1, 4).T; vol = o.getMass(3, gmsh.model.getEntities(3)[0][1]) / k ** 3; gmsh.finalize()
    used, T = np.unique(T, return_inverse=True); m = MeshTet(xyz.reshape(-1, 3).T[:, used] / k, T.reshape(4, -1)); return m, vol


def joint_stress(loads, E=70e9, nu=.33, stub=.0075, reach=.062, **kw):
    m, vol = joint_mesh(loads, stub=stub, reach=reach, **kw); bf = m.boundary_facets(); mid = m.p[:, m.facets[:, bf]].mean(1); push = []; total = np.zeros(3)
    for d, f, _ in loads:
        s = d @ mid; r = np.linalg.norm(mid - np.outer(d, s), axis=0); face = bf[(s > reach * .995) & (r < stub * 1.05)]; P = m.p[:, m.facets[:, face]]; area = np.linalg.norm(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0], axis=0), axis=0).sum() / 2; push.append((face, d * f / area)); total += d * f
    b, x, F, K, vm, at = _elastic(m, E, nu, lambda q: q[1] < -PLUG + 1e-6, push); held = b.get_dofs(lambda q: q[1] < -PLUG + 1e-6); R = K @ x - F; back = np.array([R[held.nodal[f"u^{i + 1}"]].sum() + R[held.edge[f"u^{i + 1}"]].sum() if held.edge else R[held.nodal[f"u^{i + 1}"]].sum() for i in range(3)])
    free = m.p[1] > -PLUG + .02; return {"mesh": m, "vm": at, "peak": float(at[free].max()), "top_1000th": float(np.quantile(vm[np.repeat((m.p[1, m.t].min(0) > -PLUG + .02)[:, None], vm.shape[1], 1)], .999)), "move": x[b.nodal_dofs], "unknowns": b.N, "volume": vol, "balance": float(np.linalg.norm(back + total) / np.linalg.norm(total)) if np.linalg.norm(total) else 0.0, "sum": total}
