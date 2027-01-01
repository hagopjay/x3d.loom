use crate::{Skin, Trouble, trouble};
use monstertruck::healing::SplitClosedEdgesAndFaces;
use monstertruck::meshing::prelude::*;
use monstertruck::modeling::{BsplineCurve, BsplineSurface, Curve, InnerSpace, KnotVector, Line, NurbsCurve, NurbsSurface, Plane, Point2, Point3, Surface, Vector3, Vector4};
use monstertruck::topology::compress::{CompressedEdge, CompressedEdgeIndex, CompressedFace, CompressedShell};
use roxmltree::Node;
use std::collections::HashMap;

fn floats(n: Node, key: &str) -> Result<Vec<f64>, Trouble> {
    n.attribute(key).unwrap_or("").split(|c: char| c.is_whitespace() || c == ',').filter(|s| !s.is_empty())
        .map(|s| s.parse::<f64>().map_err(|_| Trouble(format!("{key}: {s} is not a number")))).collect()
}
fn whole(n: Node, key: &str, or: usize) -> usize { n.attribute(key).and_then(|v| v.parse().ok()).unwrap_or(or) }
fn even(n: usize, order: usize) -> Vec<f64> {
    let inner = n - order;
    let mut k = vec![0.0; order];
    k.extend((1..=inner).map(|i| i as f64 / (inner + 1) as f64));
    k.extend(vec![1.0; order]);
    k
}
fn said<'a>(face: Node<'a, 'a>, name: &str) -> Option<&'a str> {
    face.descendants().find(|n| n.tag_name().name().starts_with("Metadata") && n.attribute("name") == Some(name) && n.has_attribute("value"))
        .and_then(|n| n.attribute("value"))
}
fn numbers(s: Option<&str>) -> Vec<usize> { s.unwrap_or("").split_whitespace().filter_map(|v| v.parse().ok()).collect() }

fn surface(n: Node) -> Result<NurbsSurface<Vector4>, Trouble> {
    let (nu, nv) = (whole(n, "uDimension", 0), whole(n, "vDimension", 0));
    let (ou, ov) = (whole(n, "uOrder", 3), whole(n, "vOrder", 3));
    let Some(cp) = n.children().find(|c| matches!(c.tag_name().name(), "Coordinate" | "CoordinateDouble")) else { return trouble("a surface without control points") };
    let p = floats(cp, "point")?;
    let mut w = floats(n, "weight")?;
    if w.is_empty() { w = vec![1.0; nu * nv] }
    if p.len() != 3 * nu * nv || w.len() != nu * nv || nu < ou || nv < ov { return trouble("the control net has the wrong size") }
    let (mut ku, mut kv) = (floats(n, "uKnot")?, floats(n, "vKnot")?);
    if ku.is_empty() { ku = even(nu, ou) }
    if kv.is_empty() { kv = even(nv, ov) }
    let net = (0..nu).map(|i| (0..nv).map(|j| {
        let k = j * nu + i;
        Vector4::new(p[3 * k], p[3 * k + 1], p[3 * k + 2], w[k])      // X3D writes the point already times its weight
    }).collect()).collect();
    Ok(NurbsSurface::new(BsplineSurface::new((KnotVector::from(ku), KnotVector::from(kv)), net)))
}

/// A boundary piece on the paper, kept as rational (x w, y w, w).
fn piece(n: Node) -> Result<NurbsCurve<Vector3>, Trouble> {
    let p = floats(n, "controlPoint")?;
    let c = p.len() / 2;
    let order = whole(n, "order", 3);
    let mut w = floats(n, "weight")?;
    if w.is_empty() { w = vec![1.0; c] }
    let mut k = floats(n, "knot")?;
    if k.is_empty() { k = even(c, order) }
    Ok(NurbsCurve::new(BsplineCurve::new(KnotVector::from(k), (0..c).map(|i| Vector3::new(p[2 * i], p[2 * i + 1], w[i])).collect())))
}

