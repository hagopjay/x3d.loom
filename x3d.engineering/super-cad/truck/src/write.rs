use crate::{Skin, Trouble, trouble};
use monstertruck::meshing::prelude::*;
use monstertruck::modeling::{
    BsplineCurve, BsplineSurface, Curve, InnerSpace, KnotVector, Matrix4, NurbsSurface, Point2, Point3, Rad, Surface,
    Transform, Vector3, Vector4,
};
use std::f64::consts::{FRAC_PI_2, PI};
use std::fmt::Write;

/// The face's own coordinates, and how they map to the NURBS that is written.
struct Paper {
    net: BsplineSurface<Vector4>,
    /// For a surface of revolution: which coordinate is the angle, where it starts, and how wide each arc is.
    arc: Option<(usize, f64, f64)>,
}

impl Paper {
    /// An angle is not the parameter of a rational arc. In a 90 degree piece of width `d`, the point at angle `a` sits at
    /// sin(a/2) / (sin(a/2) + sin((d-a)/2)).
    fn place(&self, p: Point2) -> Point2 {
        let Some((axis, start, d)) = self.arc else { return p };
        let pieces = if axis == 0 { self.net.knot_vector_u() } else { self.net.knot_vector_v() }.range_length();
        let x = (p[axis] - start) / d;
        let k = x.floor().clamp(0.0, pieces - 1.0);
        let a = (x - k) * d;
        let (s, r) = ((a / 2.0).sin(), ((d - a) / 2.0).sin());
        let mut q = p;
        q[axis] = k + s / (s + r);
        q
    }
}

fn v4(p: Point3, w: f64) -> Vector4 { Vector4::new(p.x * w, p.y * w, p.z * w, w) }

fn revolved(curve: &Curve, origin: Point3, axis: Vector3, mat: Matrix4, swap: bool, v: (f64, f64)) -> Paper {
    let g = curve.lift_up();
    let pieces = ((v.1 - v.0) / FRAC_PI_2 - 1e-9).ceil().max(1.0) as usize;
    let d = (v.1 - v.0) / pieces as f64;
    let knots_v: Vec<f64> = std::iter::once(0.0).chain((0..=pieces).flat_map(|k| [k as f64; 2])).chain([pieces as f64]).collect();
    let rows: Vec<Vec<Vector4>> = g.control_points().iter().map(|c| {
        let w = c.w;
        let p = Point3::new(c.x / w, c.y / w, c.z / w);
        let foot = origin + axis * (p - origin).dot(axis);
        (0..=2 * pieces).map(|j| {
            let turn = Matrix4::from_axis_angle(axis, Rad(v.0 + d * j as f64 / 2.0));
            let arm = turn.transform_vector(p - foot);
            let h = if j % 2 == 1 { (d / 2.0).cos() } else { 1.0 };
            v4(mat.transform_point(foot + arm / h), w * h)
        }).collect()
    }).collect();
    let mut net = BsplineSurface::new((g.knot_vector().clone(), KnotVector::from(knots_v)), rows);
    if swap {
        net.swap_axes();
    }
    Paper { net, arc: Some((if swap { 0 } else { 1 }, v.0, d)) }
}

fn paper(s: &Surface, u: (f64, f64), v: (f64, f64)) -> Result<Paper, Trouble> {
    let flat = |net| Ok(Paper { net, arc: None });
    match s {
        Surface::Plane(p) => {
            let at = |a, b| v4(p.subs(a, b), 1.0);
            let k = |r: (f64, f64)| KnotVector::from(vec![r.0, r.0, r.1, r.1]);
            flat(BsplineSurface::new((k(u), k(v)), vec![vec![at(u.0, v.0), at(u.0, v.1)], vec![at(u.1, v.0), at(u.1, v.1)]]))
        }
        Surface::BsplineSurface(b) => flat(NurbsSurface::<Vector4>::from(b.clone()).into()),
        Surface::NurbsSurface(n) => flat(n.clone().into()),
        Surface::RevolutionSurface(p) => {
            let e = p.entity();
            let (mat, swap) = (*p.transform(), !p.orientation());
            Ok(revolved(e.entity_curve(), e.origin(), e.axis(), mat, swap, if swap { u } else { v }))
        }
        other => trouble(format!("this writer has no exact form yet for {}", format!("{other:?}").split('(').next().unwrap_or("?"))),
    }
}

