# Drillfield Tower: an IFC model that changes over time, with a ledger that is checked both ways

No public IFC model of a building comes with its design and construction history, so this one is made.
**Drillfield Tower** is a hypothetical 14-storey multi-family residential block (32 × 20 m, about 48 m tall)
placed on the Virginia Tech Drillfield, where x3d.demo's geo-bim pipeline already has ground, imagery and a
datum. It is not a real project and **not for construction**.

![r00, r01 and r06 from the south-east, drawn by x3d.wgpu](results/r00-r01-r06.png)

| file | does |
|---|---|
| `synth_tower.py OUT` | turns a design state into a complete IFC4 file per revision, plus `ledger.json` and `site.json` |
| `ifc_rev_diff.py diff A B` | what changed between two IFC files, by GlobalId, reading only the files |
| `ifc_rev_diff.py check DIR` | every revision in `ledger.json` against its files: hashes, chain, and changes both ways |
| `test_revisions.py [OUT]` | two builds, validation, the clean check, then 8 planted faults that must fail |
| `render_revisions.py` | IFC → X3D (`../ifc-loop/ifc2x3d.py`) → `x3d-view render`, and `x3d-view aov` for the last |

## The revisions (`revisions/`)

| rev | date | stage | change orders | products | changes the files show |
|---|---|---|---|---|---|
| r00 | 2027-01-15 | Schematic design | first issue, 10 storeys | 527 | |
| r01 | 2027-03-01 | Design development | ASI-003 four more storeys; ASI-004 core 0.5 m wider each side; ASI-005 south windows W-A → W-C; ASI-006 south balconies from L02 | 787 | added 260, moved 139, reshaped 145, retyped 80, property 36 |
| r02 | 2027-05-10 | Structural RFI | RFI-012 columns on line C, L00 to L02, 600 → 750 mm; RFI-014 core walls 2 h → 3 h | 787 | moved 9, reshaped 9, property 56 |
| r03 | 2027-06-20 | Value engineering | VE-02 east and west facades brick → fibre cement | 787 | material 28, property 28 |
| r04 | 2027-09-01 | Construction progress | PR-0901 structure L00 to L05 installed, L06 to L07 under construction (`DT_Status`) | 787 | property 160 |
| r05 | 2027-11-15 | As-built survey | SV-011 slab L03 18 mm low; SV-012 column L01/C2-B 12 mm east; PR-1115 progress | 787 | moved 2, property 120 |
| r06 | 2028-01-10 | Change order | CO-021 units 1201 and 1202 merge; the party wall goes | 785 | removed 2, reshaped 1, property 1 |

Products are IfcSlab, IfcColumn, IfcWall (core, facade, party), IfcWindow with three IfcWindowTypes, and
IfcSpace for units, with materials, common property sets, `DT_Unit`, `DT_Status` and `DT_Appearance`. Every
body is an IfcExtrudedAreaSolid of a rectangle, so `ifc2x3d.py` draws each one as a native X3D Extrusion
and keeps its numbers. The site carries an IfcMapConversion to EPSG:32617 (UTM 17N) and RefLatitude and
RefLongitude (37.22895, -80.42290, 625 m orthometric, as in geo-bim v3).

**Identity.** Every GlobalId is uuid5 of a stable key (`column/L03/C2-B`), so an element keeps its GlobalId
in every revision in which it exists: all 527 of r00's products are still in r06 with the same GlobalId (the
merged unit and its party wall are on L12, which r00 does not have). That is what lets an issue, a schedule task or a sensor stay attached across revisions, and
what the convergence witness in 4b needs.

## Checked (`results/revisions-test.json`, ifcopenshell 0.9.0.post1, 37 s)

- Two builds are byte-identical (7 files).
- `ifcopenshell.validate` with EXPRESS rules: 0 statements on every revision.
- The ledger and the files agree on all 1,076 element changes, both ways.
- Eight planted faults, each caught with its code:

| plant | code |
|---|---|
| a column silently widened 600 → 650 mm in r03 | `UNLOGGED_CHANGE` |
| a slab silently moved 2 mm in r04 | `UNLOGGED_CHANGE` |
| a core wall's FireRating silently changed in r03 | `UNLOGGED_CHANGE` |
| the ledger claims a window moved in r03 | `PHANTOM_CHANGE` |
| the survey delta logged 5 mm wrong in r05 | `DELTA_MISMATCH` |
| a window's GlobalId regenerated in r06, with the add and the remove both logged | `IDENTITY_CHURN` |
| r02 edited after the ledger was written | `LEDGER_HASH` (and `LEDGER_CHAIN` on r03) |
| r04's prev link broken | `LEDGER_CHAIN` |

