"""Station 2, conserved quantities. A handle spun about its middle axis turns over again and again (Euler 1758, seen in orbit by Dzhanibekov in 1985).

Free of torque, energy and angular momentum never change, and the time between two turns is an elliptic integral with no fitted number:
with I1 < I2 < I3, D = L^2 / 2E and D < I2:  T = 2 K(m) / sqrt((I1 - I2)(D - I3) 2E / (I1 I2 I3)) in the form used below."""
import math

import numpy as np
from scipy.special import ellipk

from exam.scene import Body, Exam, Scene, Shape, turn

SPIN, NUDGE = 7.0, 0.02                         # rad/s about the middle axis, and a slight error of aim


def part(density=2700.0):
    """A bar along x with a grip along y: masses, centre and inertia summed from two cylinders."""
    bar, grip = (.05, .60), (.045, .34)         # radius, length
    m1, m2 = (density * math.pi * a * a * L for a, L in (bar, grip))
    c1, c2 = np.zeros(3), np.array([0, bar[0] + grip[1] / 2 - .01, 0.0])
    M = m1 + m2
    c = (m1 * c1 + m2 * c2) / M

    def rod(m, a, L, axis):
        I = np.full(3, m * (3 * a * a + L * L) / 12)
        I[axis] = m * a * a / 2
        return I
    I = np.zeros(3)
    for m, (a, L), ax, p in ((m1, bar, 0, c1), (m2, grip, 1, c2)):
        d = p - c
        I += rod(m, a, L, ax) + m * (d @ d - d * d)
    return M, I, [Shape("cylinder", list(bar), tuple(c1 - c), turn((0, 0, 1), math.pi / 2)), Shape("cylinder", list(grip), tuple(c2 - c))]


def flip_time(I, w):
    """Seconds between two flips, from the body's inertia and its spin in body axes. Holds whichever way the energy lies."""
    I, w = np.asarray(I, float), np.asarray(w, float)
    k = np.argsort(I)
    a, b, c = I[k]
    E2, L2 = float((I * w * w).sum()), float((I * I * w * w).sum())
    if L2 < E2 * b:                             # the spin circles the axis of least inertia
        a, c = c, a
    # now L2 is on c's side: w_c never changes sign
    rate = math.sqrt((c - b) * (L2 - E2 * a) / (a * b * c)) if c > a else math.sqrt((b - c) * (E2 * a - L2) / (a * b * c))
    m = (b - a) * (E2 * c - L2) / ((c - b) * (L2 - E2 * a))
    return 2 * float(ellipk(m)) / rate


def scene(step=.001, seconds=12.0):
    M, I, shapes = part()
    mid = int(np.argsort(I)[1])
    w = np.zeros(3)
    w[mid], w[(mid + 1) % 3] = SPIN, NUDGE
    T = flip_time(I, w)
    e = [Exam(f"time between flips, number {n}", "flips", ["wrench", "xyz"[mid], n], T, .01 * T, "s", "T = 2 K(m) / n", "Landau and Lifshitz, Mechanics, section 37") for n in (1, 2)]
    return Scene("wrench", [Body("wrench", shapes, M, tuple(I), (0, 1.2, 0), w=tuple(w), colour="0.96 0.45 0.19")], [], e, (0, 0, 0), .5, step, seconds,
                 ((0.4, 1.7, 2.4), (0, 1.2, 0)), "A handle in free fall turns over at a time fixed by its shape and spin.")


def conserved(I, w):
    I, w = np.asarray(I), np.asarray(w)
    return .5 * (I * w * w).sum(-1), np.linalg.norm(I * w, axis=-1)