/// Where a point of space sits on the face's own paper: the kernel's search, then polished by Newton to round-off.
fn invert(s: &Surface, p: Point3, hint: Option<(f64, f64)>) -> Result<(f64, f64), Trouble> {
    let found = s.search_parameter(p, hint, 100).or_else(|| s.search_nearest_parameter(p, hint, 100))
        .or_else(|| s.search_nearest_parameter(p, None, 100));
    let Some((mut u, mut v)) = found else { return trouble("a boundary point is not on its surface") };
    if let Some((_, hv)) = hint {
        if s.period_v().is_some() { while v - hv > PI { v -= 2.0 * PI } while hv - v > PI { v += 2.0 * PI } }
        let hu = hint.unwrap().0;
        if s.period_u().is_some_and(|q| (q - 2.0 * PI).abs() < 1e-9) { while u - hu > PI { u -= 2.0 * PI } while hu - u > PI { u += 2.0 * PI } }
    }
    for _ in 0..4 {
        let (du, dv, r) = (s.derivative_u(u, v), s.derivative_v(u, v), p - s.subs(u, v));
        let (a, b, c) = (du.dot(du), du.dot(dv), dv.dot(dv));
        let det = a * c - b * b;
        if det.abs() < 1e-18 * (a * c).max(1e-300) || a * c < 1e-20 { break }
        let (e, f) = (du.dot(r), dv.dot(r));
        u += (e * c - f * b) / det;
        v += (f * a - e * b) / det;
    }
    Ok((u, v))
}

/// How many points of a curved boundary are used for the cubic that carries it. Straight pieces need two.
const SAMPLES: usize = 64;

/// One boundary piece on the paper: a straight line if it is one, otherwise a cubic through exact points.
fn drawn(points: &[Point2]) -> BsplineCurve<Point2> {
    let n = points.len();
    let (a, z) = (points[0], points[n - 1]);
    let size = (z - a).magnitude().max(1e-12);
    // how far the walk strays sideways, or turns back. How fast it goes does not matter: a boundary is a place, not a pace
    let way = (z - a) / size;
    let bend = points.iter().map(|p| {
        let q = *p - a;
        let along = q.dot(way);
        (q.x * way.y - q.y * way.x).abs().max(-along).max(along - size)
    }).fold(0.0, f64::max);
    if bend < 1e-9 * size || n < 5 {
        return BsplineCurve::new(KnotVector::bezier_knot(1), vec![a, z]);
    }
    let t: Vec<f64> = (0..n).map(|i| i as f64 / (n - 1) as f64).collect();
    let mut knots = vec![0.0; 4];
    knots.extend((1..n - 3).map(|j| (t[j] + t[j + 1] + t[j + 2]) / 3.0));
    knots.extend([1.0; 4]);
    BsplineCurve::interpolate(KnotVector::from(knots), t.into_iter().zip(points.iter().copied()).collect::<Vec<_>>())
}

