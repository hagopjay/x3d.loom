# Learnings: the behaviour bridge, X3D ROUTEs ⇄ glTF KHR_interactivity (29 Nov 2026)

**Sources:** `x3d.export/BEHAVIOUR.md`, `x3d.export/receipts/behaviour/`, KHR_interactivity as ratified 28 Aug 2026 (KhronosGroup/glTF main da88a3b), x3d-blender-io 2.9.1 behaviour board.

**Grades:** **C** = measured with the named tool, **L** = read or reasoned, **S** = suspected. Failure modes 615 to 623 are in `LOOM-v1.md`.

**Rig:** Chrome 153.0.8010.12 headless on SwiftShader / llvmpipe (no GPU), 2 CPUs. X_ITE 16.6.0 plays the X3D; Babylon 9.32.0 (WebGL2) with babylonjs-loaders 9.32.0 plays the glTF. The three r187 bridge and three's GLTFExporter write the geometry.

## What was found
| Claim | Grade | Evidence |
|---|---|---|
| 4 of the 57 X3D 4.0 event nodes map one-to-one onto KHR_interactivity; 37 map with stated losses, 16 have no construct | L (spec read) | `cases/khr-interactivity-map.json` |
| On a 101-scene, 886-ROUTE corpus, the exact tier carries 145 ROUTEs (16.4 %; kit v2 said 157, see FM 627) and the pointer tier 13 more; every other ROUTE gets a ledger line saying why | C | `receipts/behaviour/behaviour.json` |
| Reading back the written glTF gives the mapped behaviour on 101 of 101 scenes | C | same, `convergence` |
| Babylon playing the glTF moves the targets as X_ITE moves them playing the X3D: 61 AGREE, 5 NEAR, 0 FAR over 66 channels in 27 scenes; noise floor 66/66 AGREE | C | `receipts/behaviour/behaviour-judge.txt` |
| Four planted faults are caught on every channel they can change: retarget 20/20, reverse 15/15, speed×2 20/20, never-start 20/20 | C | same |
| Routing the behaviour through Blender's x3d-blender-io behaviour board and back gives the same glTF behaviour on 15 of 15 scenes | C | `receipts/behaviour/blender-compare.json` |
| Babylon 9.32.0 jumps back to the first value at the end of a clip whose first key time is above 0; the glTF spec says hold the last value | C (one scene, before/after) | `receipts/behaviour/babylon-end-of-clip-snap-evidence.json` |

## Lessons
1. **Judge motion, not files.** Convergence (the written graph reads back as the mapped one) is 101 of 101. It says nothing about whether anything moves the same way. Only playing both files in two engines found the end-of-clip snap and the startup transient.
2. **Plant faults, and count only channels the fault can change.** Reversing a palindromic key set changes nothing. Retargeting needs a second target that moves differently. A "caught 21 of 21" that counts those channels is inflated.
3. **A noise floor shares the reference's blind spots.** Two X_ITE pages run on the same epoch, so the floor could not show that loop clocks were compared in linear time. The bug showed up only as instability across runs: the same files graded 41 AGREE, then 29.
4. **Instability across runs is a finding, not noise.** When a re-run changes grades with the files unchanged, find the random input first. Here it was the X3D epoch phase, which decides where a loop's wrap falls in the recording window. Don't blame CPU contention until that has been ruled out. (I blamed contention first, and was wrong.)
5. **Correct a pre-registered judge in the open.** The fix (compare loops on phase, record at least one period) went into the judge header as a dated correction. Thresholds and statistic are unchanged, and the controls were re-graded.
6. **Timestamp events where they happen.** A click time taken after Playwright's `mouse.click` returned made motion appear to start before the click. Only a `pointerdown` listener in the page gives the engine's own time.
7. **Report the denominator, and audit it.** The first figure, 18 %, was itself inflated: ROUTEs of clocks dropped later were still counted (FM 627); 16.4 % was the honest number. The ledger shows where the rest is: 317 ROUTEs involve other sensors or media, 155 a Script, 120 the pointer tier, 22 Geo nodes.

## Night session: pointer tier, reverse direction, compile tier
| Claim | Grade | Evidence |
|---|---|---|
| Colour, emissive and opacity channels carried through KHR_animation_pointer AGREE or are NEAR in Babylon (worst 0.022 colour units) | C | `receipts/behaviour/behaviour-judge.txt` |
| Babylon 9.32 animates KHR_node_visibility only on a node's own mesh primitives. The 8 FAR visibility channels become 11/11 AGREE when the pointer is pushed down to the mesh nodes | C | same, compat run (FM 626) |
| X3D interpolates colour in HSV, glTF in RGB. Resampling to 0.002 chords carries it, and the judge confirms it | C | FM 628 |
| Public KHR_interactivity samples are programs: 23 of 20,531 graph nodes are animation/start, and the exact reverse tier maps none of them | C | `receipts/interactivity/sample-assets-op-census.json`, `reverse-exact-tier-on-samples.json` |
| A spec-written KHR_interactivity runtime passes 472 of 492 self-checking subtests, identically in Node and inside an X3D Script in X_ITE. The other 20 are asset problems (6 unreachable, 12 contradicting the ratified text) or statistical (2) | C | `receipts/interactivity/node.json`, `xite.json`, `cases/interactivity-asset-notes.json` |

8. **When a test suite and the spec disagree, cite the line and follow the spec.** The sample assets predate ratification on matrix order and easing. Bending the runtime to the assets would have scored higher and been wrong.
9. **Two hosts are a check on the scorer too.** X_ITE rejected an invalid graph whole, while the Node scorer had credited 4 subtests that ran before the error. The spec says reject; the scorer now does.
10. **An exact tier built from your own side measures overlap, not the other format.** Measure the reverse direction on third-party files before claiming coverage.

## Open
- The pointer tier (KHR_animation_pointer, KHR_node_visibility).
- glTF → X3D.
- An upstream Babylon issue for the end-of-clip snap.
- A real-world corpus, to measure the share of worlds that is carried exactly.
- A CI job: the judge takes about 10 minutes on SwiftShader, so nightly at most.
- A behaviour row in the Bridge Atlas for x3d.wgpu once it has a ROUTE runtime.
