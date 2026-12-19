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

## WebGL2 lane against WebGPU lane, all 153 scene specs

Measured on Chromium 158 with SwiftShader and Babylon 9.32.0, `--no-xite` (X_ITE was not reachable here). Each spec ran in its own process, 3 at a time. Branch `babylon/webgl2-lane`.

| | WebGPU (runner's canvas stub) | WebGL2 (`--webgl2`) |
|---|---|---|
| scene specs passing | 150 / 153 | 149 / 153 |
| fail on both | GeoElevationGrid, TextureProjector, TextureProjectorParallel | the same three |
| fail on one | none | BallJoint |

What each failure is:

- **GeoElevationGrid** fails steps 32 to 35 on both backends with the same pixels. The four corner colours come out mirrored top to bottom, which looks like a V flip in the texture or the grid's texture coordinates. It is not about the backend.
- **TextureProjector** and **TextureProjectorParallel** fail on both, with different pixels:
  - On WebGPU the projected colours are wrong.
  - On WebGL2 nothing is projected at all. The projector is a Babylon material plugin whose code exists only in WGSL (`isCompatible(lang)` accepts WGSL only). It is the one WGSL-only path that the translator does not cover, because it works on whole modules and the plugin injects fragments.
- **BallJoint** fails on WebGL2 only, and it is the spec, not the backend. Step 9 asks that the pendulum be below y = 4.9 after a 1.5 s settle.
  - At a real frame rate the swing is back near the top at 1.5 s.
  - The WebGPU lane passes only because the stub paces frames at 300 ms, so the last physics update lags the sample.
  - With the same 300 ms pacing, WebGL2 passes too (checked).
  - Sampling at a time when the pendulum is clearly off the top would make the spec independent of the frame rate. That spec change has to be re-checked against X_ITE.

## Found while building the viewer (the bugs are in the hosts or here; the lessons travel)

1. **One bad scene can poison every later one.** A non-finite fit pose was left in a FreeCamera's inertia (`cameraDirection`, `cameraRotation`). From then on each scene's spatial audio threw "non-finite AudioParam". The cause was the ScreenFontStyle text above: with no `size`, its vertices were all NaN. Only a test that opens *all* fixtures in *one* page, one after another, finds this kind of bug. x3d.babylonjs and x3d.threejs both have one now (`tests/e2e/zoo-all.spec.ts`). It fails on page errors, 404s, console errors from the engine and frame errors, per scene. The three.js bridge passes all 247 scenes.
2. **The scene's bounds must ignore the sky.** A host fit that counts Background or infinite-distance meshes frames a 900 m sphere.
3. **Effects must attach once.** An SSAO2 pipeline built with the camera, then attached to it again, logs "reuse a post process" and blanks the canvas.
4. **Headless WebGPU works with the runner's canvas stub**, and only with it: presenting a WebGPU canvas headless crashes the page. x3d.babylonjs now has WebGPU e2e tests that use the same stub.
5. **Ear clipping needs relative tolerances.** Absolute epsilons (1e-10 on cross products) cut 10 um CAD faces wrong. Mapbox earcut on a face scaled to unit size is fast, and it holds at any scale.

6. **A WebGPU start can hang, and a failed one spoils its canvas.** Headless Chrome's SwiftShader adapter request never resolves for a second page in the same browser. In `'auto'` the body now gives `requestAdapter` 10 s and the device 20 s, then falls back to WebGL2. A canvas that has handed out a `'webgpu'` context never gives a `'webgl2'` one, so the fallback draws on a fresh clone of the canvas; hosts must read `body.canvas` after `init()`. x3d.babylonjs tests this with a device that never arrives.
7. **Babylon 9.32's lazy `sphericalPolynomial` getter writes through `this._texture` when its async conversion resolves.** If the texture was disposed in between (an engine switch, a scene closed while its environment was still being filtered), that is an unhandled "Cannot set properties of null (setting '_sphericalPolynomial')". x3d.babylonjs re-defines the getter to hold the InternalTexture it started with (hardening §18). Worth an upstream Babylon issue.

## Still open

- The body could drop the WGSL-only path for ComposedShader on WebGL2 and run the file's own GLSL `ShaderPart`.
- `vol<N>` keys pile up in Babylon's WGSL store (never removed).
- ScreenFontStyle is still not drawn in screen pixels (gap, as before).
