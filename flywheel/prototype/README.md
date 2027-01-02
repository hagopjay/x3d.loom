# Flywheel prototype, version 0

Runs offline, calls no model, changes no repository. Plan and reading: the document "X3D flywheel: from prototype to live loop".

    python3 fw.py turn --repos <folder with the checkouts> --python <x3d_mcp>/.venv/bin/python
    python3 fw.py selftest --repos <same> --python <same>        # tampered turns must lose their state
    python3 fw.py turn turns/turn-003.json --repos <same> --python <same> --xite <x_ite dist>    # turns 2 and 3 play a scene
    python3 -I guards/colour_detour.py <any repo>

| Turn | Mistake | Guard | State, 2 January 2027 |
|---|---|---|---|
| 1 | x3d_mcp moved its folder and nothing turned red | `x3d_mcp_paths.py` | reused: x3d-blender-io, x3d.STEM, x3d.nVidia |
| 2 | a texture without a Material glowed in the dark | `texture_ignores_light.py` | guarded: eight other repositories have none |
| 3 | blue eased to orange by way of violet and red | `colour_detour.py` | reused: x3d-blender-io, x3d.nVidia; a person must say which blends are meant |
| 4 | node lists came from a replaced object model | `object_model_pins.py` | reused: x3d.loom |

"Reused" means the guard found something in another repository. None of them has adopted a guard yet. Playing needs node
with playwright beside this folder. Turn 1 and turn 4 were run with x3d-blender-io at f07a823, before its fix.

| Path | What |
|---|---|
| `fw.py` | recomputes a turn's state (candidate, reproduced, guarded, reused) by running its commands |
| `turns/`, `signals/` | four turns with their receipts, and the scenes turns 2 and 3 play |
| `loop/` | the moving picture of the loop, with its log: open `index.html` |
| `guards/`, `fixtures/` | the guards, with cases they must reject, corrected twins and legal decoys |
| `evals/` | the scripts behind every number, the sealed intents, and `results/` |
| `expert/` | the review page, its answer key (do not read it before answering) and `score_labels.py`; `decisions-001.json` is what the first answers settled, `round-2/` the revised scenes and `review-002.html` the second review (score it with `key-002.json`) |

`evals/play-anchored.mjs` is x3d.loom `flywheel/intent-1/play.mjs` with two changes: a looping clock with no start time
starts when the scene is served, and "at load" means one second after loading. The eval scripts are working scripts with
paths under /tmp/p and /tmp/w: change those to rerun them.

Commits: x3d.loom b5205bc, x3d_mcp 7630746, x3d-blender-io 816eaec, x3d.nVidia 96b18c2, x3d.STEM f067366, x3dsure f1ded6a,
x3d.go dfe98d5, x3d.wgpu bdeb7bf. X_ITE 16.8.0. Chromium 159.0.8154.112 with software rendering.
