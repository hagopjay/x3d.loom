# LEARNINGS: a WebGL2 lane for the Babylon body (from x3d.babylonjs, 19 Dec 2026)

x3d.babylonjs is a standalone viewer and studio around `x3d.webgpu/bridge` (`bundle('body')`, extracted byte for byte). It runs the body on WebGPU or on WebGL2, because WebGL2 is still what many browsers, headless CI machines and Babylon's WebXR layer need. Building it turned up what follows. The changes on this branch are the parts that belong in the Loom.

## What is on this branch

| change | where | why |
|---|---|---|
| `Body.init` takes `opts.backend`: `'webgpu'` (default, unchanged), `'webgl2'`, `'auto'` | `demo/src/brain/body.js` | a host can run the same body where WebGPU is missing; nothing changes for existing pages |
| a WGSL to GLSL ES 3.0 translator and the ShaderMaterial shim that uses it | `bridge/src/webgl2.js` (in the body bundle) | the body writes its own shaders in WGSL only: generated volume programs (one per VolumeData / IsoSurfaceVolumeData / SegmentedVolumeData, built from the render styles), wide-line ribbons, point quads, hatching, unlit. On WebGL2 Babylon looked for `<name>.vertex.fx` on the server (a 404) and the shape was invisible |
| `--webgl2` for the fixture runner | `bridge/tools/run-tests.js` | the same scene specs, pixels included, on the WebGL2 backend |
| unit tests and a corpus of every distinct WGSL program the fixtures make | `bridge/tools/webgl2.test.js`, `bridge/tools/wgsl-corpus/` (44 files) | `npm test` covers the translator without a browser |
| a Text whose fontStyle is a ScreenFontStyle got NaN vertices | `demo/src/brain/body.js` `makeText` | ScreenFontStyle has `pointSize`, not `size`. See below |
| in `'auto'`, a WebGPU start that hangs falls back to WebGL2 on a fresh canvas | `demo/src/brain/body.js` `init` | see lesson 6 |
| TextureProjector's material plugin in GLSL too | `bridge/src/nodes/TextureProjector.js` | the projector did nothing on WebGL2 (`isCompatible` took WGSL only) |
| PixelTexture rows uploaded bottom first (`invertY` false) | `bridge/src/body-br.js` | every PixelTexture was mirrored top to bottom on both backends; see below |
| a ComposedShader's own GLSL runs as written on WebGL2 | `bridge/src/composed-glsl.js` (in the body bundle), fixture `ComposedShader.x3d` | before, any program without a hand-written WGSL port drew with its Material |
| volume programs named by a hash of their source | `bridge/src/nodes/VolumeData.js` | a counter name grew Babylon's shader store and recompiled on every rebuild |
| BallJoint step 9 records the lowest point of the swing | `bridge/fixtures/BallJoint.test.json` | the spec passed or failed by frame rate |
| `"backend": "webgl2"` on a spec step, for our body | `bridge/tools/run-tests.js` | a step only one backend can take (X_ITE always takes it) |

## The translator

It is a small compiler, not text substitution (about 600 lines). It tokenises, parses Babylon's WGSL dialect into a tree, types every expression and prints GLSL:

- `let x = e;` needs a GLSL type, so expressions are typed: builtins by their argument types, swizzles by length, `mat * vec`, comparisons (vector `<` becomes `lessThan`, `select` with a vector condition becomes `mix`, a scalar one becomes `?:`).
- WGSL's abstract integer literals turn into floats where GLSL would refuse an int (`s * 2` with a float `s` becomes `s * 2.0`).
- Float `%` keeps WGSL's truncation (`a - b * trunc(a / b)`); GLSL's `mod` floors.
- `switch` cases get a `break` (WGSL never falls through). `loop` becomes `for (;;)`. Functions get prototypes, because WGSL lets a call come before the definition.
- `uniforms.x`, `fragmentInputs.v`, `fragmentOutputs.color`, `vertexInputs.position` and `vertexOutputs.position` map to GLSL names. A local named like a uniform gets a suffix, because WGSL reaches uniforms through `uniforms.x` and GLSL would shadow them.
- Samplers are dropped, `textureSampleLevel` becomes `textureLod` and `textureDimensions` becomes `textureSize`.
- It refuses what it does not know: structs, arrays, pointers, address spaces, `continuing`, `#include`. The shim then draws a flat proxy with one warning.

Measured on Chromium 158 with SwiftShader:

- All 44 distinct programs from the fixtures translate.
- Each one compiles, and each volume program links with the volume vertex shader (x3d.babylonjs `tests/e2e/webgl2-shaders.spec.ts`).
- Every volume zoo scene draws its render styles on WebGL2.
- The scene specs give the same results on both backends (table below).

## WebGL2 lane against WebGPU lane, all scene specs

Measured on Chromium 158 with SwiftShader and Babylon 9.32.0, `--no-xite` (X_ITE was not reachable here). Each spec ran in its own process, 3 at a time, on this branch rebased onto main at 29f08ff.

