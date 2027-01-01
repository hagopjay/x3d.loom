//! Involute gears born in monsterTruck: the same formulas as `supercad/gear.py`, written again from the start.
use crate::{Trouble, trouble};
use monstertruck::modeling::*;
use std::{f64::consts::PI, result::Result};

fn inv(a: f64) -> f64 { a.tan() - a }

/// One toothed outline, lengths in mm. `space` makes the hole of an internal gear: taller and wider than a tooth.
pub struct Gear {
    pub teeth: usize,
    pub tip: f64,
    pub root: f64,
    base: f64,
    /// Where the flank begins. An involute leaves its base circle with no speed at all, and a curve that stands still is a
    /// place where every kernel's search goes astray, so the flank starts 0.2 % further out.
    foot: f64,
    half: f64,
    fillet: f64,
}

const PRESSURE: f64 = 20.0 * PI / 180.0;

impl Gear {
    pub fn new(module: f64, teeth: usize, thin: f64, space: bool) -> Gear {
        let r = module * teeth as f64 / 2.0;
        let base = r * PRESSURE.cos();
        let (up, down) = if space { (1.25, 1.0) } else { (1.0, 1.25) };
        let root = r - down * module;
        let foot = root.max(base * 1.002);
        let room = if root > base { 0.0 } else { (foot * foot - root * root) / (2.0 * root) };
        Gear {
            teeth, base, foot, root,
            tip: r + up * module,
            half: PI / (2.0 * teeth as f64) + if space { thin } else { -thin } / (2.0 * r),
            fillet: if space || room <= 0.0 { 0.0 } else { room.min(0.38 * module) },
        }
    }

    /// Half the angle a tooth fills at radius `r`.
    pub fn lean(&self, r: f64) -> f64 { self.half + inv(PRESSURE) - inv((self.base / r).min(1.0).acos()) }

    /// How far the string has unrolled at the bottom and at the top of the flank.
    fn unrolled(&self) -> (f64, f64) {
        let t = |r: f64| ((r / self.base).powi(2) - 1.0).max(0.0).sqrt();
        (t(self.foot), t(self.tip))
    }

    fn knee(&self) -> f64 { ((self.root + self.fillet).powi(2) - self.fillet.powi(2)).sqrt() }
    fn bow(&self) -> f64 { (self.fillet / (self.root + self.fillet)).asin() }

    /// Area inside the outline, piece by piece in closed form. Nothing here looks at the CAD shape.
    pub fn area(&self) -> f64 {
        let (a, b) = self.unrolled();
        let (f, bow, side) = (self.fillet, self.bow(), self.lean(self.foot));
        let flank = self.base * self.base * (b.powi(3) - a.powi(3)) / 6.0;
        let top = self.tip * self.tip * self.lean(self.tip);
        let corner = (self.knee() * f - f * f * (PI / 2.0 - bow)) / 2.0;
        let floor = self.root * self.root * (PI / self.teeth as f64 - side - bow);
        self.teeth as f64 * (2.0 * flank + top + 2.0 * corner + floor)
    }

    /// The outline as one closed wire at height `z`, first tooth pointing along x.
    pub fn wire(&self, z: f64) -> Wire {
        let at = |r: f64, a: f64| Point3::new(r * a.cos(), r * a.sin(), z);
        let pitch = 2.0 * PI / self.teeth as f64;
        let (a, b) = self.unrolled();
        let (f, bow, knee) = (self.fillet, self.bow(), self.knee());
        let foot = self.foot;
        let (side, end) = (self.lean(foot), self.lean(self.tip));
        // one flank as a single curve of degree 9 through ten points spaced so that the error stays level along it
        const N: usize = 10;
        let nodes: Vec<f64> = (0..N).map(|i| (1.0 - (PI * i as f64 / (N - 1) as f64).cos()) / 2.0).collect();
        let on = |c: f64, sign: f64, s: f64| {
            let r = self.base * (1.0 + (a + (b - a) * s).powi(2)).sqrt();
            at(r, c + sign * self.lean(r))
        };
        let flank = |c: f64, sign: f64| -> Vec<Point3> {
            let pts: Vec<_> = nodes.iter().map(|&s| (s, on(c, sign, if sign < 0.0 { s } else { 1.0 - s }))).collect();
            BsplineCurve::interpolate(KnotVector::bezier_knot(N - 1), pts).control_points().clone()
        };
        let line = foot > knee + 1e-9;
        let start = builder::vertex(at(if line { knee } else { foot }, -side));
        let (mut last, mut edges) = (start.clone(), Vec::new());
        for k in 0..self.teeth {
            let c = k as f64 * pitch;
            let mut go = |to: Point3, shape: &dyn Fn(&Vertex, &Vertex) -> Edge, close: bool| {
                let v = if close { start.clone() } else { builder::vertex(to) };
                edges.push(shape(&last, &v));
                last = v;
            };
            let straight = |p: &Vertex, q: &Vertex| builder::line(p, q);
            let arc = |mid: Point3| move |p: &Vertex, q: &Vertex| -> Edge { builder::circle_arc(p, q, mid) };
            if line { go(at(foot, c - side), &straight, false) }
            let up = flank(c, -1.0);
            go(at(self.tip, c - end), &|p, q| builder::bezier(p, q, up[1..N - 1].to_vec()), false);
            go(at(self.tip, c + end), &arc(at(self.tip, c)), false);
            let down = flank(c, 1.0);
            go(at(foot, c + side), &|p, q| builder::bezier(p, q, down[1..N - 1].to_vec()), false);
            if line { go(at(knee, c + side), &straight, false) }
            let (left, right, done) = (c + side, c + pitch - side, k + 1 == self.teeth);
            if f > 0.0 {
                let half = |foot: f64, sign: f64| {
                    let o = at(self.root + f, foot + sign * bow);
                    let d = ((at(knee, foot) - o) + (at(self.root, foot + sign * bow) - o)).normalize();
                    o + d * f
                };
                go(at(self.root, left + bow), &arc(half(left, 1.0)), false);
                go(at(self.root, right - bow), &arc(at(self.root, (left + right) / 2.0)), false);
                go(at(knee, right), &arc(half(right, -1.0)), done);
            } else {
                go(at(self.root, right), &arc(at(self.root, (left + right) / 2.0)), done);
            }
        }
        edges.into_iter().collect()
    }
}

