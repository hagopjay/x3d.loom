# x3d.export: engine → X3D for the three.js and Babylon bridges

The Bridge Atlas (28 Nov 2026) scored the engine → X3D direction at **0 of 260**: nothing walked a `THREE.Scene` or a `BABYLON.Scene` and wrote X3D. This directory is that writer, plus the gate that grades it, so a round trip through either engine can be measured.

## The result (29 Nov 2026; numbers from `receipts/`, rig below)

| | three.js bridge | Babylon bridge |
|---|--:|--:|
| nodes whose scene comes back from **engine state only** (tags stripped), drawn by X_ITE like the source (AGREE/NEAR) | **95** of the 122 visible nodes | **81** of 122 |
| … of which written as the same node type | 29 | 19 |
| … where the engine already differed from X_ITE, and the file reproduces the engine (engine judge AGREE/NEAR) | +3 | +13 |
| lost: what the engine drew is not in the file | 24 | 27 |
| invisible nodes (events, sound, metadata, physics) the engine scene does not hold | 122 | 122 |
| not run (deferred scenes, as in the atlas) | 16 | 16 |
| **echo**: the bridge's own X3D world written back (carry-through, an upper bound, **not** a grade) | 237 | 233 |
| scenes whose second round trip changes nothing (convergence) | 233 of 256 | 227 of 256 |
| written files valid against x3d-4.0.xsd | 256 of 256 | 255 of 255 of 256 |

**Blender, same corpus and judge** (`tools/blender_roundtrip.py`, x3d-blender-io 2.9.1 on Blender 5.3.0 bpy): 80 of 122 visible nodes come back from Blender data, 17 more only as carried XML (the add-on keeps the authored node without using it, a tag), 25 lost; 242 of 256 converge; 256 of 256 XSD-valid. 55 visible nodes come back through all three; 7 through none (FillProperties, IsoSurfaceVolumeData, LayerSet, LineProperties, TextureBackground, TextureCoordinate3D, Viewport). `receipts/compare.json`.

Corpus: the 244 non-deferred `x3d.render-oracle/scenes-260` scenes (one node under test each) and the 12 `x3d.render-oracle/scenes/lit_*` lighting controls. Lighting controls back AGREE: 12 of 12 on three.js, 11 of 12 on Babylon (lit_texture_pixel: the file reproduces the bridge, whose images are upside down against X_ITE), 11 of 12 through Blender.

**Behaviour** (X3D ROUTE graphs ⇄ glTF KHR_interactivity, judged frame by frame in X_ITE and Babylon): see [`BEHAVIOUR.md`](BEHAVIOUR.md). 180 of 908 ROUTEs carried (exact + pointer tier); Babylon vs X_ITE 69 AGREE, 6 NEAR, 8 FAR over 83 channels (the 8 FAR: a Babylon visibility bug, 11/11 AGREE in the compat variant); planted faults all caught. The compile tier, a KHR_interactivity runtime that runs inside an X3D Script, passes 472 of 492 self-checking subtests: [`INTERACTIVITY.md`](INTERACTIVITY.md).

## Why "echo" is not the score
Both bridges keep the reader's X3D node on every engine object (`userData.node`, `mesh.metadata.shape`, `light.node`). Writing those back out would "cover" 237 nodes tonight and prove nothing about the engine. The walkers never read them, and the harness **strips them while the walk runs** (they are put back after, so the engine keeps drawing). Echo is reported only as the ceiling of what a provenance tag could carry.

