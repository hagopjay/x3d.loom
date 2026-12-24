//! Parts born in monsterTruck: no other CAD program touches them before they are X3D.
use crate::{Trouble, trouble};
use monstertruck::modeling::*;
use std::{f64::consts::PI, result::Result};

pub fn block(x: f64, y: f64, z: f64) -> Solid {
    let v = builder::vertex(Point3::origin());
    let e = builder::extrude(&v, Vector3::unit_x() * x);
    let f = builder::extrude(&e, Vector3::unit_y() * y);
    builder::extrude(&f, Vector3::unit_z() * z)
}

pub fn rod(foot: Point3, r: f64, length: f64) -> Result<Solid, Trouble> {
    let v = builder::vertex(foot + Vector3::unit_x() * r);
    let w = builder::revolve(&v, foot, Vector3::unit_z(), builder::SweepAngle::Closed, 4);
    let f = builder::try_attach_plane(&[w]).map_err(|e| Trouble(e.to_string()))?;
    Ok(builder::extrude(&f, Vector3::unit_z() * length))
}

/// Turn a closed outline of (radius, height) corners about the z axis: a lathe.
pub fn turned(p: &[(f64, f64)]) -> Result<Solid, Trouble> {
    // walked the other way round: an outline that runs counter-clockwise turns into a solid that is inside out, and the
    // kernel says nothing. Only its negative volume does.
    let v: Vec<_> = p.iter().rev().map(|&(r, z)| builder::vertex(Point3::new(r, 0.0, z))).collect();
    let w: Wire = (0..p.len()).map(|i| builder::line(&v[i], &v[(i + 1) % p.len()])).collect();
    let f = builder::try_attach_plane(&[w]).map_err(|e| Trouble(e.to_string()))?;
    Ok(builder::revolve(&f, Point3::origin(), Vector3::unit_z(), builder::SweepAngle::Closed, 4))
}

/// Volume of a turned part by Pappus and Green, straight from its corners.
pub fn turned_volume(p: &[(f64, f64)]) -> f64 {
    let n = p.len();
    (0..n).map(|i| {
        let ((r, z), (q, y)) = (p[i], p[(i + 1) % n]);
        PI / 3.0 * (r * r + r * q + q * q) * (y - z)
    }).sum()
}

/// A turned part moved to stand on its own spot.
fn standing(profile: &[(f64, f64)], at: (f64, f64)) -> Result<(Solid, f64), Trouble> {
    let s = turned(profile)?;
    Ok((builder::translated(&s, Vector3::new(at.0, at.1, 0.0)), turned_volume(profile)))
}

fn minus(a: &Solid, b: &Solid) -> Result<Solid, Trouble> {
    monstertruck::solid::difference(a, b, 0.01).map_err(|e| Trouble(format!("{e}")))
}

/// The sizes of the gearbox's own parts that a fit depends on, in mm. Everything else about them is fixed.
#[derive(Clone, Copy)]
pub struct Sizes {
    /// radius of the carrier's three pin holes
    pub pin_hole: f64,
    /// radius of the hole the input shaft runs through, in carrier and drum
    pub shaft_hole: f64,
}

impl Default for Sizes {
    fn default() -> Self {
        Self { pin_hole: 4.0, shaft_hole: 5.9 }
    }
}

/// Named parts with the volume that arithmetic gives, so the kernel is judged by a formula and not by itself.
pub fn named(name: &str, size: Sizes) -> Result<(Solid, f64), Trouble> {
    Ok(match name {
        "block" => (block(40.0, 30.0, 20.0), 24000.0),
        "punched" => {
            let s = minus(&block(40.0, 30.0, 20.0), &rod(Point3::new(20.0, 15.0, -5.0), 8.0, 30.0)?)?;
            (s, 24000.0 - PI * 64.0 * 20.0)
        }
        "manifold" => {
            let mut s = block(60.0, 40.0, 20.0);
            let mut v = 48000.0;
            for (x, y, r) in [(15.0, 20.0, 8.0), (38.0, 12.0, 5.0), (38.0, 29.0, 6.0), (52.0, 20.0, 3.0)] {
                s = minus(&s, &rod(Point3::new(x, y, -5.0), r, 30.0)?)?;
                v -= PI * r * r * 20.0;
            }
            (s, v)
        }
        "bush" => {
            // a stepped bush, turned on a lathe: profile revolved about z
            let p = [(6.0, 0.0), (18.0, 0.0), (18.0, 5.0), (11.0, 8.0), (11.0, 25.0), (6.0, 25.0)];
            (turned(&p)?, turned_volume(&p))
        }
        // ---- the gearbox's own parts, in assembly coordinates (mm)
        "carrier" => {
            // the disc that carries the planets: drawn flat with every hole in it, then given its thickness. No cutting,
            // so every hole edge is a true circle
            let ring = |x: f64, y: f64, r: f64| -> Wire {
                let foot = Point3::new(x, y, 12.6);
                builder::revolve(&builder::vertex(foot + Vector3::unit_x() * r), foot, Vector3::unit_z(), builder::SweepAngle::Closed, 4)
            };
            let mut wires = vec![ring(0.0, 0.0, 37.0), ring(0.0, 0.0, size.shaft_hole).inverse()];
            let mut area = PI * (37.0 * 37.0 - size.shaft_hole * size.shaft_hole);
            for k in 0..6 {
                let a = PI / 3.0 * k as f64;
                let r = if k % 2 == 0 { size.pin_hole } else { 8.0 };        // three pin holes, and three windows to see the gears
                wires.push(ring(27.0 * a.cos(), 27.0 * a.sin(), r).inverse());
                area -= PI * r * r;
            }
            let f = builder::try_attach_plane(&wires[..]).map_err(|e| Trouble(e.to_string()))?;
            (builder::extrude(&f, Vector3::unit_z() * 6.0), area * 6.0)
        }
        "drum" => {
            // what the rope winds on, turned on a lathe
            let p = [(size.shaft_hole, 18.6), (15.0, 18.6), (15.0, 38.0), (20.0, 38.0), (20.0, 41.5), (size.shaft_hole, 41.5)];
            (turned(&p)?, turned_volume(&p))
        }
        "pin0" | "pin1" | "pin2" => {
            let a = 2.0 * PI / 3.0 * f64::from(name.as_bytes()[3] - b'0');
            standing(&[(1.5, 0.0), (3.5, 0.0), (4.0, 0.5), (4.0, 18.1), (3.5, 18.6), (1.5, 18.6)], (27.0 * a.cos(), 27.0 * a.sin()))?
        }
        _ => return trouble(format!("no part called {name}")),
    })
}

pub const NAMES: [&str; 9] = ["block", "punched", "manifold", "bush", "carrier", "drum", "pin0", "pin1", "pin2"];