/// On a flat face the paper is the plane itself, only tilted, so an edge's own curve can be laid on it as it is: no points
/// taken, nothing fitted. An arc stays an arc.
fn laid(p: &Surface, c: &Curve, forward: bool) -> Option<BsplineCurve<Vector3>> {
    let Surface::Plane(p) = p else { return None };
    let (o, u, v) = (p.origin(), p.axis_u(), p.axis_v());
    let (a, b, d) = (u.dot(u), u.dot(v), v.dot(v));
    let det = a * d - b * b;
    let g = c.lift_up();
    let flat = g.control_points().iter().map(|h| {
        let q = Vector3::new(h.x, h.y, h.z) - o.to_vec() * h.w;
        let (e, f) = (u.dot(q), v.dot(q));
        Vector3::new((e * d - f * b) / det, (f * a - e * b) / det, h.w)
    }).collect();
    let mut out = BsplineCurve::new(g.knot_vector().clone(), flat);
    if !forward { out.invert(); }
    let (a, z) = out.range_tuple();
    if a != 0.0 || (z - a - 1.0).abs() > 1e-15 { out.knot_translate(-a); out.knot_normalize(); }
    Some(out)
}

/// Screen steps for a bend: one for about every four degrees it turns. A straight line needs one, and that is what makes a
/// gear with hundreds of faces quick to open. Only a hint to the viewer; the shape itself has no steps.
fn steps(p: &[Point3]) -> usize {
    let legs: Vec<Vector3> = p.windows(2).map(|w| w[1] - w[0]).filter(|v| v.magnitude() > 1e-12).collect();
    let turn: f64 = legs.windows(2).map(|w| w[0].angle(w[1]).0).sum();
    if turn < 1e-9 { 1 } else { ((turn / 0.07).ceil() as usize).clamp(4, 96) }
}

fn put(out: &mut String, c: &BsplineCurve<Vector3>) {
    let p = c.control_points();
    let bent = p.iter().any(|q| (q.z - 1.0).abs() > 1e-15);
    let weight = if bent { format!(" weight='{}'", join(p.iter().map(|q| q.z))) } else { String::new() };
    let steps = steps(&p.iter().map(|q| Point3::new(q.x / q.z, q.y / q.z, 0.0)).collect::<Vec<_>>());
    writeln!(out, "     <NurbsCurve2D containerField='children' tessellation='{steps}' order='{}' knot='{}' controlPoint='{}'{weight}/>",
        c.degree() + 1, knots(c.knot_vector()), join(p.iter().flat_map(|q| [q.x, q.y]))).unwrap();
}

fn plain(c: &BsplineCurve<Point2>) -> BsplineCurve<Vector3> {
    BsplineCurve::new(c.knot_vector().clone(), c.control_points().iter().map(|p| Vector3::new(p.x, p.y, 1.0)).collect())
}

fn join(v: impl IntoIterator<Item = f64>) -> String {
    let mut s = String::new();
    for x in v {
        if !s.is_empty() { s.push(' ') }
        write!(s, "{}", if x == 0.0 { 0.0 } else { x }).unwrap();
    }
    s
}

fn knots(k: &KnotVector) -> String { join(k.iter().copied()) }

/// One boundary piece: points on the paper, its edge, its first corner, and its curve when that is known exactly.
type Piece = (Vec<Point2>, usize, usize, Option<BsplineCurve<Vector3>>);

