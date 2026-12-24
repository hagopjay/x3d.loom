# super-cad: exact CAD in X3D

STEP, monsterTruck and OpenSCAD go into X3D and come out again with their curves intact. No triangles are involved unless a format needs them. Built 24 December 2026. For what this could become, read [VISION.md](VISION.md).

Worked example, **not for construction**. No licensed engineer has reviewed it.

## How a solid becomes X3D

```
one solid  →  CADPart     name, unit, volume, area, who made it, its recipe if it has one
one face   →  CADFace     what it was (plane, cylinder, ...), which way it faces, the numbers of its edges and corners
its shape  →  NurbsTrimmedSurface with CoordinateDouble, control points already multiplied by their weights
its edge   →  Contour2D of NurbsCurve2D
```

Only standard X3D 4.0 nodes. A reader that ignores the metadata still draws the part. A reader that uses it gets a closed solid back, with cylinders that are cylinders again.

## What was measured

| Check | Result | Receipt |
|---|---|---|
| STEP → X3D → solid, 39 solids from public files | 39 closed and valid, all 1,666 faces, worst volume error 2.5e-7 | `results/corpus.json` |
| Gearbox, 14 parts from three kernels | every gate passes, 5 of 5 planted faults caught | `results/verdict.json` |
| monsterTruck reads all 14 parts | all closed, volumes within 0.06 % (its own measuring uses triangles) | `results/verdict.json` |
| Teeth | no contact in 367 poses, smallest gap 0.184 mm | `results/verdict.json` |
| Speed-up under load | MuJoCo and a hand sum agree to 14 digits | `results/verdict.json` |
| Strength at 50 N on the handle, in nylon | teeth 1.83, shaft 1.76 (the first shaft had only 1.30 and was changed) | `results/strength.json` |
| Gear maker page, every tooth count its sliders allow | 475 pairs, none touch | `results/sweep.json` |
| What each format keeps | below | `results/doors.json` |

**What survives each way out**

| Format | Size | Shape | Colour | Motion | Mass | Recipe |
|---|---|---|---|---|---|---|
| exact X3D | 3.9 MB | exact | yes | yes | yes | yes |
| STEP | 7.4 MB | exact | yes | no | no | no |
| light X3D | 2.5 MB | 68,430 triangles, volume off by 0.08 % | yes | yes | yes | text only |
| 3MF | 0.9 MB | the same triangles | yes | no | no | no |
| USD, through Blender | 2.2 MB | the same triangles | yes | yes | no | no |
| URDF | 2 KB | none | no | joints that copy the crank | yes | no |

**Read this before printing.** The teeth can take about 0.09 mm of swelling on each surface, and the printer's data sheet promises only 0.3 mm. Print one sun and one planet first. If they bind, raise `thin` in `gearbox.py` and rebuild.

## Run it

```sh
python3.12 -m venv cad && . cad/bin/activate
pip install -r requirements.txt                # and OpenSCAD 2021.01 on the path
(cd truck && cargo build --release)            # monsterTruck side; Rust 1.97 was used
export X3D_TRUCK=$PWD/truck/target/release/x3d-truck

python gearbox.py --truck $X3D_TRUCK           # scenes/gearbox.x3d and doors/   (about 1 min)
python strength.py                             # results/strength.json
python check.py --truck $X3D_TRUCK             # the judge                       (about 1 min)
python -m pytest tests -q                      # 15 tests, half a minute
python -m supercad.weigh scenes/gearbox.x3d    # volume and area of any exact X3D, numpy only
```

The gear maker page: `rustup target add wasm32-unknown-unknown`, then `cargo build --release --lib --target wasm32-unknown-unknown` in `truck/`, then `python web/build.py truck/target/wasm32-unknown-unknown/release/x3d_truck.wasm site` and open `site/index.html`.

**With Blender.** Import `doors/gearbox-light.x3d` with our X3D add-on, call `touch.remember()`, work, call `touch.changes()`, then `python -m supercad.carry scenes/gearbox.x3d edits.json out.x3d`. Blender only ever sees triangles, and only its *changes* travel back. A part's slider is a custom property named `recipe.NAME`. `blender/demo.py` plays the whole trip, including a stretched bolt and a sculpted pin, which are both refused.

## Where things are

| File | Role |
|---|---|
| `supercad/exact.py`, `restore.py` | OpenCASCADE solid ⇄ X3D, and planes and cylinders back from smooth surfaces |
| `supercad/weigh.py` | the ruler: volume, area, centre and inertia from the X3D text, sharing no code with a kernel |
| `supercad/scad.py` | OpenSCAD program → exact solid → X3D with sliders, and back to `.scad` |
| `supercad/carry.py`, `blender/` | edits from elsewhere onto the exact file |
| `truck/` | the same bridge in Rust for monsterTruck, plus involute gears and the browser version |
| `gearbox.py`, `strength.py`, `check.py` | the machine, its strength and its judge |
| `corpus.py`, `doors.py`, `web/sweep.py` | the wide tests |

## Limits

- monsterTruck: edges made by cutting one curved solid from another are about 2 µm off, and a hole cut in a lathe-turned disc gave an invalid solid. Ask it for faces that bend less than a full turn (`split=True`), because it loses its way on closed ones.
- OpenSCAD: Minkowski sums, twisted extrusions and most hulls fall back to facets. The receipt lists each one.
- Viewers: only X_ITE 16.9.3 was tried. A few tiny speckles show at trimmed edges when far zoomed out.
- One solid (1,018 faces) needed almost two minutes. The slow step is sewing it closed in OpenCASCADE.
- The public STEP files are not in this folder. They came from the `pythonocc-demos` repository. `corpus.py` takes any folder of STEP files.
