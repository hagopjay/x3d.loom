# Learnings: the Cesium bridge v1 (x3d.cesium, 2 January 2027)

From Jacobb's Cesium and OpenUSD handoff (R&D report, three archives, a Unity script) plus the build of `x3d.cesium/`.
Rig: 4 CPU cores, no GPU, Chromium 159 headless on SwiftShader, CesiumJS 1.148.1, 3DTilesRendererJS 0.5.5, three r187, Blender 5.3.1.
Grades: **C** run here, **L** published or read, **S** suspected. Local IDs `CB-n`.

| ID | Lesson | Evidence | Grade |
|---|---|---|---|
| CB-1 | **A blank metadata column breaks the whole table.** glTF has no buffer view of length 0; the validator calls it an error and CesiumJS drops every column, not just that one. Leave the column out of schema and table. | `ifc_features_glb` on Confluence: 1 validator error before, 0 after; test fails on the old code | C |
| CB-2 | **The witness found a bug in the importer it was using as the truth.** x3d-blender-io read a default ElevationGrid with its faces down. Blender shows both sides, so nobody saw it; a ray that respects culling did. X3D: "the Y-component of the normal is positive". | 20 of 20 sky pixels hit the ground; fixed in x3d-blender-io with a test that fails on the old code | C |
| CB-3 | **Two of the witness's first three failures were the witness.** The canvas was 300 x 150 because a style sheet was missing, and mirrored parts were culled twice. Assert the canvas size; do winding in local space, where a mirrored copy needs no flip. | 309 of 310 wrong, then 0 | C |
| CB-4 | **Two correct tessellations disagree at the outline.** A 24-sided and a 32-sided cylinder differ by about 1 % of the radius. Ask only where the reference is sure by that margin, and not where two surfaces share a plane. This rule was added after seeing one such miss in 251; every miss removed by it was looked at first. | cathedral stage, 11 m radius, 13 m away | C |
| CB-5 | **Coarse levels need another question.** "Is it the same part?" is unfair at 16 px of allowed error. "Does the part you name come within 16 px of this pixel?" is fair, and still catches moved names. | 219 of 219 clean; planted swap caught | C |
| CB-6 | **A sample of pixels cannot promise that nothing is missing.** The planted missing copy passed both viewers and failed the gate. Count everything in the gate; use viewers for place and identity. | fault matrix, `drop-instance` | C |
| CB-7 | **Instance before you compress.** The cathedral's leaves are 1.77 MB for 1.25 million drawn triangles, against 18.4 MB in the handoff's baked spike. | build receipts | C (ours), L (spike) |
| CB-8 | **Measure simplification in both directions.** From coarse to fine alone, a part that vanished scores a perfect 0. | `test_deviation_sees_a_part_that_went_missing` | C |
| CB-9 | **Nothing may disappear at a coarse level, or its name goes too.** A part smaller than the error becomes a box that keeps its row. | gate: same names at every level | C |
| CB-10 | **A height without a datum is a 33 m question.** PROJ without the geoid grid returns the height unchanged and says nothing. Refuse instead. GEOID18 plus the frame step gives -33.20 m at the Drillfield; geotiling's -32.6 m is 0.6 m off. | NGS: BLA1 within 3 cm, two marks within 2 mm | C |
| CB-11 | **A highlight belongs to a name, not to a tile.** Written through CesiumJS's custom style functions, it is applied to tiles that load later too. | test drives one scene through two levels | C |
| CB-12 | **CesiumJS draws nothing at all when even the tileset's own error is below the limit.** An absurdly high `maximumScreenSpaceError` is not a way to see the root tile. | 0 tiles at 4,000 px | C |

## Left out of v1, on purpose

- **The handoff's USD tools for x3d_mcp.** Its patch no longer applies, and x3d_mcp's main already has `x3d_to_usd`, `usd_to_x3d`, `usd_round_trip` and `simready_check`.
- **The handoff's second loom converter (`x3dcore.py`).** It works, but it would be a third X3D to USD converter. Its one fix we lacked is in: `formats/usd/x3dusd.py` kept translation and rotation and lost scale.
- **Anything geo-bim v1 to v4, cesium-twin, geotiling or `tools/tiles3d` already does.**
