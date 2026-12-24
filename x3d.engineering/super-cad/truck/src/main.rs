use std::{env, fs, time::Instant};
use x3d_truck::{face_areas, from_x3d, gears::Train, measure, measure_step, parts, to_step, to_x3d, web::PARTS};

/// `x3d-truck build FOLDER [pin_hole=MM] [shaft_hole=MM]`   every built-in part as FOLDER/NAME.x3d
/// `x3d-truck train FOLDER SUN PLANET PLANETS MODULE THIN WIDTH`   the four parts of a planetary gear, both ways
/// `x3d-truck measure FILE [TOL]`      what monsterTruck makes of an exact X3D file or a STEP file, as JSON
fn main() -> Result<(), Box<dyn std::error::Error>> {
    let a: Vec<String> = env::args().skip(1).collect();
    match a.iter().map(String::as_str).collect::<Vec<_>>()[..] {
        ["build", folder] | ["build", folder, _] | ["build", folder, _, _] => {
            let mut size = parts::Sizes::default();
            for ask in &a[2..] {
                match ask.split_once('=') {
                    Some(("pin_hole", v)) => size.pin_hole = v.parse()?,
                    Some(("shaft_hole", v)) => size.shaft_hole = v.parse()?,
                    _ => return Err(format!("no size called {ask}: pin_hole=MM and shaft_hole=MM can be set").into()),
                }
            }
            for name in parts::NAMES {
                let t = Instant::now();
                let (solid, volume) = parts::named(name, size)?;
                let skins = solid.compress().boundaries;
                fs::write(format!("{folder}/{name}.x3d"), to_x3d(&skins, name, Some(volume))?)?;
                let own: f64 = skins.iter().map(|s| measure(s, 0.02).volume).sum();
                println!("{{\"part\":\"{name}\",\"formula_volume\":{volume},\"own_mesh_volume\":{own},\"faces\":{},\"ms\":{:.1}}}", skins.iter().map(|s| s.faces.len()).sum::<usize>(), t.elapsed().as_secs_f64() * 1e3);
            }
        }
        ["train", folder, sun, planet, planets, module, thin, width] => {
            let t = Train { sun: sun.parse()?, planet: planet.parse()?, planets: planets.parse()?, module: module.parse()?, thin: thin.parse()?, width: width.parse()? };
            for name in PARTS {
                let clock = Instant::now();
                let (solid, volume) = t.part(name)?;
                let skins = solid.compress().boundaries;
                let text = to_x3d(&skins, name, Some(volume))?;
                let ms = clock.elapsed().as_secs_f64() * 1e3;
                println!("{{\"part\":\"{name}\",\"formula_volume\":{volume},\"faces\":{},\"bytes\":{},\"ms\":{ms:.1}}}", skins.iter().map(|s| s.faces.len()).sum::<usize>(), text.len());
                fs::write(format!("{folder}/{name}.x3d"), text)?;
                fs::write(format!("{folder}/{name}.step"), to_step(&solid, name)?)?;
            }
        }
        ["measure", file] | ["measure", file, _] => {
            let tol = a.get(2).and_then(|t| t.parse().ok()).unwrap_or(0.01);
            let text = fs::read_to_string(file)?;
            let rows = if file.ends_with(".x3d") {
                from_x3d(&text)?.iter().map(|(n, s)| (n.clone(), measure(s, tol))).collect::<Vec<_>>()
            } else {
                measure_step(&text, tol)?.into_iter().enumerate().map(|(i, m)| (i.to_string(), m)).collect()
            };
            for (n, m) in rows {
                println!("{{\"part\":\"{n}\",\"volume\":{},\"area\":{},\"closed\":{},\"triangles\":{},\"missing_faces\":{},\"tol\":{tol}}}", m.volume, m.area, m.closed, m.triangles, m.missing_faces);
            }
        }
        ["faces", file] => {
            for (n, s) in from_x3d(&fs::read_to_string(file)?)? {
                for (i, a) in face_areas(&s, 0.02).iter().enumerate() { println!("{n} {i} {a:.3}") }
            }
        }
        _ => eprintln!("x3d-truck build FOLDER [pin_hole=MM] [shaft_hole=MM] | train FOLDER SUN PLANET PLANETS MODULE THIN WIDTH | measure FILE [TOL]"),
    }
    Ok(())
}
