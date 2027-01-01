"""Station 8, the right equation in the right form. A dam breaks and a wall of water runs down the valley.

Shallow water has an exact answer for a dam that vanishes at once (Stoker, 1957): a smooth fan runs back, and a jump runs forward at
s = h2 u2 / (h2 - h1). The jump is only right in a scheme that keeps mass and momentum in balance from cell to cell. Written for speed
instead of momentum the equations look the same, are the same where the water is smooth, and give a jump that runs at the wrong speed."""
import math

import numpy as np
from scipy.optimize import brentq

G = 9.81


def stoker(hl, hr, x, t):
    """Depth and speed at positions x, a time t after a dam at x = 0 vanishes. Returns also the middle depth, speed and the jump's speed."""
    cl = math.sqrt(G * hl)
    jump = lambda hm: (hm - hr) * math.sqrt(G / 2 * (hm + hr) / (hm * hr))
    hm = brentq(lambda h: 2 * (cl - math.sqrt(G * h)) - jump(h), hr * (1 + 1e-12), hl)
    um = jump(hm)
    s = hm * um / (hm - hr)
    x = np.asarray(x, float)
    h, u = np.full(x.shape, hl, float), np.zeros(x.shape)
    fan = (x > -cl * t) & (x <= (um - math.sqrt(G * hm)) * t)
    h[fan] = (2 * cl - x[fan] / t) ** 2 / (9 * G)
    u[fan] = 2 / 3 * (cl + x[fan] / t)
    mid = (x > (um - math.sqrt(G * hm)) * t) & (x <= s * t)
    h[mid], u[mid] = hm, um
    h[x > s * t] = hr
    return h, u, (hm, um, s)


def hllc(hL, uL, vL, hR, uR, vR):
    """Flux across a face for depth, momentum across it, and momentum along it (Toro)."""
    cL, cR = np.sqrt(G * hL), np.sqrt(G * hR)
    hs = np.maximum((.5 * (cL + cR) + .25 * (uL - uR)), 0) ** 2 / G
    qL = np.where(hs > hL, np.sqrt(.5 * (hs + hL) * hs / np.maximum(hL, 1e-9) ** 2), 1)
    qR = np.where(hs > hR, np.sqrt(.5 * (hs + hR) * hs / np.maximum(hR, 1e-9) ** 2), 1)
    sL = np.where(hL > 1e-6, uL - cL * qL, uR - 2 * cR)
    sR = np.where(hR > 1e-6, uR + cR * qR, uL + 2 * cL)
    a, b = hL * (uL - sL), hR * (uR - sR)
    sM = (sL * b - sR * a) / np.where(abs(b - a) > 1e-12, b - a, 1)
    FL = np.stack([hL * uL, hL * uL ** 2 + G / 2 * hL ** 2])
    FR = np.stack([hR * uR, hR * uR ** 2 + G / 2 * hR ** 2])
    span = np.where(sR - sL > 1e-12, sR - sL, 1)
    F = (sR * FL - sL * FR + sL * sR * np.stack([hR - hL, hR * uR - hL * uL])) / span
    F = np.where(sL >= 0, FL, np.where(sR <= 0, FR, F))
    return F[0], F[1], F[0] * np.where(sM >= 0, vL, vR)


def limited(q):
    """Slopes for second order, van Leer's rule."""
    a, b = q[..., 1:-1] - q[..., :-2], q[..., 2:] - q[..., 1:-1]
    s = np.zeros_like(q)
    p = a * b
    s[..., 1:-1] = np.where(p > 0, 2 * p / np.where(abs(a + b) > 1e-14, a + b, 1), 0)
    return s


def run1(hl, hr, cells=800, length=100.0, t=4.0, form="right"):
    """A dam at the middle of a flat channel. form: right (keeps momentum), or wrong (keeps speed: u_t + (u^2/2 + g h)_x = 0)."""
    dx = length / cells
    x = (np.arange(cells) + .5) * dx - length / 2
    h, u = np.where(x < 0, hl, hr).astype(float), np.zeros(cells)
    now = 0.0
    while now < t - 1e-12:
        dt = min(.45 * dx / (abs(u) + np.sqrt(G * h)).max(), t - now)
        if form == "right":
            def rate(U):
                hh, uu = np.pad(U[0], 2, "edge"), np.pad(U[1] / np.maximum(U[0], 1e-9), 2, "edge")
                a, b = limited(hh), limited(uu)
                F = hllc((hh + a / 2)[1:-2], (uu + b / 2)[1:-2], 0 * hh[1:-2], (hh - a / 2)[2:-1], (uu - b / 2)[2:-1], 0 * hh[1:-2])
                return -np.stack([F[0][1:] - F[0][:-1], F[1][1:] - F[1][:-1]]) / dx
            U = np.stack([h, h * u])
            U1 = U + dt * rate(U)
            U = (U + U1 + dt * rate(U1)) / 2
            h, u = U[0], U[1] / np.maximum(U[0], 1e-9)
        else:
            hh, uu = np.pad(h, 1, "edge"), np.pad(u, 1, "edge")
            f, g = hh * uu, uu * uu / 2 + G * hh
            s = np.maximum((abs(uu) + np.sqrt(G * hh))[:-1], (abs(uu) + np.sqrt(G * hh))[1:])
            Fh, Fu = (f[1:] + f[:-1]) / 2 - s / 2 * np.diff(hh), (g[1:] + g[:-1]) / 2 - s / 2 * np.diff(uu)
            h, u = h - dt / dx * np.diff(Fh), u - dt / dx * np.diff(Fu)
        now += dt
    return x, h, u


