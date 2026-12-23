# What the HAnim dancers (x3d.dance) teach (28 Nov 2026)

Source: hagopjay/x3d.dance on `dc8b9ba` (built by hagsMac), integrated in x3d.dance pull request 1 and x3d.docs `docs/dance.md`. Grades: **C** = a named tool ran in this work, **L** = read or reasoned, **S** = suspected. Environment of every **C**: Linux x86_64, Python 3.13.18, Node 22.23.5, x3d_mcp `ca0e75c`, x3d.py 4.0.65.8, X_ITE 16.8.1 in headless Chromium with SwiftShader, no GPU.

## Findings

| # | Finding | Grade | Evidence | Rule it suggests |
|---|---|---|---|---|
| 1 | **Two judges, two layers.** The repo's `hanim.lint` passes both stages; x3d_mcp `validate_semantic` fails both on `profile-component` and adds 13 `hanim-skin-weight-zero` warnings. | C | stage-4.1 sha256 82d8c382de5c, stage-4.0 6d45089e4fe0; failure modes 516 to 518 | Run every judge; say which layer each covers. |
| 2 | **A validator's claim about a browser must be measured.** X_ITE 16.8.1 draws PhysicalMaterial under Immersive without the component statement. | C | 900x700 screenshots of stage-4.1 and the `export_perf.mjs house 6 12` performance (180 frames, 48 joints, 4,383,895 bytes, XSD valid) | Word the rule per node and per browser. |
| 3 | **The XSD passes everything here.** All four files validate with 0 errors. The only error came from the semantic layer. | C | x3d_mcp `validate_xml`, 2.1 s on 3.9 MB | A schema pass is the floor, never the receipt. |
| 4 | **The dancers' own Loom method held up.** Their FINDINGS record 74 of 80 witness checks before and 80 of 80 after the motion fixes, a failed run 1 kept, and held-out results of one win and one loss (Rex 13.55 vs 13.06, Ada 12.96 vs 13.22). Not re-run here. | L | x3d.dance `docs/FINDINGS.md`, `runs/` | Keep failed runs and report the loss beside the win. |

## Proposed additions (not applied here; each needs a run first)

* A pruning step in `hanim/mh.py` for weight-0 bindings, with the semantic check as its control.
* ~~A capture-point balance witness (their open W6) for spins and glides.~~ Built and run on 23 December, below.
* A bridge from the dancers' beat tracker to x3d.music scores; nothing connects them yet.

---

# Second visit: moves that move like people (23 Dec 2026)

Source: x3d.dance branch `motion/evolve`, on base `0937b78`. The owner found the dancing in the Blender reels stiff. The work took 20 looping dances from the CMU motion capture database, rebuilt the 26 hand-written moves with hips and spine borrowed from them, and bred new ones. Environment of every **C** here: Linux x86_64, 4 cores, no GPU, Node 22, bpy 5.3.1. The receipt is x3d.dance `runs/motion-evolve-20261223/report.json`, seed 7; two runs gave the same file, sha256 `a50db83729cf…`.

The instrument in most rows is "distance from real dancers": 15 measurements of a loop, each compared with the median and spread of captured dancers, averaged. 0 is the middle of the dancers. The captures were split in two halves; the search saw one, the numbers come from the other.

## Findings

| # | Finding | Grade | Evidence | Rule it suggests |
|---|---|---|---|---|
| 5 | **Beating the reference population is a warning.** Real dancers score about 1 against each other, because each is a little unlike the rest. The first search scored 0.58 and looked like a triumph. It had given 16 of the 26 moves the same borrowed hips. | C | rejected run kept as `rejected-too-average.json`: real 0.898, "improved" 0.578, donor `charleston_kick` 16 of 26 | Score the real thing with the same instrument first. Pay nothing for going past it. |
| 6 | **The fix is a floor, a price on repeats and a check of the peaks.** Nothing below 0.8 is rewarded, each reuse of a donor costs, and each hand and foot is compared where the original reached furthest. The largest share for one donor fell from 16 to 6 of 26, and the moves still went from 1.67 to 0.63. | C | `report.json`; tests "scoring well did not make every move the same move" and "a kick is still a kick" | Give a similarity score a diversity witness beside it. |
| 7 | **Real data can be wrong in a way the learned score cannot see.** Two captured Cossack dances never have the body over the feet. Foot slide and the human score both passed them. The capture-point witness failed them. | C for the reading (caught in 0.38 and 0.00 of frames); S for the cause, a seat the capture left out | x3d.dance `web/src/motion/balance.js`; held in `tools/motion/captures.json` | Put captured data through the physics witnesses too. "It is real" is not a pass. |
| 8 | **Support is a matter of height, not of speed.** Defining a planted foot as a slow one called pivoting dancers unsupported. | C | control: the same dances leaned 34 degrees fall under 0.2 of frames caught; upright they stay above 0.95 | Before gating, plant the case the definition would get wrong. |
| 9 | **The witnesses judged one thing and the audience saw another.** The body layers of `style.js` pass 80 of 80 checks in the simulator. The reels baked raw poses and skipped every one of them. | C for the bake's code path; the 80 of 80 is L (row 4) | reel source `moves.mjs`: `sample`, clamp, arm reach, plant | Run the witness on the artefact that ships. |
| 10 | **A seam check on the parts does not cover the whole.** Every capture looped cleanly. An 8-beat donor inside a 4-beat move still jumped by 8.7 cm in one pose more than it moved anywhere else, and a time warp skipped 9 source frames between two close footfalls. Contact sheets showed neither. | C | after the fix the worst is 3.0 cm; test "every clip closes its loop" | Test continuity on the composed output, across the wrap. |
| 11 | **A sampled picture can report a loss that did not happen.** A contact sheet with 3 poses a beat showed a kick as gone. Measured, the foot reached 0.58 m against 0.52 m before. | C | peak foot height over all poses | When a sheet surprises you, measure the peak before changing code. |
| 12 | **A licence has layers.** AIST++ publishes its annotations as CC BY 4.0. The AIST Dance Database beneath them asks for a licence for commercial use and does not allow redistribution. CMU's terms allow both uses. | L, read on the terms pages, not legal advice | not used, and the download deleted; CMU acknowledgement in x3d.dance `NOTICE` | Read the terms of the source under the data set, not only the data set's. |