/// Write one solid (its skins) as a `CADPart`: every face exact, edges and corners numbered so any reader can close it.
pub fn part(skins: &[Skin], name: &str, volume: Option<f64>) -> Result<String, Trouble> {
    let mut x = String::new();
    let faces: usize = skins.iter().map(|s| s.faces.len()).sum();
    writeln!(x, "<CADPart DEF='{name}' name='{name}'>\n <MetadataSet containerField='metadata' name='cadPart' reference='super-cad/1'>\n  <MetadataString containerField='value' name='unit' value='\"mm\"'/>\n  <MetadataString containerField='value' name='kernel' value='\"monstertruck 0.4.3\"'/>\n  <MetadataInteger containerField='value' name='faces' value='{faces}'/>").unwrap();
    if let Some(v) = volume {
        writeln!(x, "  <MetadataDouble containerField='value' name='volume' value='{v}'/>").unwrap();
    }
    writeln!(x, " </MetadataSet>").unwrap();
    let (mut edge0, mut corner0, mut id) = (0, 0, 0);
    let spare = skins.iter().map(|s| s.edges.len()).sum::<usize>();
    let mut poles = 0;
    for skin in skins {
        for f in &skin.faces {
            let mut hint = None;
            let mut loops: Vec<Vec<Piece>> = Vec::new();
            for wire in &f.boundaries {
                let mut pieces: Vec<Piece> = Vec::new();
                for e in wire {
                    let edge = &skin.edges[e.index];
                    let c = &edge.curve;
                    let from = if e.orientation { edge.vertices.0 } else { edge.vertices.1 };
                    if let Some(flat) = laid(&f.surface, c, e.orientation) {
                        let uv = flat.control_points().iter().map(|h| Point2::new(h.x / h.z, h.y / h.z)).collect();
                        pieces.push((uv, edge0 + e.index, corner0 + from, Some(flat)));
                        continue;
                    }
                    let (a, z) = c.range_tuple();
                    // a first quick walk. Most boundaries run straight along one direction of the surface and need no more
                    let start = hint;
                    let mut uv = Vec::new();
                    for n in [12, SAMPLES] {
                        hint = start;
                        uv = vec![Point2::new(0.0, 0.0); n + 1];
                        // begin one step in, so a pole never sets the angle
                        for i in (1..=n).chain([0]) {
                            if i == 0 { hint = Some((uv[1].x, uv[1].y)) }
                            let t = i as f64 / n as f64;
                            let t = if e.orientation { a + (z - a) * t } else { z - (z - a) * t };
                            let (mut u, mut v) = invert(&f.surface, c.subs(t), hint)?;
                            if let Some((hu, hv)) = hint {              // at a pole one coordinate has no meaning: keep the last
                                if f.surface.derivative_v(u, v).magnitude() < 1e-7 { v = hv }
                                if f.surface.derivative_u(u, v).magnitude() < 1e-7 { u = hu }
                            }
                            hint = Some((u, v));
                            uv[i] = Point2::new(u, v);
                        }
                        hint = Some((uv[n].x, uv[n].y));
                        let still = |k: usize| uv.iter().all(|p| (p[k] - uv[0][k]).abs() < 1e-10);
                        if still(0) || still(1) { break }
                    }
                    pieces.push((uv, edge0 + e.index, corner0 + from, None));
                }
                loops.push(pieces);
            }
            let all = || loops.iter().flatten().flat_map(|p| p.0.iter());
            let span = |k: usize| {
                let (a, z) = all().fold((f64::MAX, f64::MIN), |(a, z), p| (a.min(p[k]), z.max(p[k])));
                (a, z)
            };
            let sheet = paper(&f.surface, span(0), span(1))?;
            let net = &sheet.net;
            let (nu, nv) = (net.control_points().len(), net.control_points()[0].len());
            let pole = |i: usize, j: usize| net.control_points()[i][j];
            let grid = || (0..nv).flat_map(move |j| (0..nu).map(move |i| (i, j)));
            let mut contours = String::new();
            let (mut ids, mut marks) = (Vec::new(), Vec::new());
            for pieces in &loops {
                contours += "    <Contour2D containerField='trimmingContour'>\n";
                let ends: Vec<Point2> = pieces.iter().map(|p| sheet.place(p.0[0])).collect();
                for (k, (uv, e, v, exact)) in pieces.iter().enumerate() {
                    if let Some(c) = exact {
                        put(&mut contours, c);
                        ids.push(*e);
                        marks.push(*v);
                        continue;
                    }
                    let mut on: Vec<Point2> = uv.iter().map(|p| sheet.place(*p)).collect();
                    let (last, next) = (*on.last().unwrap(), ends[(k + 1) % ends.len()]);
                    let gap = (last - next).magnitude();
                    if gap < 1e-7 { *on.last_mut().unwrap() = next }
                    let c = drawn(&on);
                    put(&mut contours, &plain(&c));
                    ids.push(*e);
                    marks.push(*v);
                    if gap >= 1e-7 {                                  // the walk passes over a pole: a line on paper, a point in space
                        put(&mut contours, &plain(&BsplineCurve::new(KnotVector::bezier_knot(1), vec![last, next])));
                        ids.push(spare + poles);
                        marks.push(pieces[(k + 1) % pieces.len()].2);
                        poles += 1;
                    }
                }
                contours += "    </Contour2D>\n";
            }
            let say = |v: &[usize]| v.iter().map(|i| i.to_string()).collect::<Vec<_>>().join(" ");
            writeln!(x, " <CADFace DEF='{name}_f{id}' name='{name}_f{id}'>\n  <MetadataSet containerField='metadata' name='cadFace' reference='super-cad/1'>\n   <MetadataString containerField='value' name='kind' value='\"{}\"'/>\n   <MetadataBoolean containerField='value' name='reversed' value='{}'/>\n   <MetadataInteger containerField='value' name='edges' value='{}'/>\n   <MetadataInteger containerField='value' name='corners' value='{}'/>\n  </MetadataSet>",
                if matches!(f.surface, Surface::Plane(_)) { "plane" } else { "nurbs" }, !f.orientation, say(&ids), say(&marks)).unwrap();
            let at = |i: usize, j: usize| Point3::from_homogeneous(pole(i, j));
            let fine = (
                (0..nv).map(|j| steps(&(0..nu).map(|i| at(i, j)).collect::<Vec<_>>())).max().unwrap_or(1),
                (0..nu).map(|i| steps(&(0..nv).map(|j| at(i, j)).collect::<Vec<_>>())).max().unwrap_or(1),
            );
            writeln!(x, "  <Shape containerField='shape'>\n   <NurbsTrimmedSurface solid='false' uDimension='{nu}' vDimension='{nv}' uOrder='{}' vOrder='{}' uTessellation='{}' vTessellation='{}' uKnot='{}' vKnot='{}' weight='{}'>\n    <CoordinateDouble containerField='controlPoint' point='{}'/>",
                net.udegree() + 1, net.vdegree() + 1, fine.0, fine.1, knots(net.knot_vector_u()), knots(net.knot_vector_v()),
                join(grid().map(|(i, j)| pole(i, j).w)),
                join(grid().flat_map(|(i, j)| { let p = pole(i, j); [p.x, p.y, p.z] }))).unwrap();
            x += &contours;
            x += "   </NurbsTrimmedSurface>\n  </Shape>\n </CADFace>\n";
            id += 1;
        }
        edge0 += skin.edges.len();
        corner0 += skin.vertices.len();
    }
    x += "</CADPart>\n";
    Ok(x)
}

