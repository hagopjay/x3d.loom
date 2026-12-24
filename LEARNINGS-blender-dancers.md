# What 216 dancers taught the Blender exporter (24 Dec 2026)

Source: x3d-blender-io branches `feat/export-renderable-only`, `feat/export-bake`, `feat/hanim-dancers`; record and
check in `runs/blender-dancers-20261224/`. Grades: **C** = measured with the named tool, **L** = read or reasoned.

A film scene of fourteen planets was exported to X3D twice: version 1 with a separate script beside the exporter, version
2 by the exporter alone. What the exporter could not do in version 1 became its three new parts.

| # | Finding | Grade | Evidence | Rule it suggests |
|---|---|---|---|---|
| 1 | **A valid file can stand still.** HAnimMotion rotations were written in radians. The schema, x3d.py and the round trip all passed, because the importer made the same mistake. X_ITE counts in degrees, so there a swing of 30 degrees shrinks to half a degree. | C | the add-on's reader and writer; X_ITE 16.9.3's source and playback | A round trip proves two programs agree, not that either is right. Motion needs a player that is not yours as witness. |
| 2 | **The standard names no unit there.** ISO 19774-2's text, x3d-4.0.xsd and X3DUOM are silent; the question was raised on the x3d-public list in October 2023. BVH, X_ITE and x3d.dance use degrees. | L | pipermail 2023-October/019834 | Where the text is silent, write what the players read, and say so in the file's report. |
| 3 | **A shared motion is worn by one.** With HAnimMotion shared by USE, 68 of 216 people moved; with a copy each, 216 of 216. Skins (skinCoord, faces) share without harm. | C | X_ITE 16.9.3 | Share what is looked at, copy what is played. |
| 4 | **The report saw it first.** A helper returned empty meshes and every planet vanished. The export said "has no exportable faces" for each one, above the picture that showed it. | C | version 2, first run | Read the export's own report before the screenshot, and count objects without faces in the gate. |
| 5 | **Two wrongs drew right.** Version 1's script wrote PhysicalMaterial colours as screen values and its page read them as screen values. The exporter writes them as light, as X_ITE and glTF read them, and the same page drew every shirt almost black. | C | page of version 2 before and after | A writer and a reader by one author share their errors; test each against a third. |
| 6 | **Weights are written per person.** 216 people repeat their body's skin weights: 6.1 MB at six decimals, 2.8 MB at four without trailing zeros. | C | byte count per attribute | Count bytes per attribute before optimising; the largest is seldom the one you expect. |
| 7 | **An arc cosine invents motion.** Key thinning kept 22 keys of a steady turn instead of 5: `acos` of a float32 dot product is off by 0.05 degrees for two equal turns. The distance between the quaternions has no such floor. | C | `test_a_cyclic_object_loops_on_its_own_clock_with_few_keys` | Measure small angles with a chord, never with an arc cosine. |
| 8 | **The old arcade scene is in radians.** x3d.demo's `xgpu-arcade/v2/x3d/scenes/31_hanim.x3d` has no rotation value above 0.60, so X_ITE turns its joints by half a degree at most. The demo's own compiled player walks on these numbers, so file and player have to change together; neither is changed yet. | C, L | `dance_check.py` | Run the check on every file with an HAnimMotion. |

Rule for the Loom (L): a player that somebody else wrote is the cheapest witness there is. Four of these eight were
invisible to every tool of our own.
