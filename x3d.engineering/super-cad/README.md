# super-cad: exact CAD in X3D

STEP, monsterTruck and OpenSCAD go into X3D and come out again with their curves intact. No triangles are involved unless a format needs them. Built 24 December 2026. For what this could become, read [VISION.md](VISION.md).

Worked example, **not for construction**. No licensed engineer has reviewed it.

## How a solid becomes X3D

```
one solid  →  CADPart     name, unit, volume, area, who made it, its recipe if it has one
one face   →  CADFace     what it was (plane, cylinder, ...), which way it faces, the numbers of its edges and corners
its shape  →  NurbsTrimmedSurface with CoordinateDouble, control points already multiplied by their weights
its edge   →  Contour2D of NurbsCurve2D
its rules  →  how wrong each face may be, as metadata on the part, and on each face the names of the rules that govern it
```

Only standard X3D 4.0 nodes. A reader that ignores the metadata still draws the part. A reader that uses it gets a closed solid back, with cylinders that are cylinders again.

## What was measured

| Check | Result | Receipt |
|---|---|---|
| STEP → X3D → solid, 39 solids from public files | 39 closed and valid, all 1,666 faces, worst volume error 2.5e-7 | `results/corpus.json` |
| Gearbox, 14 parts from three kernels | all 16 gates pass, 9 of 9 planted faults caught | `results/verdict.json` |
| monsterTruck reads all 14 parts | all closed, volumes within 0.06 % (its own measuring uses triangles) | `results/verdict.json` |
| Teeth | no contact in 367 poses, smallest gap 0.323 mm | `results/verdict.json` |
| Speed-up under load | MuJoCo and a hand sum agree to 14 digits | `results/verdict.json` |
| Strength at 50 N on the handle, in nylon | teeth 1.63, shaft 1.76, asked 1.5. With every surface as far inside as the printer allows: teeth 1.25, shaft 1.61 | `results/strength.json` |
| Gear maker page, every tooth count its sliders allow | 475 pairs, none touch | `results/sweep.json` |
| Tolerances: STEP → X3D → STEP, 15 public NIST parts | 643 of 643 rules that sit on a part survive, none added. 33 more sit on helper lines and are left out, and so are datum targets | `results/pmi.json` |
| The gearbox at its worst, ± 0.3 mm | goes together with 0.029 mm to spare. The first design is 0.30 mm too tight and does not | `results/fits.json`, `fits-first.json` |
| Fat parts built for real and laid together | no overlap 3 % under the predicted limit (0.164 mm per surface), overlap 3 % over it | `results/worst.json` |
| What each format keeps | below | `results/doors.json` |

**What survives each way out**

| Format | Size | Shape | Colour | Motion | Mass | Recipe | Tolerances |
|---|---|---|---|---|---|---|---|
| exact X3D | 4.1 MB | exact | yes | yes | yes | yes | yes |
| STEP | 7.7 MB | exact | yes | no | no | no | yes, all 55 |
| light X3D | 2.6 MB | 68,462 triangles, volume off by 0.08 % | yes | yes | yes | text only | text only |
| 3MF | 0.9 MB | the same triangles | yes | no | no | no | no |
| USD, through Blender | 2.2 MB | the same triangles | yes | yes | no | no | no |
| URDF | 2 KB | none | no | joints that copy the crank | yes | no | no |

## Does it still fit when every part is at its worst?

`stack.py` reads the X3D file and nothing else. It finds every place where two parts can touch, lets every surface stick out as far as its rule allows, and looks for a way to lay the parts together. If there is none, it names the parts that hold each other and the size to change.

Why that is enough: if the fattest parts fit, every allowed set fits, because each real part lies inside its fat twin. And the fat parts are allowed too, so if they jam, some allowed set jams.

