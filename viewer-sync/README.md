# Viewer sync: a viewer fix starts here

`x3d.threejs` and `x3d.babylonjs` extract their engines from this repo, so a fix made only in a viewer (or in a site's copy of a bundle) is lost at the next extraction.

`.github/workflows/viewer-drift.yml` runs steps 2 and the viewers' browser tests on every change to the engine sources, and weekly, so drift shows up here before it piles up. It only reads the viewers; it publishes nothing. To run the same check locally, with `x3d.loom`, `x3d.threejs` and `x3d.babylonjs` side by side:

```sh
E2E=1 viewer-sync/sync-viewers.sh
```

| Step | Where |
|---|---|
| 1. Fix and test | `x3d.threejs/bridge` (three.js) or `x3d.webgpu/bridge` (Babylon) in x3d.loom |
| 2. Extract, test, build | `viewer-sync/sync-viewers.sh` |
| 3. Wire page globals | a new loader or library is provided by the viewer (`src/bridge/registerGlobals.ts`, `src/bridge/engineLoader.ts`) |
| 4. Publish | PR in each viewer; merging to main republishes `embed/` on Pages |
| 5. Document | `x3d.docs/docs/viewer-sync.md` |
| 6. Remove workarounds | from any site that patched around the gap |

## Known drift (22 Dec 2026)

A full extraction of loom `450f6d8` into x3d.threejs `a8c3f2c` fails 2 of its 24 unit tests, before any change made here: the NavigationInfo bind stack now exists both in loom
(`x3d.threejs/bridge/src/nodes/Bind.js`) and in the viewer's `x3d-three-hardening.js`, and the new `ClassicVRML.x3d` fixture reaches the Node Zoo, whose JSON round-trip test reads XML only.
Until that is settled, `sync-viewers.sh` stops at x3d.threejs.