## The three judges
1. **Survival**: X_ITE 16.6.0 draws the source and the written file; the render oracle's pre-registered judge (`x3d.render-oracle/tools/oracle.py`, object-pixel MAE: AGREE ≤ 2, NEAR ≤ 8, FAR > 8) grades them. How much X3D gets through the engine.
2. **Engine**: the bridge draws the source and the written file, same judge. Whether the exporter wrote what the engine held, independent of the engine's own conformance. ColorRGBA, MultiTexture and ViewpointGroup are FAR in (1) and AGREE in (2) on three.js: the bridge differs from X_ITE (the atlas already lists them), and the file faithfully keeps the bridge's reading.
3. **Convergence**: the written file is built and walked again; `src/diff.js` (x3d-blender-io's tolerances, 1e-4 abs + rel) must find nothing. This is `E(I(E(I(F)))) = E(I(F))` from x3d-blender-io `docs/IO_SYNC.md`.

**Negative control** (`receipts/three-control-wrong-convention.json`): walking the bridge's three.js scene with the wrong decoding (`CONVENTION=physical`: no attenuation unpacking, shininess / 128, ambient / π) on the 12 lighting scenes and 4 light/material/fog scenes. The pixel judge flags only 3 of 16 (1 FAR, 2 NEAR); convergence fails on **16 of 16**. The fixed point is the sensitive instrument for convention errors; pixels catch the large ones.

## Layout
| file | what |
|---|---|
| `src/catalogue.js` | GENERATED from X3DUOM 4.1 (267 nodes, sha256 `4fc10e8e15c0`) by `tools/gen_catalogue.py`; `--check` fails when stale. Field types, access and defaults come from the standard's object model, never from a binding |
| `src/writer.js` | one writer for every walker; rules W1 to W7 in its header, cases in `cases/writer-cases.json` (shortest float32 text, defaults omitted, names reserved before generated ones, DEF/USE from shared objects, 4.1 only with a 4.1 node) |
| `src/walk-three.js` | THREE scene → IR. Conventions `bridge` (decodes the bridge body's encodings: light × π with attenuation packed in `decay`, Phong shininess × 512, FogExp2 density = range, ambient folded into one AmbientLight, the sky sphere's vertex colours back to skyAngle/skyColor) and `physical` (any other three.js scene) |
| `src/walk-babylon.js` | BABYLON scene → IR, same IR. Convention `bridge` decodes `range` = 1 + a1q + 4096 a2q, spot angle = 2 cutOffAngle, scene ambient, fog density = 2 / range, clockwise MeshBuilder primitives rewound |
| `src/diff.js` | structural diff for the convergence gate |
| `tools/roundtrip.js` | the harness (`ENGINE=three` default, `ENGINE=babylon BABYLON_JS=…`) |
| `tools/judge.py`, `tools/score.py`, `tools/validate.py` | grades, per-node score against the 260, XSD |
| `cases/writer-cases.json` | shared cases for any X3D writer: the add-on's emitter and x3d.wgpu can run the same file |
| `cases/provenance-record.schema.json` | provenance record v1 (draft): the one record Blender, three.js, Babylon and x3d.yjs would keep, with rule E (edit invalidates the record) |

## Run it
```sh
cd x3d.threejs/bridge && npm ci && cd ../../x3d.export
node --test tools/writer.test.js
python3 tools/gen_catalogue.py ../x3d.mandala/vendor/x3d_mcp/src/validation/schemas/X3dUnifiedObjectModel-4.1.xml --check
CHROME=/usr/bin/google-chrome node tools/roundtrip.js /tmp/rt ../x3d.render-oracle/scenes-260/*.x3d ../x3d.render-oracle/scenes/lit_*.x3d
python3 tools/judge.py /tmp/rt && python3 tools/score.py /tmp/rt && python3 tools/validate.py /tmp/rt walked echo
ENGINE=babylon BABYLON_JS=/path/to/babylonjs-9.32.0/babylon.js CHROME=… node tools/roundtrip.js /tmp/rb …   # npm pack babylonjs@9.32.0
```
Rig of every number: Chrome 153.0.8010.12 headless, ANGLE on SwiftShader / llvmpipe (no GPU); three r187; Babylon 9.32.0 on WebGPU SwiftShader with the render oracle's offscreen stub; X_ITE 16.6.0; 128 × 128; lxml over x3d_mcp's vendored x3d-4.0.xsd / x3d-4.1.xsd.

## What is lost, and why (each is a next step)
- **Shader code is not data** (volume styles, FillProperties hatching, wide lines, 3D textures, Babylon's points, lines and unlit textures): the engine holds compiled GLSL/WGSL, not a ComposedShader. L3: carry the source in the provenance record.
- **State outside the scene graph, silently**: LocalFog (a per-mesh `onBeforeRender` closure), Layer, LayerSet, Layout, LayoutLayer and Viewport (renderer passes), GeneratedCubeMapTexture (a shader patch), Text and FontStyle (glyph quads with an atlas). These 12 three.js nodes lose their effect **without a loss line**; making each say so is the first fix.
- **TextureBackground faces**, MultiTexture stages, MovieTexture: L2.
- **Not convergent** on three.js: the volume and 3D-texture scenes, Text, LineProperties, and three Geo scenes (GeoLocation, GeoOrigin, GeoTransform: float32 drift through the geo frame).
- **Echo writer**: 3 files fail the XSD (Layout and Viewport child order, BufferAudioSource writes a live output value). Echo is not the score, but it is the start of the provenance writer.

## Not done
L0 (each engine's own glTF exporter, then the glTF → X3D lane) as a control; animation (L2: AnimationClip / AnimationGroup → TimeSensor + interpolators + ROUTE); the behaviour exporter (ROUTE table, Babylon FlowGraph, KHR_interactivity); a Blender run of the same corpus through x3d-blender-io for a third column; a real GPU.
