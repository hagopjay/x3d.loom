"""Involute gears with exact arcs and lines, and flanks that follow the true involute to a hundredth of a micrometre."""
from __future__ import annotations

import math
from copy import copy

import numpy as np
from build123d import Edge, Face, Line, Pos, Solid, Spline, ThreePointArc, Vector, Wire

PRESSURE = math.radians(20)
inv = lambda a: math.tan(a) - a


class Gear:
    """One toothed outline. `thin` is how much each tooth is slimmer than half a pitch, in mm on the pitch circle.
    With `space=True` it is the hole an internal gear leaves: taller and wider, so the ring's teeth fit round a planet."""

    def __init__(self, module, teeth, thin=0.0, fillet=0.38, space=False):
        self.m, self.z = module, teeth
        self.r = module * teeth / 2
        self.rb = self.r * math.cos(PRESSURE)
        self.tip = self.r + (1.25 if space else 1.0) * module
        self.root = self.r - (1.0 if space else 1.25) * module
        self.half = math.pi / (2 * teeth) + (thin if space else -thin) / (2 * self.r)
        # a rounded corner that ends above the base circle would run into the flank, so it is made smaller if need be
        room = (self.rb ** 2 - self.root ** 2) / (2 * self.root)
        self.fillet = 0.0 if space or room <= 0 else min(fillet * module, room)

    def fatter(self, d):
        """The same outline moved outwards by d everywhere (inwards when d is negative). An involute moved along its own
        normal is the same involute turned a little, so this is exact."""
        g = copy(self)
        g.half += d / self.rb
        g.tip += d
        g.root += d
        g.fillet = max(0.0, self.fillet - d) if self.fillet else 0.0
        return g

    def lean(self, r):
        """Half the angle a tooth fills at radius r."""
        return self.half + inv(PRESSURE) - inv(math.acos(min(1.0, self.rb / r)))

    def flank(self, n=15):
        """Points on one flank from the bottom of the involute to the tip, spread as the involute itself unrolls."""
        lo = max(self.root, self.rb)
        a, b = (math.sqrt(max((r / self.rb) ** 2 - 1, 0)) for r in (lo, self.tip))
        return [(r, self.lean(r)) for r in (self.rb * math.hypot(1, t) for t in np.linspace(a, b, n))]

    def edges(self, turn=0.0):
        """The outline as CAD edges, tooth by tooth, with the first tooth pointing along `turn`."""
        at = lambda r, a: Vector(r * math.cos(a), r * math.sin(a), 0)
        out, pitch = [], 2 * math.pi / self.z
        f, up = self.fillet, self.flank()
        side = up[0][1]
        bow = math.asin(f / (self.root + f)) if f else 0.0
        knee = math.sqrt((self.root + f) ** 2 - f ** 2) if f else self.root
        for k in range(self.z):
            c = turn + k * pitch
            left = [at(r, c - a) for r, a in up]
            right = [at(r, c + a) for r, a in reversed(up)]
            if up[0][0] > knee + 1e-9:
                out.append(Line(at(knee, c - side), left[0]))
            out.append(Spline(*left))
            out.append(ThreePointArc(left[-1], at(self.tip, c), right[0]))
            out.append(Spline(*right))
            if up[0][0] > knee + 1e-9:
                out.append(Line(right[-1], at(knee, c + side)))
            a, b = c + side, c + pitch - side
            if f:
                for sign, foot in ((1, a), (-1, b)):
                    centre = at(self.root + f, foot + sign * bow)
                    end = at(self.root, foot + sign * bow)
                    start = at(knee, foot)
                    mid = centre + ((start - centre) + (end - centre)).normalized() * f
                    out.append(ThreePointArc(start, mid, end) if sign > 0 else ThreePointArc(end, mid, start))
                out.insert(-1, ThreePointArc(at(self.root, a + bow), at(self.root, (a + b) / 2), at(self.root, b - bow)))
            else:
                out.append(ThreePointArc(at(self.root, a), at(self.root, (a + b) / 2), at(self.root, b)))
        return out

    def face(self, turn=0.0, z=0.0) -> Face:
        return Pos(0, 0, z) * Face(Wire([Edge(e.wrapped) if hasattr(e, "wrapped") else e for e in self.edges(turn)]))

    def solid(self, width, turn=0.0, z=0.0) -> Solid:
        return Solid.extrude(self.face(turn, z), Vector(0, 0, width))

    def outline(self, turn=0.0, steps=12):
        """The same outline as points, worked out here from the formula and not read back from the CAD shape."""
        pts, pitch = [], 2 * math.pi / self.z
        f, up = self.fillet, self.flank(steps * 2)
        side = up[0][1]
        bow = math.asin(f / (self.root + f)) if f else 0.0
        knee = math.sqrt((self.root + f) ** 2 - f ** 2) if f else self.root
        for k in range(self.z):
            c = turn + k * pitch
            pts += [(r, c - a) for r, a in up]
            pts += [(self.tip, c + s) for s in np.linspace(-up[-1][1], up[-1][1], 5)[1:-1]]
            pts += [(r, c + a) for r, a in reversed(up)]
            a, b = c + side, c + pitch - side
            floor = [(self.root, s) for s in np.linspace(a + bow, b - bow, 6)[1:-1]]
            if f:
                for sign, foot in ((1, a), (-1, b)):
                    arc = []
                    for t in np.linspace(0, 1, steps):
                        # from the knee on the flank down to the root circle
                        q = np.array([(self.root + f) * math.cos(foot + sign * bow), (self.root + f) * math.sin(foot + sign * bow)])
                        s = np.array([knee * math.cos(foot), knee * math.sin(foot)]) - q
                        e = q * self.root / (self.root + f) - q
                        d = (1 - t) * s + t * e
                        p = q + d / np.linalg.norm(d) * f
                        arc.append((float(np.hypot(*p)), math.atan2(p[1], p[0])))
                    pts += arc + floor if sign > 0 else arc[::-1]
            else:
                pts += floor
        return np.array([(r * math.cos(a), r * math.sin(a)) for r, a in pts])


