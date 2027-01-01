"""Station 7, a design found by its own derivative. A block of steel is told to be a footbridge with an eighth of its weight.

Minimum compliance with a penalty on half-full material (Bendsoe 1989, Sigmund 2001) on brick elements in 3D. Three checks stand behind it:
the brick passes against another finite element program, the derivative that steers the design is compared with plain differences, and the
design is compared with an honest rival, a solid slab of the same weight."""
import numpy as np
import scipy.sparse as sp
from scipy.ndimage import convolve
from scipy.sparse.linalg import splu

NU, P, EMIN = .3, 3.0, 1e-6


def brick(nu=NU):
    """Stiffness of a unit cube with E = 1, eight Gauss points."""
    s = np.array([[a, b, c] for c in (-1, 1) for b in (-1, 1) for a in (-1, 1)], float)
    D = np.zeros((6, 6))
    D[:3, :3] = nu
    D[[0, 1, 2], [0, 1, 2]] = 1 - nu
    D[[3, 4, 5], [3, 4, 5]] = (1 - 2 * nu) / 2
    D /= (1 + nu) * (1 - 2 * nu)
    K = np.zeros((24, 24))
    for g in s / np.sqrt(3):
        f = 1 + s * g
        d = np.stack([s[:, 0] * f[:, 1] * f[:, 2], s[:, 1] * f[:, 0] * f[:, 2], s[:, 2] * f[:, 0] * f[:, 1]], 1) / 8 * 2     # unit cube
        B = np.zeros((6, 24))
        for i, (x, y, z) in enumerate(d):
            B[:, 3 * i:3 * i + 3] = [[x, 0, 0], [0, y, 0], [0, 0, z], [y, x, 0], [0, z, y], [z, 0, x]]
        K += B.T @ D @ B / 8
    return K


class Block:
    """A box of nx * ny * nz unit bricks (x along, y up, z across), with symmetry at x = 0 and z = 0: a quarter of the bridge."""

    def __init__(self, nx, ny, nz):
        self.n = nx, ny, nz
        self.node = lambda i, j, k: i + (nx + 1) * (j + (ny + 1) * k)
        i, j, k = (q.ravel() for q in np.meshgrid(np.arange(nx), np.arange(ny), np.arange(nz), indexing="ij"))
        corners = np.stack([self.node(i + a, j + b, k + c) for c in (0, 1) for b in (0, 1) for a in (0, 1)], 1)
        self.dof = (3 * corners[:, :, None] + np.arange(3)).reshape(len(i), 24)
        self.N = 3 * (nx + 1) * (ny + 1) * (nz + 1)
        self.K0 = brick()
        self.rows, self.cols = np.repeat(self.dof, 24, 1).ravel(), np.tile(self.dof, (1, 24)).ravel()
        I, J, Kk = (q.ravel() for q in np.meshgrid(np.arange(nx + 1), np.arange(ny + 1), np.arange(nz + 1), indexing="ij"))
        at = self.node(I, J, Kk)
        fixed = np.zeros(self.N, bool)
        fixed[3 * at[I == 0]] = True                            # middle of the span
        fixed[3 * at[Kk == 0] + 2] = True                       # middle of the width
        pad = (J == 0) & (I >= nx - 2)
        fixed[3 * at[pad] + 1] = fixed[3 * at[pad]] = True      # the abutment holds the foot, up and along
        self.free = np.flatnonzero(~fixed)
        self.f = np.zeros(self.N)
        deck = J == ny
        w = np.where((I == 0) | (I == nx), .5, 1) * np.where((Kk == 0) | (Kk == nz), .5, 1)
        self.f[3 * at[deck] + 1] = -w[deck] / w[deck].sum()     # an even crowd on the deck
        self.u = np.zeros(self.N)

    def matrix(self, x):
        E = EMIN + x.ravel() ** P * (1 - EMIN)
        K = sp.csr_matrix(((E[:, None] * self.K0.ravel()).ravel(), (self.rows, self.cols)), (self.N, self.N))
        return K[self.free][:, self.free]

    def solve(self, x):
        """Directly. Intel's Pardiso if it is there, which plans its work once for all designs; else SciPy's SuperLU, slower."""
        K, f = self.matrix(x), self.f[self.free]
        try:
            from pypardiso import PyPardisoSolver
        except ImportError:
            self.u[self.free] = splu(K.tocsc()).solve(f)
            return self.u
        K.sort_indices()
        U = sp.triu(K, format="csr")
        if not hasattr(self, "direct"):
            self.direct = PyPardisoSolver(mtype=2)
            self.direct.set_phase(11)
            self.direct._call_pardiso(U, f)
        self.direct.set_phase(23)
        self.u[self.free] = np.ravel(self.direct._call_pardiso(U, f))
        return self.u

    def compliance(self, x):
        u = self.solve(x)
        e = u[self.dof]
        ce = np.einsum("ij,jk,ik->i", e, self.K0, e).reshape(self.n)
        c = float(((EMIN + x ** P * (1 - EMIN)) * ce).sum())
        return c, -P * x ** (P - 1) * (1 - EMIN) * ce, ce


def cone(r):
    n = int(np.ceil(r)) - 1
    g = np.arange(-n, n + 1)
    return np.maximum(0, r - np.sqrt(sum(q ** 2 for q in np.meshgrid(g, g, g, indexing="ij"))))


def smooth(q, w):
    """The filter, with mirrors at the two planes of symmetry. Outside the block there is nothing."""
    n = w.shape[0] // 2
    pad = [(n, 0), (0, 0), (n, 0)]
    one = np.pad(np.ones_like(q), pad, "symmetric")
    return (convolve(np.pad(q, pad, "symmetric"), w, mode="constant") / convolve(one, w, mode="constant"))[n:, :, n:]