def front(x, h, hm, hr):
    k = np.flatnonzero(h > (hm + hr) / 2)[-1]
    lev = (hm + hr) / 2
    return x[k] + (h[k] - lev) / (h[k] - h[k + 1]) * (x[k + 1] - x[k])


def valley(nx=360, nz=144, size=(50.0, 20.0), hl=3.0, hr=.25, blocks=(), dam=15.0, seconds=9.0, fps=24):
    """Two dimensions, with buildings as solid walls. Yields time and depth at every frame, plus the push on each building."""
    dx = size[0] / nx
    X, Z = (np.arange(nx) + .5) * dx, (np.arange(nz) + .5) * dx - size[1] / 2
    solid = np.zeros((nz, nx), bool)
    for x0, x1, z0, z1 in blocks:
        solid |= (X[None] > x0) & (X[None] < x1) & (Z[:, None] > z0) & (Z[:, None] < z1)
    h = np.where(X[None] < dam, hl, hr) * np.ones((nz, 1))
    h[solid] = hr
    U = np.stack([h, 0 * h, 0 * h])

    def sweep(h, u, v, wall):
        """Fluxes along the last axis; `wall` marks solid cells, which mirror the flow next to them."""
        hh, uu, vv, ww = (np.pad(q, ((0, 0), (1, 1)), "edge") for q in (h, u, v, wall))
        uu[:, 0], uu[:, -1] = -uu[:, 1], uu[:, -2]                       # closed upstream, open downstream
        a, b, c = limited(hh), limited(uu), limited(vv)
        near = ww.copy()
        near[:, 1:] |= ww[:, :-1]
        near[:, :-1] |= ww[:, 1:]
        a, b, c = (np.where(near, 0, q) for q in (a, b, c))
        L = [(hh + a / 2)[:, :-1], (uu + b / 2)[:, :-1], (vv + c / 2)[:, :-1]]
        R_ = [(hh - a / 2)[:, 1:], (uu - b / 2)[:, 1:], (vv - c / 2)[:, 1:]]
        wl, wr = ww[:, :-1] & ~ww[:, 1:], ww[:, 1:] & ~ww[:, :-1]
        L = [np.where(wl, s * r, l) for l, r, s in zip(L, R_, (1, -1, 1))]
        R_ = [np.where(wr, s * l, r) for l, r, s in zip(L, R_, (1, -1, 1))]
        return hllc(*L, *R_)

    def rate(U):
        h = np.maximum(U[0], 1e-6)
        u, v = U[1] / h, U[2] / h
        A = sweep(h, u, v, solid)
        vt, ht = v.T, h.T
        B = sweep_z(ht, vt, u.T, solid.T)
        d = -np.stack([np.diff(A[0], axis=1), np.diff(A[1], axis=1), np.diff(A[2], axis=1)]) / dx - np.stack([np.diff(B[0], axis=1).T, np.diff(B[2], axis=1).T, np.diff(B[1], axis=1).T]) / dx
        d[:, solid] = 0
        return d

    def sweep_z(h, u, v, wall):
        hh, uu, vv, ww = (np.pad(q, ((0, 0), (1, 1)), "edge") for q in (h, u, v, wall))
        uu[:, 0], uu[:, -1] = -uu[:, 1], -uu[:, -2]                      # closed sides
        wl, wr = ww[:, :-1] & ~ww[:, 1:], ww[:, 1:] & ~ww[:, :-1]
        a, b, c = limited(hh), limited(uu), limited(vv)
        near = ww.copy()
        near[:, 1:] |= ww[:, :-1]
        near[:, :-1] |= ww[:, 1:]
        a, b, c = (np.where(near, 0, q) for q in (a, b, c))
        L = [(hh + a / 2)[:, :-1], (uu + b / 2)[:, :-1], (vv + c / 2)[:, :-1]]
        R_ = [(hh - a / 2)[:, 1:], (uu - b / 2)[:, 1:], (vv - c / 2)[:, 1:]]
        L = [np.where(wl, s * r, l) for l, r, s in zip(L, R_, (1, -1, 1))]
        R_ = [np.where(wr, s * l, r) for l, r, s in zip(L, R_, (1, -1, 1))]
        return hllc(*L, *R_)
    now = 0.0
    for k in range(int(seconds * fps) + 1):
        while now < k / fps - 1e-12:
            h = np.maximum(U[0], 1e-6)
            dt = min(.4 * dx / (np.hypot(U[1], U[2]) / h + np.sqrt(G * h))[~solid].max(), k / fps - now)
            U1 = U + dt * rate(U)
            U = (U + U1 + dt * rate(U1)) / 2
            now += dt
        yield now, U[0].copy(), solid, U


DEEP, SHALLOW, DAM = 3.0, .25, 15.0
TOWN = ((24, 27, -8, -5), (24, 27.5, -2, 1.5), (24, 27, 5, 8), (31, 34, -5, -2), (31, 34, 2, 5.5), (38, 41, -8, -4.5), (38, 41.5, -1.5, 1.5), (38, 41, 5, 8))
