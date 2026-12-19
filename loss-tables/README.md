# Loss tables: one schema for what every bridge carries, approximates, clamps or drops

The Blender add-on found the reusable unit first: a **mapping table** with five loss classes, a **loss receipt** that
travels with the export and chains across re-imports, and a **planted fault** per oracle that must fail. Both external
reviews of 4 Dec 2026 named it the most portable thing in the stack. `kit/loomkit/losstable.py` is that unit with the
Blender parts taken out, so the next bridge (IFC, glTF, splats, USD) is a table to fill rather than a new tool.

| piece | what it is |
|---|---|
| `loom.loss-table/1` | one row per source property: `class` (carried, approximated, clamped, dropped, editor_only), `level` (F0 to F6), `target` for writing rows, `limit` for clamped, `refused` for a dropped row the bridge must stop on, an optional `receipt` rule, a grade |
| coverage | every property a real run met has a row or pattern (`UNMAPPED_SOURCE`); every field it wrote is claimed by a writing row or a reasoned structural entry (`UNDECLARED_WRITE`, which is x3d-blender-io's `check_parity.py --fields`); every refusal row the run met was refused (`REFUSAL_NOT_SEEN`) |
| matrix | rows counted by fidelity level and class: the bridge's capability-and-loss matrix |
| `loom.loss-receipt/1` | the entries one conversion lost, totals, the table's hash, `prev` for the receipt it came in with; `head_line()` is the one line a file's head carries |
| plants | the table's own planted faults plus three defaults; each must be rejected with its intended code, or the gate fails `SURVIVING_CONTROL` |

Fidelity levels: F0 encoding, F1 structure and appearance, F2 domain semantics, F3 behaviour, F4 dynamics,
F5 evidence and provenance, F6 live distributed state. A row whose class changes by level says so in `levels`.

## The two tables here

**URDF → X3D** (`urdf.loss.json`, 34 rows, 5 patterns), observed on UR5, Franka Panda and the stress robot
(`tools/observe_urdf.py`; URDFs and collision STLs from Gepetto/example-robot-data `d9fd825`, sha256 as in
`x3d.physics/urdf-bridge/README.md`): 59 properties met, 38 fields written, 4 refusals confirmed by planted copies.

| level | carried | dropped | editor_only |
|---|---|---|---|
| F0 encoding | | | 1 |
| F1 structure | 11 | 8 | |
| F2 domain semantics | 11 | | |
| F3 behaviour | | 6 | |
| F4 dynamics | | 7 | |

The F3 row is the point of the levels: joint limits and mimic joints reach the X3D file as typed Metadata (F2 carried),
but no X3D runtime reads that Metadata, so a ROUTE or an agent can drive a joint past its stop (F3 dropped). FM 505
found the same split in two of three physics adapters.

**One silent drop found while filling the table** (C): `urdf2x3d.py` skips collision primitives (`<box>`, `<cylinder>`,
`<sphere>`) with the comment "counted below", but nothing counts them. Panda's 8 finger boxes are absent from its X3D.
**Fixed in this PR:** the bridge now draws box, cylinder and sphere as X3D `Box`, `Cylinder` (turned onto z) and
`Sphere`, and refuses any other geometry. `x3d.physics/urdf-bridge/prim_check.py` checks every primitive against
MuJoCo 4.2.0's geom over 100 poses: Panda's 8 boxes to 5.6e-16 m, UR5's one box to 1e-12 m, and a built-in test robot
with a tilted box, a cylinder and a sphere to 5.6e-16 m. 3 of 3 planted faults are caught: the cylinder not turned,
box size written as half extents, and the box origin rotation lost. The rows are carried at F1 now, and the receipts
fell from 26 to 24 dropped entries (Panda) and from 18 to 17 (UR5).

**Blender → X3D** (`blender.loss.json`, 268 rows), imported from x3d-blender-io by `tools/import_blender_rna.py`
(both mapping halves; levels assigned by group, Likely). Observed: the sweep's 143 Confirmed rows and the 55 fields
the add-on's 12 golden exports write.

The generic receipt is held to the add-on's own: `tools/cross_check_blender_receipt.py` builds 2,000 random owners
and runs both `loomkit.losstable.evaluate` and x3d-blender-io's `source/receipt.py`. They give the same 4,499 entries,
and a planted fault (one rule's neutral nudged by 0.5) makes them disagree.

## Run

```
python3 -I kit/tests/test_losstable.py                                   # 22 negative controls, both tables, normal and -O
cd kit && python3 -m loomkit losstable ../loss-tables --evidence EV --table urdf.loss.json --observed urdf.observed.json
python3 -I loss-tables/tools/urdf_receipt.py panda.urdf --out panda.receipt.json      # receipts/ holds Panda and UR5
python3 -I loss-tables/tools/observe_urdf.py --mesh-root MESHES --out loss-tables/urdf.observed.json ur5_robot.urdf panda.urdf x3d.physics/urdf-bridge/robots/stress.urdf
python3 -I loss-tables/tools/import_blender_rna.py ../x3d-blender-io --out loss-tables/blender.loss.json --observed loss-tables/blender.observed.json
python3 -I loss-tables/tools/cross_check_blender_receipt.py ../x3d-blender-io
```

## Limits

- Coverage is of what the observed runs met, not of every input a bridge accepts (the witness says so).
- The Blender levels are assigned by row group, not measured per level.
- The receipt is unsigned (a hash chain, as x3dprov); fine for a lab notebook, not for a contract.
- Not done here: IFC, glTF and splat tables, and wiring the receipt head line into urdf2x3d.py's output.
