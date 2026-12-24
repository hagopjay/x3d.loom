# Rope kit: Box3D with ropes that work

Everything a game needs to run our tensegrity tower and hanging chains, measured against exact answers in [`../results/bench.json`](../results/bench.json).

| File | What it is |
|---|---|
| `rope-world.js` | One small module over `box3d-wasm` 0.2.0. `step()`, `cut(id)`, `tension(id)`, `pose(id)`, `addGrip()` for hands that slip, and `gripLoad()` for any engine |
| `../scenes/*.json` | The physics to load: bodies, ball joints, ropes, timed cuts |
| `../x3d/*.x3d` | The same scenes, already solved, playing in any X3D viewer. They hold the physics too |
| `example.mjs` | Loads the tower, drops the jumper, cuts a rope, prints the loads |

```js
import Box3D from "box3d-wasm/standard";
import { RopeWorld } from "./rope-world.js";
const w = new RopeWorld(await Box3D(), await (await fetch("trampoline.json")).json());
w.step();                      // 1/60 s
w.cut("D3");
colour(w.tension("V6"));       // newtons
```

## Hands that slip

```js
w.addGrip({ id: "left", a: "p0", b: "p1", pa: [0, -0.9, 0], pb: [0, 0.9, 0], limit: 5500 });
w.grip("left");                // { load: N, slid: m, holding: true }
w.setGrip("left", 4000);       // tired
w.letGo("left");
```

Below its limit a grip holds like a ball joint. At its limit it slides and keeps pulling with that limit. An 80 kg weight on a 700 N grip slides 0.532 m in the first second, and the exact answer is 0.530 m. In the swinging chain with the 200 kg hook, strong grips creep up to 8 mm in four seconds, and the reported load agrees with the motion within 0.1 %. Reset a grip by letting go and adding it again.

## The scenes

| Scene | Bodies | Ropes | What to do with it |
|---|---|---|---|
| `tower-classic` | 9 struts | 39 | Stands 3.7 m tall. The 12 saddle ropes, `D0` to `D11`, are the dangerous ones: cutting one can bring it down. The other 27 are safe one at a time |
| `tower-strong` | 9 struts | 51 | Twelve spare ropes (`X`). It survives any single cut |
| `trampoline` | 9 struts, 1 jumper | 54 | 75 kg on three bungees (`J`) in the crown |
| `trampoline-cut` | the same | 54 | Eight timed cuts. It sags from the fourth and comes down at the sixth |
| `human-chain` | 4 people, 1 hook | none | 200 kg hook, ball-joint grips |

## Rules we measured

- **Ropes this stiff need 16 inner steps.** The JSON asks for them. At 4, the light rope tower still works and a rope ten times stiffer falls apart.
- **The first rope to break should be a `D`.** Players will find that a classic tower has one weak ring. Two engines that share no code both put every fall in that ring.
- **Colour a rope by its tension over 1.3 times the hardest rope at rest.** Dark is slack, blue light, green working, yellow hard, red over.
- **Box3D's bungees lose height.** At 16 inner steps a bounce keeps about 90 % of its height, where the exact answer keeps all of it. Good for a game, wrong for a bungee calculation.
- **Grip load without asking the engine:** `gripLoad()` needs only the masses and velocities of what hangs below the grip. It matched the exact pendulum to 0.05 %.
- **Bodies, joints and ropes must be made in the same order** for two machines to agree to the last bit. Another order gives the same motion, with different last digits.

- **Serve the engine as JavaScript.** `box3d-wasm` ends in `.mjs`; a server that sends that as plain text makes browsers refuse it. Rename it to `.js` if you cannot change the server.
- **The jumper touches nothing but its bungees.** After a collapse it can sink through the floor. Clamp it, or remove `ghost` from the scene.

Not measured: a phone. On our cloud machine a tower frame takes about a quarter of a millisecond.