class Planetary:
    """Sun in the middle, planets around it, a toothed ring outside. The ring is held; the planets' carrier turns."""

    def __init__(self, module=1.5, sun=18, planet=18, planets=3, thin=0.2, width=12.0):
        self.zs, self.zp, self.zr, self.n = sun, planet, sun + 2 * planet, planets
        if (self.zs + self.zr) % planets:
            raise ValueError("these tooth counts do not let the planets sit at equal angles")
        self.sun, self.planet = Gear(module, sun, thin), Gear(module, planet, thin)
        self.ring = Gear(module, self.zr, thin, space=True)
        self.arm = module * (sun + planet) / 2
        self.width, self.m, self.thin = width, module, thin
        self.ratio = 1 + self.zr / self.zs

    def fatter(self, d):
        """Every tooth surface standing proud by d: the gears grow and the gaps in the ring shrink."""
        out = copy(self)
        out.sun, out.planet, out.ring = self.sun.fatter(d), self.planet.fatter(d), self.ring.fatter(-d)
        return out

    def pose(self, turn):
        """Every gear's angle when the sun has turned by `turn`: carrier, and for each planet its place and its spin."""
        c = turn / self.ratio
        out = []
        for k in range(self.n):
            p = 2 * math.pi * k / self.n
            # at rest: a planet's gap faces the sun's tooth where the two meet
            rest = p + math.pi - (2 * math.pi / self.zp) * (0.5 - p * self.zs / (2 * math.pi))
            out.append((p + c, rest + c - (turn - c) * self.zs / self.zp))
        return c, out

    def ring_rest(self):
        """The ring's angle that lets planet 0 sit in it, and the others too if the tooth counts are right."""
        p, spin = self.pose(0.0)[1][0]
        return p - ((p - spin) * self.zp / (2 * math.pi) % 1.0) * 2 * math.pi / self.zr
