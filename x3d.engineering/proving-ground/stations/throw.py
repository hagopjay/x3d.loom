"""Station 9, a chance said beforehand. A robot arm throws a ball at a hoop with imperfect hands.

The perfect throw is a parabola. Small errors of speed and aim are carried through it by the derivatives of where it lands, which gives an
ellipse at the hoop, and the share of that ellipse inside the hoop is the chance of a hit. Thousands of simulated throws are then counted."""
import math

import numpy as np
from scipy.integrate import dblquad

from exam.scene import Body, Exam, Scene, Shape

G, BALL, HOOP = 9.81, .09, .225                  # ball radius, hoop radius
FROM, TO = np.array([.55, 1.95, 0.0]), np.array([4.6, 2.6, 0.0])
RISE = math.radians(58)                          # launch slope
NOISE = np.array([.012, math.radians(.8), math.radians(1.0)])      # speed (share), slope, heading: one standard deviation


def aim():
    d = TO - FROM
    x, y = d[0], d[1]
    v = math.sqrt(G * x * x / (2 * math.cos(RISE) ** 2 * (x * math.tan(RISE) - y)))
    return v, 2 * v * math.sin(RISE) / G


def velocity(e):
    """Launch velocity for errors e = (speed share, slope, heading)."""
    e = np.atleast_2d(e)
    v = aim()[0] * (1 + e[:, 0])
    s, h = RISE + e[:, 1], e[:, 2]
    return np.stack([v * np.cos(s) * np.cos(h), v * np.sin(s), -v * np.cos(s) * np.sin(h)], 1)


def landing(vel):
    """Where the falling ball crosses the hoop's level: offset in x and z from its middle."""
    y = TO[1] - FROM[1]
    t = (vel[:, 1] + np.sqrt(np.maximum(vel[:, 1] ** 2 - 2 * G * y, 0))) / G
    return np.stack([FROM[0] + vel[:, 0] * t - TO[0], vel[:, 2] * t], 1), t


def predict():
    h = 1e-6
    J = np.stack([(landing(velocity(h * np.eye(3)[k]))[0][0] - landing(velocity(-h * np.eye(3)[k]))[0][0]) / (2 * h) for k in range(3)], 1)
    C = J @ np.diag(NOISE ** 2) @ J.T
    r = HOOP - BALL
    A, det = np.linalg.inv(C), np.linalg.det(C)
    p, _ = dblquad(lambda q, s: s * math.exp(-.5 * s * s * (A[0, 0] * math.cos(q) ** 2 + 2 * A[0, 1] * math.cos(q) * math.sin(q) + A[1, 1] * math.sin(q) ** 2)) / (2 * math.pi * math.sqrt(det)), 0, r, 0, 2 * math.pi)
    return {"chance": p, "J": J, "C": C, "sigma": np.sqrt(np.diag(C))}


def wilson(k, n, z=1.96):
    p, d = k / n, 1 + z * z / n
    c, w = (p + z * z / (2 * n)) / d, z / d * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return c - w, c + w


def simulate(n=8000, seed=7, step=.001, batch=500):
    """Fly every ball in MuJoCo and note where it comes down through the hoop's level."""
    import mujoco as mj
    rng = np.random.default_rng(seed)
    e = rng.normal(size=(n, 3)) * NOISE
    v = velocity(e)
    X = f'<mujoco><option gravity="0 -{G} 0" timestep="{step}" integrator="implicitfast"><flag contact="disable"/></option><worldbody>' + "".join(f'<body pos="{FROM[0]} {FROM[1]} 0"><freejoint/><geom size="{BALL}" mass="0.6"/></body>' for _ in range(batch)) + "</worldbody></mujoco>"
    m = mj.MjModel.from_xml_string(X)
    out = np.zeros((n, 2))
    for b in range(0, n, batch):
        d = mj.MjData(m)
        d.qvel.reshape(-1, 6)[:, :3] = v[b:b + batch]
        prev = d.qpos.reshape(-1, 7)[:, :3].copy()
        while True:
            mj.mj_step(m, d)
            p = d.qpos.reshape(-1, 7)[:, :3].copy()
            k = (prev[:, 1] > TO[1]) & (p[:, 1] <= TO[1])
            if k.any():
                f = (prev[k, 1] - TO[1]) / (prev[k, 1] - p[k, 1])
                out[b:b + batch][k] = (prev[k] + f[:, None] * (p[k] - prev[k]))[:, [0, 2]] - TO[[0, 2]]
            prev = p
            if (p[:, 1] < TO[1]).all() and d.time > .5:
                break
    return e, out


def hoop():
    n, s = 24, []
    from exam.scene import turn
    for i in range(n):
        a = 2 * math.pi * i / n
        R = HOOP + .012
        s.append(Shape("box", [.018, .018, 2 * R * math.tan(math.pi / n) * 1.02], (R * math.cos(a), 0, -R * math.sin(a)), turn((0, 1, 0), a)))
    return Body("hoop", s, p=tuple(map(float, TO)), colour="0.96 0.45 0.19")


def scene(step=.001):
    v, _ = aim()
    vel = velocity([0, 0, 0])[0]
    m = .6
    t = float(landing(vel[None])[1][0])
    ball = Body("ball", [Shape("sphere", [BALL])], m, (2 / 5 * m * BALL ** 2,) * 3, tuple(map(float, FROM)), v=tuple(map(float, vel)), colour="0.98 0.75 0.14")
    e = [Exam("goes through the middle of the hoop", "near", ["ball", *TO], 0.0, .01, "m", "v^2 = g x^2 / (2 cos^2 b (x tan b - y))", "Galileo 1638", "below"),
         Exam("comes down to the hoop on time", "passes", ["ball", "y", float(TO[1]), 2], t, .005, "s", "t = (v sin b + sqrt(v^2 sin^2 b - 2 g y)) / g", "Galileo 1638")]
    return Scene("throw", [Body("floor", [Shape("box", [8, .1, 4], (2.5, -.05, 0))], colour="0.84 0.86 0.89"), hoop(), ball], [], e, (0, -G, 0), .6, step, 1.6, ((2.6, 2.2, 6.4), (2.6, 1.8, 0)), "The throw a robot arm plans, from the moment it lets go.")
