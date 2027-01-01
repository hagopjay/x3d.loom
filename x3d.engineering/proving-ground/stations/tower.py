"""Station 6, exact frequencies and a point that will not move. A ten-storey tower on a shaking table, with and without a hanging mass.

Equal storeys give exact frequencies: w_k = 2 sqrt(k/m) sin((2k-1) pi / (2(2n+1))). For a mass tuned to a building there are two shaking
speeds at which the building's sway does not depend on the damper at all (Ormondroyd and Den Hartog, 1928). At the best tuning, both are sqrt(1 + 2/mu)."""
import math

import numpy as np

N, M, HEIGHT = 10, 100.0, .42                    # storeys, kg on each floor, metres between floors
F1 = .55                                         # wanted first frequency, Hz
KS = M * (2 * math.pi * F1 / (2 * math.sin(math.pi / (2 * (2 * N + 1))))) ** 2
ZETA = .01                                       # damping of the bare tower's first mode
MU = .05                                         # hanging mass over the mass the first mode moves


def frequency(k):
    return 2 * math.sqrt(KS / M) * math.sin((2 * k - 1) * math.pi / (2 * (2 * N + 1)))


def system(damper=True, mu=MU, tune=None, zeta=None):
    """M, C, K for floors 1..n, then the hanging mass. Den Hartog's best tuning unless told otherwise."""
    n = N + damper
    K = np.zeros((n, n))
    for i in range(N):
        K[i, i] += KS
        if i:
            K[i - 1, i - 1] += KS
            K[i, i - 1] = K[i - 1, i] = -KS
    m = np.full(n, M)
    w1 = frequency(1)
    shape = np.sin((2 * np.arange(1, N + 1) - 1 + 1) * math.pi / (2 * (2 * N + 1)))         # floor j moves as sin(j pi / (2n+1))
    shape /= shape[-1]
    modal = M * (shape ** 2).sum()
    C = 2 * ZETA / w1 * K
    if damper:
        md = mu * modal
        wd = (1 / (1 + mu) if tune is None else tune) * w1
        z = math.sqrt(3 * mu / (8 * (1 + mu))) if zeta is None else zeta
        m[-1] = md
        e = np.zeros(n)
        e[N - 1], e[N] = 1, -1
        K = K + md * wd ** 2 * np.outer(e, e)
        C = C + 2 * z * md * wd * np.outer(e, e)
    return np.diag(m), C, K, modal


def sway(w, damper=True, **kw):
    """Steady sway of the top floor against the ground, over the ground's own swing, at each angular frequency."""
    Mm, C, K, _ = system(damper, **kw)
    r = Mm @ np.ones(len(Mm))
    return np.array([abs(np.linalg.solve(K - x * x * Mm + 1j * x * C, r * x * x)[N - 1]) for x in np.atleast_1d(w)])


def shake(ground, dt, damper=True, **kw):
    """Newmark's average-acceleration rule. ground: acceleration on the clock dt. Returns floor positions against the ground."""
    Mm, C, K, _ = system(damper, **kw)
    n = len(Mm)
    u, v = np.zeros(n), np.zeros(n)
    one = Mm @ np.ones(n)
    a = -np.ones(n) * ground[0]
    A = np.linalg.inv(Mm + dt / 2 * C + dt * dt / 4 * K)
    out = np.zeros((len(ground), n))
    for i in range(1, len(ground)):
        up, vp = u + dt * v + dt * dt / 4 * a, v + dt / 2 * a
        a = A @ (-one * ground[i] - C @ vp - K @ up)
        u, v = up + dt * dt / 4 * a, vp + dt / 2 * a
        out[i] = u
    return out


def shake_mujoco(ground, dt, damper=True, **kw):
    """The same tower as sliding bodies and springs in MuJoCo: another integrator, another way to build the equations."""
    import mujoco as mj
    Mm, C, K, _ = system(damper, **kw)
    n = len(Mm)
    X = f'<mujoco><option gravity="0 0 0" timestep="{dt}" integrator="RK4"/><worldbody>' + "".join(f'<body><joint type="slide" axis="1 0 0"/><geom size=".1" mass="{float(Mm[i, i])!r}" contype="0" conaffinity="0"/></body>' for i in range(n)) + "</worldbody></mujoco>"
    m = mj.MjModel.from_xml_string(X)
    d = mj.MjData(m)
    out = np.zeros((len(ground), n))
    one = Mm @ np.ones(n)
    for i in range(1, len(ground)):
        def force(model, data, g=(ground[i - 1] + ground[i]) / 2):
            data.qfrc_passive[:] = -K @ data.qpos - C @ data.qvel - one * g
        mj.set_mjcb_passive(force)
        mj.mj_step(m, d)
        out[i] = d.qpos
    mj.set_mjcb_passive(None)
    return out


def fixed_points(mu=MU):
    """One mass on a spring with Den Hartog's tuning: sway at the two speeds where the damper does not matter, for three dampers."""
    f = 1 / (1 + mu)
    g2 = np.roots([1, -2 * (1 + f * f * (1 + mu)) / (2 + mu), 2 * f * f / (2 + mu)])
    def H(g, z):                                 # force on the main mass, textbook form
        a = (2 * z * g) ** 2
        return math.sqrt((a + (g * g - f * f) ** 2) / (a * (g * g - 1 + mu * g * g) ** 2 + (mu * f * f * g * g - (g * g - 1) * (g * g - f * f)) ** 2))
    return [(math.sqrt(x), [H(math.sqrt(x), z) for z in (.0001, .1, .5, 5.0)]) for x in sorted(g2.real)], math.sqrt(1 + 2 / mu)


def quake(seconds, dt, seed=2, peak=.035, stop=16.0):
    """A made-up earthquake on soft ground, which rings near one frequency as Mexico City's lake bed did in 1985. Still after `stop`."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(round(seconds / dt)) + 1) * dt
    f = np.fft.rfftfreq(len(t), dt)
    r = f / F1
    W = np.fft.rfft(rng.normal(size=len(t))) / np.sqrt((1 - r * r) ** 2 + (.16 * r) ** 2) * (r * r / (r * r + .3)) * np.exp(-(f / 5) ** 4)
    x = np.fft.irfft(W, len(t)) * np.interp(t, [0, 3, stop - 5, stop], [0, 1, 1, 0])
    return t, x / abs(x).max() * peak * 9.81


def ground_motion(acc, dt):
    """Twice added up, with the drift taken out while it shakes, and brought to rest."""
    v = np.cumsum(acc) * dt
    last = np.flatnonzero(acc)[-1]
    acc = acc.copy()
    t = np.arange(len(acc)) * dt
    w = np.where(t <= t[last], np.sin(math.pi * t / t[last]) ** 2, 0)
    for _ in range(2):                           # two smooth nudges make the last speed and place zero
        w2 = w * (t - t[last] / 2)
        A = np.array([[w.sum(), w2.sum()], [(w * (t[last] - t)).sum(), (w2 * (t[last] - t)).sum()]]) * dt
        c = np.linalg.solve(A, [(acc * dt).sum(), (acc * (t[last] - t)).sum() * dt])
        acc -= c[0] * w + c[1] * w2
    v = np.cumsum(acc) * dt
    return acc, np.cumsum(v) * dt