pub fn ring(x: f64, y: f64, z: f64, r: f64) -> Wire {
    let foot = Point3::new(x, y, z);
    builder::revolve(&builder::vertex(foot + Vector3::unit_x() * r), foot, Vector3::unit_z(), builder::SweepAngle::Closed, 4)
}

/// Fill a flat outline with holes in it and give it thickness.
pub fn slab(outer: Wire, holes: Vec<Wire>, thick: f64) -> Result<Solid, Trouble> {
    let mut all = vec![outer];
    all.extend(holes.into_iter().map(|w| w.inverse()));
    let f = builder::try_attach_plane(&all[..]).map_err(|e| Trouble(e.to_string()))?;
    Ok(builder::extrude(&f, Vector3::unit_z() * thick))
}

/// A sun in the middle, planets round it, a toothed ring outside, and the plate that carries the planets.
#[derive(Clone, Copy, Debug)]
pub struct Train { pub module: f64, pub sun: usize, pub planet: usize, pub planets: usize, pub thin: f64, pub width: f64 }

impl Train {
    pub fn ring_teeth(&self) -> usize { self.sun + 2 * self.planet }
    pub fn ratio(&self) -> f64 { 1.0 + self.ring_teeth() as f64 / self.sun as f64 }
    pub fn arm(&self) -> f64 { self.module * (self.sun + self.planet) as f64 / 2.0 }

    pub fn check(&self) -> Result<(), Trouble> {
        if self.planets < 2 || self.sun < 6 || self.planet < 6 || !(self.module > 0.0) || !(self.width > 0.0) { return trouble("that is not a gear train") }
        if (self.sun + self.ring_teeth()) % self.planets != 0 { return trouble("these tooth counts do not let the planets sit at equal angles") }
        let tip = Gear::new(self.module, self.planet, self.thin, false).tip;
        if 2.0 * self.arm() * (PI / self.planets as f64).sin() < 2.0 * tip + 0.5 { return trouble("the planets would touch each other") }
        Ok(())
    }

    /// One part and the volume that the formula gives for it. Names: sun, planet, ring, carrier.
    pub fn part(&self, name: &str) -> Result<(Solid, f64), Trouble> {
        self.check()?;
        let (m, w) = (self.module, self.width);
        let disc = |r: f64| PI * r * r;
        let hole = |teeth: usize| (m * teeth as f64 / 2.0 - 1.25 * m) * 0.42;
        Ok(match name {
            "sun" | "planet" => {
                let g = Gear::new(m, if name == "sun" { self.sun } else { self.planet }, self.thin, false);
                let b = hole(g.teeth);
                (slab(g.wire(0.0), vec![ring(0.0, 0.0, 0.0, b)], w)?, (g.area() - disc(b)) * w)
            }
            "ring" => {
                let g = Gear::new(m, self.ring_teeth(), self.thin, true);
                let out = g.tip + 2.5 * m;
                (slab(ring(0.0, 0.0, 0.0, out), vec![g.wire(0.0)], w)?, (disc(out) - g.area()) * w)
            }
            "carrier" => {
                let (pin, axle, t) = (hole(self.planet) - 0.15, hole(self.sun), 0.4 * w);
                let out = self.arm() + pin + 1.5 * m;
                let mut holes = vec![ring(0.0, 0.0, -t - 0.3, axle)];
                for k in 0..self.planets {
                    let a = 2.0 * PI * k as f64 / self.planets as f64;
                    holes.push(ring(self.arm() * a.cos(), self.arm() * a.sin(), -t - 0.3, pin));
                }
                (slab(ring(0.0, 0.0, -t - 0.3, out), holes, t)?, (disc(out) - disc(axle) - self.planets as f64 * disc(pin)) * t)
            }
            _ => return trouble(format!("no part called {name}")),
        })
    }
}
