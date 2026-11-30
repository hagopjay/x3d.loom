# x3d.export compile tier: a KHR_interactivity runtime that an X3D browser can host

**Why it exists.** The reverse direction (glTF → X3D) maps a glTF behaviour graph to X3D event nodes when the graph is plain animation playback. Real assets are not like that:
- In the 123 public KHR_interactivity sample GLBs (needle-tools/glTF-Interactivity-Sample-Assets, CC-BY-4.0, commit 5250de2), only 23 of 20,531 graph nodes are `animation/start`.
- The rest are programs: variable/set 2,350, flow/branch 2,132, pointer/set 1,396, debug/log 3,070 and so on (FM 630).
- The exact reverse tier maps 0 of those 23, because every one sits behind a `flow/sequence`.

So the compile tier does not translate node by node. It *runs* the graph: `src/interactivity.js` is a KHR_interactivity runtime written to the ratified text (KhronosGroup/glTF main da88a3b, `extensions/2.0/Khronos/KHR_interactivity/Specification.adoc`). It is plain JavaScript with no imports. The same file runs in Node and inside an X3D `Script` node.

## Result (29 Nov 2026; receipts `receipts/interactivity/`)
The test set has 108 test graphs and 492 subtests from the samples' `Tests/Interactivity`. Each subtest names a result variable and its expected value.

| | Node | X_ITE 16.6.0 (inside an X3D Script) |
|---|--:|--:|
| subtests passed (result variable = expected value) | **472** | **472** |
| disagreements between the two hosts | 0 | 0 |
| failures caused by the runtime | **0** | **0** |
| unreachable: the variable starts at the expected value's opposite and every write sets the start value again | 6 | 6 |
| asset vs ratified spec, each with its spec line (`cases/interactivity-asset-notes.json`) | 12 | 12 |
| statistical (a Monte Carlo estimate; the graph's own tolerance check passes) | 2 | 2 |

**The asset-vs-spec cases:**
- **Matrix order (combine4x4, matCompose, transform).** The ratified spec stores matrices column-major (spec line 5019); the assets expect row-major.
- **matDecompose `isValid`.** The assets read an `isValid` output that the ratified operation does not have. That makes the graph invalid, and it is rejected whole, as the spec requires.
- **variable/interpolate easing.** The spec's easing is g = f_y∘f_x⁻¹ (line 3813). The asset applies f_y alone.

The runtime follows the spec in every case, never the asset.

**Ops beyond the ratified list.** 24 of the passing subtests exercise six hyperbolic operations (sinh, cosh, tanh, asinh, acosh, atanh). They are in the assets but not in the ratified operation list, so they are implemented and reported here separately.

## What the runtime covers
- **Operations:** 123 of the 129 operations in the ratified text, including every flow operation (sequence, branch, switch, for, while, doN, multiGate, waitAll, setDelay, cancelDelay, throttle). Not built yet: `event/stopPropagation`, `math/quatFromAngles`, `math/rgbFromOkLCh`, `math/rgbToOkLCh`, `pointer/interpolate`, `ref/eq`. None of them is used by the test set; a graph that uses one is reported as unsupported.
- **Variables:** variable get/set/interpolate, with the spec's cubic-Bézier easing.
- **Object model:** pointer get/set through the host.
- **Events:** event onStart / onTick / onSelect / send / receive (custom events with their declared initial values); debug/log.
- **Animation:** animation start / stop / stopAt, through `host.animation`.
- **Type defaults:** as the spec defines them (float NaN, int 0, bool false).
- **Validity:** a reference to an output socket an operation does not have rejects the graph.

## The host contract
The runtime knows nothing about X3D or glTF engines. A host gives it:
- `get(pointer, type)` and `set(pointer, value, type)` over the glTF Asset Object Model;
- `now()`;
- `log()`;
- optionally `animation`.

`tools/interactivity_conformance.js` uses the glTF JSON itself as the object model. In an X3D world, the same contract maps:
- `/nodes/i/translation`, `rotation`, `scale` and the `KHR_node_visibility` visible flag onto Transform fields;
- `/materials/i/…` onto Material fields;
- `onSelect` onto TouchSensor ROUTEs into the Script;
- `onTick` onto a TimeSensor.

That mapping is the next step. The conformance run proves the runtime inside X_ITE's Script engine, not yet against X3D fields.

## Run it
```
node tools/interactivity_conformance.js …/Tests/Interactivity receipts/interactivity/node.json
CHROME=… node tools/interactivity_xite.js …/Tests/Interactivity receipts/interactivity/xite.json
```