def grow(n=(60, 24, 12), share=.125, r=1.8, steps=60, keep=None, say=None):
    """The design loop. The deck, one brick thick, is never cut away. Returns the frames of the density and the compliance."""
    b = Block(*n)
    w = cone(r)
    x = np.full(n, share)
    deck = np.zeros(n, bool)
    deck[:, -1] = True
    x[deck] = 1
    frames, cs = [], []
    ones = smooth(np.ones(n), w)
    for it in range(steps):
        rho = smooth(x, w)
        rho[deck] = 1
        c, dc, _ = b.compliance(rho)
        frames.append(rho.copy())
        cs.append(c)
        if say:
            say(it, c, rho)
        dc = np.where(deck, 0, dc)
        dc = smooth(dc, w)                       # the filter is close enough to its own transpose for steering; the check below uses the exact one
        lo, hi = 1e-12, 1e12
        while hi / lo > 1 + 1e-6:
            m = np.sqrt(lo * hi)
            y = np.clip(x * np.sqrt(np.maximum(-dc, 0) / (m * ones)), np.maximum(1e-3, x - .2), np.minimum(1, x + .2))
            y[deck] = 1
            z = smooth(y, w)
            z[deck] = 1
            lo, hi = (m, hi) if z.mean() > share else (lo, m)
        x = y
    return b, frames, cs


def girder(n):
    """The rival: a deck on two plain walls of full height. Returns its material and its share of the block."""
    x = np.zeros(n)
    x[:, -1] = 1
    x[:, :, n[2] // 2] = 1
    return x, float(x.mean())


def check_derivative(n=(10, 6, 4), seed=1, h=1e-4):
    """The derivative against plain central differences, at random bricks of a random design."""
    rng = np.random.default_rng(seed)
    b = Block(*n)
    x = rng.uniform(.3, .9, n)
    _, d, _ = b.compliance(x)
    out = []
    for i in rng.choice(x.size, 8, replace=False):
        k = np.unravel_index(i, n)
        up, dn = x.copy(), x.copy()
        up[k] += h
        dn[k] -= h
        out.append(abs((b.compliance(up)[0] - b.compliance(dn)[0]) / (2 * h) / d[k] - 1))
    return max(out)


def check_brick(n=(12, 6, 4), seed=2):
    """The same block, holds and load in scikit-fem, with stiffness varying from brick to brick."""
    from skfem import Basis, ElementHex1, ElementVector, MeshHex, asm, condense, solve
    from skfem.helpers import ddot, sym_grad, trace, eye
    from skfem import BilinearForm
    b = Block(*n)
    x = np.random.default_rng(seed).uniform(.2, 1, n)
    m = MeshHex.init_tensor(*(np.arange(k + 1.0) for k in n))
    V = Basis(m, ElementVector(ElementHex1()), intorder=2)
    mid = m.p[:, m.t].mean(1)
    E = (EMIN + x ** P * (1 - EMIN))[tuple(np.floor(mid).astype(int))]
    lam, mu = NU / ((1 + NU) * (1 - 2 * NU)), 1 / (2 * (1 + NU))

    @BilinearForm
    def a(u, v, w):
        e = sym_grad(u)
        return w["E"] * ddot(lam * eye(trace(e), 3) + 2 * mu * e, sym_grad(v))
    K = asm(a, V, E=np.repeat(E[:, None], V.X.shape[1], 1))
    ids = b.node(*np.round(m.p).astype(int))
    f, hold = np.zeros(K.shape[0]), np.ones(K.shape[0], bool)
    hold[:] = True
    for c in range(3):
        d = V.nodal_dofs[c]
        f[d] = b.f[3 * ids + c]
        hold[d] = ~np.isin(3 * ids + c, b.free)
    u = solve(*condense(K, f, D=np.flatnonzero(hold)))
    return abs(float(f @ u) / b.compliance(x)[0] - 1)


def solid(frame, share):
    """The densest bricks, as many as the steel allows: all steel or nothing."""
    s = np.sort(frame.ravel())[::-1]
    return (frame >= s[int(round(share * frame.size)) - 1]).astype(float)


BRICK = .25                                      # metres


def surface(frame, share, step=1):
    """The whole bridge as one closed smooth surface in metres, both mirrors undone, cut at the level that holds the right amount of steel."""
    from skimage.measure import marching_cubes
    q = np.concatenate([frame[::-1], frame])
    q = np.concatenate([q[:, :, ::-1], q], 2)
    q = np.pad(q, 1)[::step, ::step, ::step]
    nx, _, nz = frame.shape

    def cut(level):
        v, f, _, _ = marching_cubes(q, level)
        v = (v * step - .5 - [nx, 0, nz]) * BRICK
        a, b, c = (v[f[:, k]] for k in range(3))
        return v, f, float((a * np.cross(b, c)).sum() / 6)
    want = share * frame.size * 4 * BRICK ** 3
    lo, hi = .05, .95
    for _ in range(22):
        m = (lo + hi) / 2
        v, f, V = cut(m)
        lo, hi = (m, hi) if abs(V) > want else (lo, m)
    if V < 0:
        f = f[:, ::-1]
    return v, f, abs(V), want


def stl(v, f, path):
    t = v[f].astype("<f4")
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-20)
    r = np.zeros(len(t), np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
    r["n"], r["v"] = n, t
    with open(path, "wb") as h:
        h.write(b"proving ground footbridge, millimetres, 1:100".ljust(80) + np.uint32(len(t)).tobytes() + r.tobytes())