| | WebGPU (runner's canvas stub) | WebGL2 (`--webgl2`) |
|---|---|---|
| specs passing (all 204 `*.test.json`, 154 scene specs among them) | 204 / 204 | 204 / 204 |

The first lane run on this branch had four failures. Three shared one cause, which only showed once the WebGL2 lane made the projector visible:

- **Every PixelTexture was upside down.** `body-br.js` uploaded the decoded rows with `invertY` true. X3D lists the bottom row first, and that is already what Babylon's v = 0 reads, so the flip mirrored the picture. Most PixelTexture specs did not see it, because their pictures are symmetric in t or their pixel checks sit on the middle row. GeoElevationGrid (the four corner colours) and TextureProjector / TextureProjectorParallel (the projector reads texels by row) did see it. All 19 PixelTexture specs pass on both backends with the fix.
- **TextureProjector on WebGL2** projected nothing at all, because its material plugin carried WGSL only. It now carries the same lines in GLSL ES 3.0 and gives the same pixels as WebGPU.
- **BallJoint** passed or failed depending on frame pacing (it sampled the swing at one instant). It now records the lowest point reached during the settle. Re-check it against X_ITE, which also swings past that point.

## Found while building the viewer (the bugs are in the hosts or here; the lessons travel)

1. **One bad scene can poison every later one.** A non-finite fit pose was left in a FreeCamera's inertia (`cameraDirection`, `cameraRotation`). From then on each scene's spatial audio threw "non-finite AudioParam". The cause was the ScreenFontStyle text above: with no `size`, its vertices were all NaN. Only a test that opens *all* fixtures in *one* page, one after another, finds this kind of bug. x3d.babylonjs and x3d.threejs both have one now (`tests/e2e/zoo-all.spec.ts`). It fails on page errors, 404s, console errors from the engine and frame errors, per scene. The three.js bridge passes all 247 scenes.
2. **The scene's bounds must ignore the sky.** A host fit that counts Background or infinite-distance meshes frames a 900 m sphere.
3. **Effects must attach once.** An SSAO2 pipeline built with the camera, then attached to it again, logs "reuse a post process" and blanks the canvas.
4. **Headless WebGPU works with the runner's canvas stub**, and only with it: presenting a WebGPU canvas headless crashes the page. x3d.babylonjs now has WebGPU e2e tests that use the same stub.
5. **Ear clipping needs relative tolerances.** Absolute epsilons (1e-10 on cross products) cut 10 um CAD faces wrong. Mapbox earcut on a face scaled to unit size is fast, and it holds at any scale.

6. **A WebGPU start can hang, and a failed one spoils its canvas.** Headless Chrome's SwiftShader adapter request never resolves for a second page in the same browser. In `'auto'` the body now gives `requestAdapter` 10 s and the device 20 s, then falls back to WebGL2. A canvas that has handed out a `'webgpu'` context never gives a `'webgl2'` one, so the fallback draws on a fresh clone of the canvas; hosts must read `body.canvas` after `init()`. x3d.babylonjs tests this with a device that never arrives.
7. **Babylon 9.32's lazy `sphericalPolynomial` getter writes through `this._texture` when its async conversion resolves.** If the texture was disposed in between (an engine switch, a scene closed while its environment was still being filtered), that is an unhandled "Cannot set properties of null (setting '_sphericalPolynomial')". x3d.babylonjs re-defines the getter to hold the InternalTexture it started with (hardening §18). Worth an upstream Babylon issue.

## ComposedShader on WebGL2

X3D shaders are written in GLSL, and Babylon's WebGL2 engine compiles GLSL. So `composed-glsl.js` runs a ComposedShader's ShaderParts unchanged, and feeds the names the X3D binding gives:

- **Attributes.** `x3d_Vertex`, `x3d_Normal`, `x3d_TexCoord0` and `x3d_Color` are extra vertex buffers. A `vec4` attribute fed 3 floats gets w = 1, as OpenGL does it, so authors can declare either size. A missing colour is white.
- **Matrices.** These are set on each mesh as it binds: model-view, projection, model-view-projection, the normal matrix, model, view and camera space.
- **Material and lights.** `x3d_Material` and `x3d_LightSource[]` / `x3d_NumLights` are filled in eye space, using X_ITE's light type numbers. Their struct types and constants are declared for the author when the source uses them without declaring them, as X_ITE does.
- **Fields.** Each field is set by the GLSL type the source declares, not by the X3D type. An `SFInt32` read as `int` would fail if it were set as a float.
- **Errors.** A program that does not compile draws the shape with its Material, and the compiler's first lines go into a note.
- **Not covered yet.** `x3d_TextureMatrix`, `x3d_FogParameters`, `x3d_ClipPlane` and texture coordinates past the first.
- **WebGPU.** WebGPU keeps the ports.

## Still open

- ComposedShader on WebGPU: a GLSL to WGSL path, either Babylon's glslang/TintWASM conversion or a second translator, would let author shaders run there too.
- ScreenFontStyle is still not drawn in screen pixels (gap, as before).