/// The same boundary as a curve in space. On a flat face that is exact. On a curved one it is a line when it is straight,
/// otherwise a cubic through points taken from the exact surface.
fn in_space(c: &NurbsCurve<Vector3>, s: &NurbsSurface<Vector4>, flat: bool) -> Curve {
    let (a, z) = c.range_tuple();
    let at = |t: f64| { let q: Point2 = c.subs(t); s.subs(q.x, q.y) };
    let (p, q) = (at(a), at(z));
    let n = 64 * (c.non_rationalized().knot_vector().to_single_multi().0.len() - 1).clamp(1, 3);
    let size = (q - p).magnitude();
    let bend = (1..n).map(|i| {
        let x = at(a + (z - a) * i as f64 / n as f64) - p;
        if size < 1e-12 { x.magnitude() } else { x.cross(q - p).magnitude() / size }
    }).fold(0.0, f64::max);
    if bend < 1e-9 * size { return Curve::Line(Line(p, q)) }
    if flat {
        let (o, u, v) = (s.subs(0.0, 0.0), s.subs(1.0, 0.0), s.subs(0.0, 1.0));
        let g = c.non_rationalized();
        let pts = g.control_points().iter().map(|h| {
            let q = o.to_vec() * h.z + (u - o) * h.x + (v - o) * h.y;
            Vector4::new(q.x, q.y, q.z, h.z)
        }).collect();
        return Curve::NurbsCurve(NurbsCurve::new(BsplineCurve::new(g.knot_vector().clone(), pts)));
    }
    let t: Vec<f64> = (0..=n).map(|i| i as f64 / n as f64).collect();
    let mut k = vec![0.0; 4];
    k.extend((1..n - 2).map(|j| (t[j] + t[j + 1] + t[j + 2]) / 3.0));
    k.extend([1.0; 4]);
    let pts = t.iter().map(|&t| (t, at(a + (z - a) * t))).collect::<Vec<_>>();
    Curve::BsplineCurve(BsplineCurve::interpolate(KnotVector::from(k), pts))
}

