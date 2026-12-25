"""Station 5, a command designed from the maths. Two tower cranes carry the same panel the same way; one lands it still.

A hanging load answers every change of trolley speed with a swing of period T. Split the command in two halves, T/2 apart, and the second
swing cancels the first (Smith 1957, Singer and Seering 1990). What is left of a swing after any command a(t) is |A(w)| / w, where A is its
Fourier integral, so the sway of the plain command, and of one tuned for the wrong rope, can be said beforehand too."""
import math

import numpy as np

from exam.scene import Body, Exam, Joint, Scene, Shape, box_mass

G, ROPE, REACH, SPEED, ACC = 9.81, 16.0, 14.0, 2.0, .8
PANEL = (3.2, 2.4, .16)
DT = .02


def pendulum():
    m, I = box_mass(PANEL, 2400)
    L = ROPE + PANEL[1] / 2                      # hook to the panel's centre, one stiff line
    Leff = L + I[2] / (m * L)
    return m, I, L, Leff, math.sqrt(G / Leff)


def plain():
    """Trolley acceleration on a clock of DT: up to speed, cruise, brake."""
    ramp, cruise = SPEED / ACC, (REACH - SPEED ** 2 / ACC) / SPEED
    a = np.zeros(int(round((2 * ramp + cruise) / DT)))
    k, c = int(round(ramp / DT)), int(round(cruise / DT))
    a[:k], a[k + c:] = ACC, -ACC
    return a


def shaped(a, w, error=1.0):
    """Two half commands, half a swing apart. `error` plans with a wrong rope: 1.2 means a swing thought 20 % too long."""
    d = int(round(math.pi / w * error / DT))
    out = np.zeros(len(a) + d)
    out[:len(a)] += a / 2
    out[d:] += a / 2
    return out


def left_over(a, w, Leff):
    """Largest angle after the command ends, small swings: |A(w)| / (w Leff)."""
    t = np.arange(len(a)) * DT
    A = (a * np.exp(1j * w * (t + DT / 2))).sum() * DT * np.sinc(w * DT / 2 / math.pi)
    return abs(A) / (w * Leff)


def path(a, start, seconds):
    n = int(round(seconds / DT))
    a = np.r_[a, np.zeros(n - len(a))]
    v = np.r_[0, np.cumsum(a) * DT]
    x = np.r_[0, np.cumsum(v[:-1] * DT + a * DT * DT / 2)]
    return np.arange(n + 1) * DT, np.stack([start + x, 0 * x, 0 * x], 1)


def commands():
    m, I, L, Leff, w = pendulum()
    a = plain()
    return {"plain": a, "shaped": shaped(a, w), "mistuned": shaped(a, w, 1.2)}


def scene(step=.002, seconds=40.0):
    m, I, L, Leff, w = pendulum()
    bodies, joints, exams = [], [], []
    height = 24.0
    for k, (tag, a) in enumerate(commands().items()):
        z = -7.0 * k
        t, p = path(a, 0.0, seconds)
        p[:, 1], p[:, 2] = height, z
        bodies.append(Body(f"{tag}-trolley", [Shape("box", [1.2, .4, .8])], p=tuple(map(float, p[0])), path=(t, p), colour="0.98 0.75 0.14", collide=False))
        bodies.append(Body(f"{tag}-panel", [Shape("box", list(PANEL)), ], m, I, (0, height - L, z), colour=("0.96 0.45 0.19", "0 0.72 0.58", "0.15 0.49 0.88")[k], collide=False))
        joints.append(Joint("ball", f"{tag}-trolley", f"{tag}-panel", (0, height, z)))
        th = left_over(a, w, Leff)
        want = L * math.sin(th)
        exams.append(Exam(f"sway left after the {tag} command", "sway", [f"{tag}-panel", f"{tag}-trolley", len(a) * DT + .1], want, max(.02, .03 * want), "m", "L |A(w)| / (w Leff)", "small swings; Singer and Seering 1990 for the two halves"))
    return Scene("crane", bodies, joints, exams, (0, -G, 0), .5, step, seconds, ((7, 14, 34), (7, 13, -7)), "Three trolleys carry the same panel 14 m on a 16 m rope.")