## Limits

- The ledger is derived from the same design state as the files. It is a claim about what the builder
  meant, and `ifc_rev_diff.py` is what checks it. The diff tool has been run on these files only.
- No openings are cut. Windows stand 20 mm proud of both wall faces instead, so every window overlaps its
  facade wall by design: a clash set should leave window against its host wall out.
- The facade hangs 0.4 m outboard of the grid, clear of the columns, and the slab runs out under it. Windows
  sit two per structural bay at the quarter points, so none meets a column, a party wall or a slab. Apart from
  windows in their walls, r00 to r04 have no overlapping solids. r05 and r06 have 24, all from the survey: the
  slab at L03 18 mm low into the walls and columns under it, and column L01/C2-B 12 mm east.
  (An earlier draft centred windows on the grid lines and put the facade through the columns; ifcclash on the
  globe found it.)
- No IfcTask, IfcOwnerHistory or IFC4.3 entities. Progress is a property set, not a 4D schedule.
- Deviations are rigid offsets. Nothing is skewed or deformed.

## Convergence witness (`converge.py`, `results/convergence.json`)

Several clients edit one IFC model through an authority server, the shape of x3d.demo's Confluence studio.
The server holds Drillfield Tower r05 in IfcOpenShell. It commits one edit per revision and broadcasts each
commit. Clients apply commits through the studio's own frame-order contract: `vendor/sync_contract.js`, copied
from x3d.demo `docs/demos/confluence-ifc/v1/app/` at 4447795, mirrored in Python, and cross-checked against
the JS by node on every recorded event.

- **Clients:** two architects, one structural engineer and one contractor, editing at once. Half their edits
  go to a small contested set of elements, so concurrent writes really collide.
- **Edits:**
  - A move is a delta. Deltas commute, so a stale move is rebased.
  - A property set and a material change are compare-and-set. A stale one is rejected with `CONFLICT`, and
    the client re-reads and tries again.
- **Authority table:** it says which discipline owns which field of which element family. For example,
  structural owns column, slab and core placement and `Pset_*Common`, and only the contractor writes
  `DT_Status`. Anything else is rejected with `AUTHORITY_DENIED`.
- **Network:** delays of 2 to 80 ms, reordering, 5 % duplicates and 3 % drops. A client that sees a gap asks
  for a snapshot.
- **Receipts:** every commit has one with `prev`, the author, the operation and the state hash, chained by
  sha256.

| 60 trials, 40 edits each, ifcopenshell 0.9.0.post1, 139 s with the variant | |
|---|---|
| trials whose four replicas, server state and re-read IFC are all equal | **60 / 60** |
| commits; moves rebased; stale sets rejected; edits denied by authority | 1,687; 488; 54; 50 |
| messages dropped; duplicated; duplicates the contract ignored | 342; 594; 359 |
| contract decisions, Python mirror against sync_contract.js | 7,989, 0 disagree |

Each trial checks the replicas against the IFC the server writes and reads back, not only against one another.
It also replays the commit log from r05 and checks every receipt's state hash, the chain, the compare-and-set
expectations and the authority of every commit.

| planted fault | must raise | caught in |
|---|---|---|
| a client applies commits as they arrive, ignoring the contract | `DIVERGED` | 10 / 10 trials |
| a client applies duplicate deliveries | `DIVERGED` | 3 / 10 |
| the server commits stale sets without the conflict check | `LOST_UPDATE` | 6 / 10 |
| the server skips the authority table | `AUTHORITY_BREACH` | 4 / 10 |
| the server changes a material in memory but not in the IFC | `IFC_DIVERGED` | 10 / 10 |
| a receipt edited after commit | `CHAIN_BROKEN` | 1 / 1 |
| the mirror decides a duplicate as apply | `CONTRACT_MISMATCH` | 1 / 1 |

A plant that is caught in fewer than all trials depends on the trial actually doing the fault. For example,
a trial whose stale writes never touch the same field loses no update.

**Found: the contract has no reorder buffer.** It accepts only the next revision, so a commit that arrives
early is an error, not something to hold. Under this network that cost 777 full snapshot resyncs for 1,687
commits (6,748 deliveries to four clients). The state stays correct, but each resync ships the whole model
(787 elements here).

