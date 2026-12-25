"""Station 1, a closed formula. Balls let go at different heights on a cycloid reach the bottom together (Huygens, 1673).

A ball that rolls without slipping has 7/5 of its mass in motion, and its centre runs on x = r(2a + sin 2a), y = r(1 - cos 2a), where the
distance along the curve is s = 4r sin a. So s'' = -(5/7) g s / 4r, a plain spring, and every ball takes pi sqrt(7r / 5g) to the bottom.
On a circle of the same curvature at the bottom the time grows with the height: sqrt(7R / 5g) K(sin^2(a/2))."""
import math

import numpy as np
from scipy.special import ellipk

from exam.scene import Body, Exam, Scene, Shape, turn

G, r, BALL = 9.81, 1.0, 0.12
STARTS = (15, 30, 45, 60)                       # slope in degrees where each ball is let go
COLOURS = ("0.98 0.75 0.14", "0.96 0.45 0.19", "0.15 0.49 0.88", "0 0.72 0.58")
EXACT = math.pi * math.sqrt(7 * r / (5 * G))


def cycloid(a):
    return np.array([r * (2 * a + math.sin(2 * a)), r * (1 - math.cos(2 * a))])


def circle(a):
    return 4 * r * np.array([math.sin(a), 1 - math.cos(a)])


def circle_time(deg):
    return math.sqrt(7 * 4 * r / (5 * G)) * ellipk(math.sin(math.radians(deg) / 2) ** 2)


def track(curve, z, name, colour, n=240, top=math.radians(64), wide=.34, thick=.05):
    """The running surface is one ball radius below the path of the centre."""
    a = np.linspace(-top, top, n + 1)
    p = np.array([curve(t) - BALL * np.array([-math.sin(t), math.cos(t)]) for t in a])
    s = []
    for u, v in zip(p, p[1:]):
        d = v - u
        L, t = np.hypot(*d), math.atan2(d[1], d[0])
        m = (u + v) / 2 - thick / 2 * np.array([-math.sin(t), math.cos(t)])
        s.append(Shape("box", [float(L) * 1.02, thick, wide], (*map(float, m), 0.0), turn((0, 0, 1), t)))
    return Body(name, s, p=(0, 0, z), colour=colour)


def scene(step=.001, starts=STARTS):
    bodies, exams = [], []
    for k, (curve, tag, z0) in enumerate(((cycloid, "cycloid", 0.0), (circle, "circle", -2.4))):
        for i, deg in enumerate(starts):
            z = z0 - .5 * i
            bodies.append(track(curve, z, f"{tag}-track{i}", "0.93 0.94 0.96" if k == 0 else "0.75 0.78 0.83"))
            m = 1000 * 4 / 3 * math.pi * BALL ** 3
            x, y = curve(-math.radians(deg))
            bodies.append(Body(f"{tag}-ball{i}", [Shape("sphere", [BALL])], m, (2 / 5 * m * BALL ** 2,) * 3, (float(x), float(y), z), colour=COLOURS[i]))
            want = EXACT if k == 0 else circle_time(deg)
            exams.append(Exam(f"{tag} from {deg} degrees", "passes", [f"{tag}-ball{i}", "x", 0], want, .01 * want, "s",
                              "T = pi sqrt(7 r / 5 g)" if k == 0 else "T = sqrt(7 R / 5 g) K(sin^2(a/2))", "Huygens 1673, with 7/5 for a rolling solid ball" if k == 0 else "exact pendulum, with 7/5 for a rolling solid ball"))
    return Scene("tautochrone", bodies, [], exams, (0, -G, 0), .9, step, 5.0, ((0, 5.2, 10.5), (0, .7, -1.8)),
                 "Four balls on cycloids reach the bottom at the same moment from any height. On circles they do not.")