## What it does not show

* The distance is a home-made yardstick on 17 solo clips. No panel of people has rated the moves.
* The spin barely improved (1.64 to 1.48). The library has no clean spin to borrow from.
* The witness counts feet only. It reads six-step footwork, with hands on the floor, as unsupported.

---

# Third visit: soft tissue (23 Dec 2026)

Source: x3d.dance branch `soft-tissue/v2`, on base `5124271`; its receipt is `docs/SOFT-TISSUE.md`. The spring solver from x3d.fem01 went onto Ada and Rex. The first version passed its tests, and the owner wrote back "i hardly see any jiggle". Environment of every **C** here: Linux x86_64, 4 cores, no GPU, Python 3, Node 22, bpy 5.3, X_ITE 16.8.1 in headless Chromium with SwiftShader.

## Findings

| # | Finding | Grade | Evidence | Rule it suggests |
|---|---|---|---|---|
| 13 | **The springs moved and the picture did not.** Every test read the spring: its limit, its loop, its bits. None read the skin at the place people look. On the crop top the painted soft area was centred 3 cm above the fullest point, where the mask was 0.36, and 0 on the underside. | C for the mask; about 18 mm of travel at that point | after centring on the shape: 75 mm in the same dance; x3d.dance `tests/test_soft.py` "the round of the bust is what moves" | Put one test where the viewer looks, in the unit the viewer sees. |
| 14 | **A soft area belongs to the shape, not to the patch it was painted on.** Computed from position alone, the same dome fits cloth and the skin under it, so neither pokes through the other. | C | two outfits, one function (`_bust`) | Derive a mask from the geometry when garments share a body. |
| 15 | **Skin that hangs on several joints needs a slide on each.** The chest shares its weight among three spine joints. A jiggle bone on one of them could move only that joint's share. | C | a bone per joint; Blender body unchanged to 0.0001 mm at zero slide | Sum the weight available before choosing where to attach. |
| 16 | **More travel in a narrow area makes a point.** The first repair reached 94 mm and pinched. A wide dome, flat on top, with less travel looked right. | C for the numbers; S for the look, judged by eye | limit 55 to 46 mm, second mass 22 to 14 mm | Change the shape of the falloff before the size of the motion. |
| 17 | **Two languages can agree to the last bit, but not through their maths libraries.** Python's and Node's own `exp` disagreed on 1,947 of 20,000 inputs and `cos` on 650. With exp, sin, cos and atan2 built from + - * / and sqrt in a fixed order, 236 of 236 loops and 40 of 40 random settings match. | C | `node web/jiggle/test.mjs` | For a bit-exact twin, own every function that IEEE 754 does not fix. |
| 18 | **HAnimDisplacer carries soft tissue as it stands.** One displacer per region, mass and axis on the anchor joint, with the weight in metres, equals a jiggle bone. X_ITE sums them on the GPU. It adds 86 KB to a 4.1 MB stage and 24 numbers a frame. | C | within 0.6 mm of the bones at 50 mm slides; both stages pass `hanim.lint` | Look for the standard node before writing a PROTO or a shader. |
| 19 | **X_ITE leaves normals alone under a displacer.** The skin moves and its shading does not follow. | L, read in its vertex shader | `Skin2.glsl` in the 16.8.1 build | Expect less visible motion than a renderer that recomputes normals. |

## What it does not show

* The feel was tuned by eye. Nothing was fitted to measurements of people, and no panel has rated it.
* Speed was never measured on a real graphics card.
* An exported performance holds joints only, so it plays without the soft tissue.