/// A whole X3D 4.0 document with one part in it, lengths in millimetres under a Transform that brings them to metres.
pub fn to_x3d(skins: &[Skin], name: &str, volume: Option<f64>) -> Result<String, Trouble> {
    Ok(format!("<?xml version='1.0' encoding='UTF-8'?>\n<!DOCTYPE X3D PUBLIC \"ISO//Web3D//DTD X3D 4.0//EN\" \"https://www.web3d.org/specifications/x3d-4.0.dtd\">\n<X3D profile='Immersive' version='4.0' xmlns:xsd='http://www.w3.org/2001/XMLSchema-instance' xsd:noNamespaceSchemaLocation='https://www.web3d.org/specifications/x3d-4.0.xsd'>\n<head>\n<component name='CADGeometry' level='2'/>\n<component name='NURBS' level='4'/>\n<component name='Rendering' level='4'/>\n<meta name='title' content='{name}'/>\n<meta name='generator' content='super-cad, monstertruck 0.4.3'/>\n</head>\n<Scene>\n<Transform DEF='Millimetres' scale='0.001 0.001 0.001'>\n<CADAssembly DEF='Assembly' name='Assembly'>\n{}</CADAssembly>\n</Transform>\n</Scene>\n</X3D>\n", part(skins, name, volume)?))
}
