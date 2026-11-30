# Learnings: engine → X3D for the three.js and Babylon bridges (29 Nov 2026)

Source: `x3d.export/` (this change), the Bridge Atlas 260 (sections 1 and 6), x3d-blender-io `docs/IO_SYNC.md`, `LEARNINGS-bridge-audit-260.md`. Grades: **C** = measured with the named tool, **L** = read or reasoned, **S** = suspected. Failure modes 606 to 614 in `LOOM-v1.md`.

Rig for every number: Chrome 153.0.8010.12 headless on SwiftShader / llvmpipe (no GPU); three r187 bridge; Babylon 9.32.0 bridge on WebGPU SwiftShader with the render oracle's offscreen stub; X_ITE 16.6.0 as reference; 128×128; judge `x3d.render-oracle/tools/oracle.py` (object-pixel MAE, AGREE ≤ 2, NEAR ≤ 8, FAR > 8); lxml over x3d_mcp's x3d-4.0.xsd.

## What was found
| Claim | Grade | Evidence |
|---|---|---|
| The atlas's "0 of 260" was right for engine state, but both bridges could echo their input on any day: every engine object holds its reader node (`userData.node`, `mesh.metadata.shape`, `light.node`). Echo writes 237 nodes on three.js and proves nothing about the engine | C | grep of both bridges; `receipts/three-score.json` echo column |
| With the tags stripped while the walk runs, three.js engine state brings back 95 of the 122 visible nodes, drawn by X_ITE like the source (29 as the same node type, 66 as an equivalent one), +3 where the file reproduces the engine and the engine already differed from X_ITE; Babylon 81 (+13); through Blender and x3d-blender-io 80, plus 17 carried as authored XML | C | `receipts/three-score.json`, `receipts/babylon-score.json` |
| All 12 lighting controls (direct, specular, emissive and ambient, linear fog, coloured headlight, smooth IFS, physical direct, point attenuation, spot cone, pixel texture, nested transforms, transparency) come back AGREE on three.js, MAE ≤ 0.113 | C | same, `lit` block |
| 256 of 256 files written from three.js engine state validate against x3d-4.0.xsd | C | `receipts/three-validate.json` |
| Decoding the three.js scene with the wrong convention fails convergence on 16 of 16 scenes; the pixel judge flags 3 of 16 | C | `receipts/three-control-wrong-convention.json` |
| Primitives survive three.js as primitives: `BoxGeometry.parameters` and friends are engine state, not tags. Babylon's MeshBuilder keeps no parameters, so a Babylon Box comes back as an IndexedTriangleSet (the atlas predicted it) | C | walked files |
| Twelve three.js nodes lose their effect with no loss line: their state lives in render closures (LocalFog's per-mesh `onBeforeRender`), renderer passes (Layer, LayerSet, Layout, LayoutLayer, Viewport), a shader patch (GeneratedCubeMapTexture) or a glyph atlas (Text, FontStyle) | C for the list, cause L | `receipts/three-score.json`, losses empty |

## Lessons
1. **A tag is a carry, not a capability.** Grade the walk with the tags stripped; report the echo as a ceiling beside it, never as the number.
2. **Two pixel judges, two questions.** X_ITE(source) against X_ITE(file) asks how much X3D survives the engine. Engine(source) against engine(file) asks whether the exporter wrote what the engine held. Without the second, a bridge bug (ColorRGBA, MultiTexture, ViewpointGroup on three.js) reads as an exporter bug.
3. **The fixed point is the sensitive instrument.** A wrong decoding that moves a highlight a little or an ambient term slightly passes the pixel judge and fails convergence every time.
4. **Every engine encoding needs its inverse beside it.** The bridges pack X3D numbers into engine fields (attenuation into `decay` or `range`, the cone into `angle` and `penumbra`, ambient into one light, fog range into a density). Each walker names the body function it inverts; a change to one side must name the other (x3d-blender-io IO_SYNC rule 3).
5. **What a renderer does outside the scene graph cannot be exported from it.** Closures, passes and shader patches are invisible to any walker. Either move that state into data the engine holds, or record it in the provenance record when it is built.
6. **Make every harness step time out and write as it goes.** One Babylon screenshot hung for minutes and took the unsaved results of 128 scenes with it.

## Open
L0 (each engine's glTF exporter as a control); L2 animation; the behaviour exporter (ROUTE table, FlowGraph, KHR_interactivity); loss lines for the 12 silent three.js nodes; TextureBackground faces; the echo writer's XSD child order; a Blender column through x3d-blender-io on the same corpus.