**Measured fix: a client-side reorder buffer.** This variant changes nothing in the contract itself. A client
that gets a commit early holds it, up to 8 commits, and applies it when its turn comes. It resyncs only when the
buffer is full. On the same 60 seeds it still converges 60 of 60 times, and resyncs fall from 777 to 110 (86 %
fewer), with 1,662 commits held. The change belongs in the studio's client, which is not in these repos, so it
is measured here and not made there.

**Not claimed:** this is the studio's protocol shape and its contract file, not its server, which is not in
these repos. There are no element adds or removes, no geometry edits other than moves, and no real WebSocket.
The trials are seeded, so they are reproducible but not exhaustive.

## Change-detection dataset (`change_dataset.py`, `results/change-dataset.json`)

Construction change detection with exact ground truth. Seven fixed cameras watch the tower: four at street level,
a crane camera, a drone camera, and one inside L01 along the south facade. For every revision and camera,
x3d.wgpu (`x3d-view aov`) writes rgb, instance ids, planar depth, normals and a pinhole `camera.json`. For every
consecutive pair, a per-pixel change mask comes from GlobalIds. The instance id at a pixel names the IFC element
there, and `ifc_rev_diff.py` says what happened to that element, reading only the IFC files.

| mask class | meaning |
|---|---|
| 0 unchanged | the same element, with no visible change (a property-only change stays 0) |
| 1 added, 2 removed | the element at the pixel is new, or is gone |
| 3 geometry | a moved or reshaped element is at the pixel, in either frame |
| 4 appearance | the same element, with a new material or type |
| 5 occlusion | a different element, neither added nor removed |
| 255 sky | nothing in either frame |

There are two sequences. **design** is r00 → r06, the full design model at each revision. **site** is r04 →
r05, showing only elements whose `DT_Status` is Installed or UnderConstruction, so the frame is what stands on
site and the structure grows from L07 to L11.

![four pairs: before, after, mask](results/change-dataset-sheet.png)

Mask colours in the sheet: green is added, amber is geometry, blue is appearance and purple is occlusion. Shown
are the site view r04 → r05, the crane camera on r00 → r01, the west facade going to fibre cement (r02 → r03),
and RFI-012's column resize seen from inside L01.

**Checked:**
- The gate holds the masks against the ledger both ways, and is clean on all 49 pairs.
- 4 of 4 planted faults are caught:

  | planted fault | code |
  |---|---|
  | a changed element erased from the mask | `MASK_MISSES_CHANGE` |
  | an unchanged element painted as changed | `MASK_UNLOGGED` |
  | an element's class swapped | `MASK_CLASS` |
  | a camera's principal point moved 1 px | `CAMERA_DRIFT` |

- Two builds into different folders give identical pixels: 427 files, the same `files_sha256`. A full build takes
  82 s on lavapipe and 4 CPU cores, and comes to 343 MB.

**Baselines (IoU of changed pixels):**

| pair | RGB difference > 12 | depth difference > 2 cm |
|---|---|---|
| r00 → r01, design development | 0.73 | 0.89 |
| r01 → r02, column resize (interior only) | 0.16 | 1.00 |
| r02 → r03, facade material | 1.00 | 0.00 |
| r04 → r05, survey: 18 mm slab, 12 mm column | 0.09 | 0.06 |
| site r04 → r05, structure growing | 0.72 | 0.98 |
| all 49 pairs | 0.78 (no false positives) | 0.71 (no false positives) |

What the dataset shows:
- **RGB misses same-colour geometry.** A colour difference sees a material change perfectly and a column
  growing in the same concrete grey badly.
- **Depth is blind to materials.**
- **Neither sees the as-built survey.** 18 mm at this range is under a pixel, and the mask still marks the whole
  element, because the element did move.
- **Three revisions are invisible to every camera.** The progress statuses, the fire rating and the merged
  unit on L12 change no pixel at all. A change ledger catches what cameras cannot.

**Not claimed:**
- No noise, weather, lighting change or clutter: every unchanged pixel is bit-identical between revisions, which
  is why both baselines have no false positives. A real site has all of these.
- Renders are flat-shaded without shadows.
- The dataset itself is not committed: it is 345 MB and rebuilds byte-identically from the revisions. Only the
  receipt (every mask's sha256) and the sheet are.