| Who makes the parts | Allowed on a size | First design | Now |
|---|---|---|---|
| Desktop filament printer | ± 0.5 mm | 0.50 mm too tight | 0.17 mm too tight |
| Powder printer (MJF, SLS) | ± 0.3 mm | 0.30 too tight | fits, 0.03 left |
| Powder printer, as measured | ± 0.26 to 0.33 | 0.26 too tight | fits, 0.06 left |
| Industrial resin printer | ± 0.13 to 0.19 | 0.13 too tight | fits, 0.14 left |
| CNC mill, plastic | ± 0.1 to 0.3 | 0.20 too tight | fits, 0.10 left |
| CNC mill, metal | ± 0.05 to 0.15 | 0.10 too tight | fits, 0.15 left |

The sources of the allowed errors are in `design.py`. The room has a price: the crank has about 10 degrees of free play, and up to 18 at worst. The drum and the pins must be glued to the carrier, and the crank to the shaft; nothing else keeps them from turning.

**Print one sun and one planet before you print the set.** The sums say they fit. Nobody has held them yet.

**See it.** Open `scenes/gearbox.x3d` and go to the viewpoint "How wrong each part may be": the machine stops, comes apart and shows its rules. `web/fits.py` builds a page where you pick the machine shop.

## Run it

```sh
python3.12 -m venv cad && . cad/bin/activate
pip install -r requirements.txt                # and OpenSCAD 2021.01 on the path
(cd truck && cargo build --release)            # monsterTruck side; Rust 1.97 was used
export X3D_TRUCK=$PWD/truck/target/release/x3d-truck

python gearbox.py --truck $X3D_TRUCK           # scenes/gearbox.x3d and doors/   (about 1 min)
python strength.py                             # results/strength.json
python stack.py                                # does it fit at its worst?       (about 1 min)
python stack.py --first --truck $X3D_TRUCK     # the same for the first design. Ends with 1, because it does not
python worst.py --truck $X3D_TRUCK             # builds the fat parts and lays them together (1 min)
python check.py --truck $X3D_TRUCK             # the judge                       (about 1 min)
python -m pytest tests -q                      # 26 tests, half a minute
python -m supercad.weigh scenes/gearbox.x3d    # volume and area of any exact X3D, numpy only
python -m supercad.tolerance part.step part.x3d    # STEP with its tolerances to X3D, or the other way round
python web/fits.py site                        # the machine shop page                (1 min)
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
| `supercad/tolerance.py` | the rules on X3D faces, to and from STEP AP242 |
| `supercad/p21.py` | the referee for that: reads STEP text by itself, without a kernel |
| `supercad/fits.py` | finds the fits and works out the worst case, the chain to blame, the smallest repair and the free play |
| `supercad/notes.py` | the rules written in 3D beside their parts, on their own viewpoint |
| `design.py` | the sizes, first and now, and what each kind of machine shop promises |
| `gearbox.py`, `strength.py`, `stack.py`, `worst.py`, `check.py` | the machine, its strength, its worst case and its judge |
| `corpus.py`, `pmi_census.py`, `doors.py`, `web/sweep.py` | the wide tests |

## Limits

- The worst case covers size, place and shape through one zone per surface. It does not yet use the bonus of a maximum-material rule, surface texture, heat or a part that bends. It says whether the parts can be laid together at rest; `check.py` turns the fat gears through a full cycle.
- The share of sets that would fit assumes errors scattered evenly round nominal. A real print leans one way.
- Reading STEP, 33 of 676 NIST rules hang on centre lines and helper sheets. They are counted and left out. So are datum targets on the way out.
- monsterTruck: edges made by cutting one curved solid from another are about 2 µm off, and a hole cut in a lathe-turned disc gave an invalid solid. Ask it for faces that bend less than a full turn (`split=True`), because it loses its way on closed ones.
- OpenSCAD: Minkowski sums, twisted extrusions and most hulls fall back to facets. The receipt lists each one.
- Viewers: only X_ITE 16.9.3 was tried. A few tiny speckles show at trimmed edges when far zoomed out.
- One solid (1,018 faces) needed almost two minutes. The slow step is sewing it closed in OpenCASCADE.
- The public STEP files are not in this folder. The 39 solids came from the `pythonocc-demos` repository. The 15 parts with tolerances were made by the National Institute of Standards and Technology (NIST), which does not endorse this work. `corpus.py` and `pmi_census.py` take any folder of STEP files.
