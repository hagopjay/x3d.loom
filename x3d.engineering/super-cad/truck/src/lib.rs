//! monsterTruck solids to exact X3D and back.
//!
//! A CAD face is a smooth surface with a boundary drawn on it. X3D 4.0 has that node: `NurbsTrimmedSurface` with
//! `Contour2D` loops. [`to_x3d`] writes one `CADFace` per face with no triangles, [`from_x3d`] reads the same file into
//! monsterTruck faces that share numbered edges, whoever wrote it (this crate or the OpenCASCADE side in `supercad/`).

pub mod gears;
pub mod parts;
mod read;
pub mod web;
mod write;

pub use read::from_x3d;
pub use write::{part, to_x3d};

use monstertruck::meshing::prelude::*;
use monstertruck::modeling::{Curve, Surface};
use monstertruck::topology::compress::CompressedShell;

pub type Skin = CompressedShell<Point3, Curve, Surface>;

#[derive(Debug)]
pub struct Trouble(pub String);
impl std::fmt::Display for Trouble {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result { f.write_str(&self.0) }
}
impl std::error::Error for Trouble {}
pub(crate) fn trouble<T>(s: impl Into<String>) -> Result<T, Trouble> { Err(Trouble(s.into())) }

/// Volume, area and whether the drawn skin is watertight, from monsterTruck's own triangles at `tol`.
pub struct Measured {
    pub volume: f64,
    pub area: f64,
    pub closed: bool,
    pub triangles: usize,
    pub missing_faces: usize,
}

macro_rules! measure_shell {
    ($shell:expr, $tol:expr) => {{
        let meshed = $shell.robust_triangulation($tol);
        let missing = meshed.faces.iter().filter(|f| f.surface.is_none()).count();
        let mut mesh = meshed.to_polygon();
        mesh.put_together_same_attrs(TOLERANCE * 50.0).remove_degenerate_faces().remove_unused_attrs();
        let area: f64 = mesh.faces().triangle_iter().map(|t| {
            let p: Vec<Point3> = t.iter().map(|v| mesh.positions()[v.pos]).collect();
            (p[1] - p[0]).cross(p[2] - p[0]).magnitude() / 2.0
        }).sum();
        Measured {
            volume: mesh.volume(),
            area,
            closed: mesh.shell_condition() == ShellCondition::Closed,
            triangles: mesh.faces().triangle_iter().count(),
            missing_faces: missing,
        }
    }};
}

/// Area of each face on its own, for finding the one that went wrong.
pub fn face_areas(shell: &Skin, tol: f64) -> Vec<f64> {
    shell.robust_triangulation(tol).faces.iter().map(|f| f.surface.as_ref().map_or(-1.0, |m| {
        m.faces().triangle_iter().map(|t| {
            let p: Vec<Point3> = t.iter().map(|v| m.positions()[v.pos]).collect();
            (p[1] - p[0]).cross(p[2] - p[0]).magnitude() / 2.0
        }).sum()
    })).collect()
}

/// Measure one skin of a solid.
pub fn measure(shell: &Skin, tol: f64) -> Measured { measure_shell!(shell, tol) }

/// Measure every solid in a STEP file with monsterTruck's own reader.
pub fn measure_step(text: &str, tol: f64) -> Result<Vec<Measured>, Trouble> {
    use monstertruck::step::load::Table;
    let table = Table::from_step(text).map_err(|e| Trouble(format!("{e:?}")))?;
    let mut out = Vec::new();
    for solid in table.manifold_solid_brep.values() {
        let c = table.to_compressed_solid(solid).map_err(|e| Trouble(e.to_string()))?;
        for shell in &c.boundaries {
            out.push(measure_shell!(shell, tol));
        }
    }
    Ok(out)
}

/// A STEP file in millimetres, from monsterTruck's own writer. It carries no date, so the same part gives the same file.
pub fn to_step(solid: &monstertruck::modeling::Solid, name: &str) -> Result<String, Trouble> {
    use monstertruck::step::save::{CompleteStepDisplay, StepHeaderDescriptor, StepModel};
    let solid = solid.compress();
    let header = StepHeaderDescriptor {
        file_name: name.into(), time_stamp: "1970-01-01T00:00:00".into(), authors: vec![], organization: vec![],
        organization_system: "super-cad".into(), authorization: String::new(),
    };
    Ok(CompleteStepDisplay::new(StepModel::from(&solid), header).to_string())
}