/// Every `CADPart` in an X3D document as monsterTruck skins. Needs numbered edges, which both writers here put in.
pub fn from_x3d(text: &str) -> Result<Vec<(String, Skin)>, Trouble> {
    let opt = roxmltree::ParsingOptions { allow_dtd: true, ..Default::default() };
    let doc = roxmltree::Document::parse_with_options(text, opt).map_err(|e| Trouble(e.to_string()))?;
    let mut out = Vec::new();
    for part in doc.descendants().filter(|n| n.has_tag_name("CADPart") && !n.has_attribute("USE")) {
        let name = part.attribute("name").unwrap_or("part").to_string();
        struct Sheet { s: NurbsSurface<Vector4>, flat: bool, turned: bool, loops: Vec<Vec<(NurbsCurve<Vector3>, usize, usize, usize)>> }
        let mut sheets = Vec::new();
        for f in part.descendants().filter(|n| n.has_tag_name("CADFace")) {
            let Some(g) = f.descendants().find(|n| n.has_tag_name("NurbsTrimmedSurface")) else { return trouble("a CADFace without an exact surface") };
            let s = surface(g)?;
            let (ids, marks) = (numbers(said(f, "edges")), numbers(said(f, "corners")));
            let n = s.non_rationalized();
            // flat and evenly spaced: a parallelogram, so paper and space differ only by a tilt and a stretch
            let flat = n.udegree() == 1 && n.vdegree() == 1 && n.control_points().len() == 2 && n.control_points()[0].len() == 2 && {
                let c = n.control_points();
                (c[0][0] + c[1][1] - c[0][1] - c[1][0]).magnitude() < 1e-9 && c.iter().flatten().all(|q| (q.w - 1.0).abs() < 1e-12)
            };
            let (mut at, mut loops) = (0, Vec::new());
            for l in g.children().filter(|n| n.has_tag_name("Contour2D")) {
                let curves: Vec<_> = l.children().filter(|n| n.has_tag_name("NurbsCurve2D")).map(piece).collect::<Result<_, _>>()?;
                let n = curves.len();
                if ids.len() < at + n || marks.len() < at + n { return trouble("the edges are not numbered") }
                loops.push(curves.into_iter().enumerate().map(|(i, c)| (c, ids[at + i], marks[at + i], marks[at + (i + 1) % n])).collect());
                at += n;
            }
            sheets.push(Sheet { s, flat, turned: said(f, "reversed").is_some_and(|v| v.contains("true")), loops });
        }
        let mut corner: HashMap<usize, usize> = HashMap::new();
        let mut vertices: Vec<Point3> = Vec::new();
        let mut edge: HashMap<usize, usize> = HashMap::new();
        let mut edges: Vec<CompressedEdge<Curve>> = Vec::new();
        let mut order: Vec<usize> = (0..sheets.len()).collect();
        order.sort_by_key(|&i| !sheets[i].flat);                       // flat faces first: their boundaries are exact in space
        for &i in &order {
            let h = &sheets[i];
            for (c, id, from, to) in h.loops.iter().flatten() {
                let (a, z) = c.range_tuple();
                let at = |t: f64| { let q: Point2 = c.subs(t); h.s.subs(q.x, q.y) };
                if from == to && (0..5).all(|k| (at(a + (z - a) * k as f64 / 4.0) - at(a)).magnitude() < 1e-6) { continue }   // a pole
                let mut place = |k: &usize, p: Point3| *corner.entry(*k).or_insert_with(|| { vertices.push(p); vertices.len() - 1 });
                let ends = (place(from, at(a)), place(to, at(z)));
                edge.entry(*id).or_insert_with(|| { edges.push(CompressedEdge { vertices: ends, curve: in_space(c, &h.s, h.flat) }); edges.len() - 1 });
            }
        }
        let mut faces = Vec::new();
        for h in &sheets {
            let mut boundaries = Vec::new();
            for l in &h.loops {
                let mut wire = Vec::new();
                for (c, id, from, to) in l {
                    let Some(&k) = edge.get(id) else { continue };
                    let e = &edges[k];
                    let orientation = if from != to { e.vertices.0 == corner[from] } else {
                        let (a, z) = c.range_tuple();
                        let q: Point2 = c.subs(a + (z - a) * 0.2);
                        let p = h.s.subs(q.x, q.y);
                        let (b, y) = e.curve.range_tuple();
                        (e.curve.subs(b + (y - b) * 0.2) - p).magnitude() < (e.curve.subs(b + (y - b) * 0.8) - p).magnitude()
                    };
                    wire.push(CompressedEdgeIndex { index: k, orientation });
                }
                boundaries.push(wire);
            }
            let surface = if h.flat { Surface::Plane(Plane::new(h.s.subs(0.0, 0.0), h.s.subs(1.0, 0.0), h.s.subs(0.0, 1.0))) } else { Surface::NurbsSurface(h.s.clone()) };
            faces.push(CompressedFace { boundaries, orientation: !h.turned, surface });
        }
        let mut skin: Skin = CompressedShell { vertices, edges, faces, vertex_stable_ids: None, edge_stable_ids: None, face_stable_ids: None };
        // monsterTruck wants open edges and open faces. Its own healer cuts closed ones, but it also cuts some that were
        // fine and loses area, so it is only asked when there is something closed to cut.
        let ring = skin.edges.iter().any(|e| e.vertices.0 == e.vertices.1);
        let seam = skin.faces.iter().flat_map(|f| &f.boundaries).any(|w| (0..w.len()).any(|i| w[..i].iter().any(|e| e.index == w[i].index)));
        if ring || seam {
            skin.split_closed_edges_and_faces(0.01);
        }
        out.push((name, skin));
    }
    Ok(out)
}
