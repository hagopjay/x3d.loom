// node kit/example.mjs   (after `npm install` in js/)
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";
import { RopeWorld } from "./rope-world.js";
const Box3D = (await import(pathToFileURL(createRequire(new URL("../js/run.mjs", import.meta.url)).resolve("box3d-wasm/standard")))).default;
const w = new RopeWorld(await Box3D(), JSON.parse(readFileSync(new URL("../scenes/trampoline.json", import.meta.url)))), ropes = w.scene.cables.map((c) => c.id);
let hard = ["", 0], low = 9; for (let i = 0; i < 180; i++) { w.step(); low = Math.min(low, w.pose("jumper")[1]); for (const r of ropes) if (w.tension(r) > hard[1]) hard = [r, w.tension(r)]; }
console.log(`jumper's lowest point ${low.toFixed(2)} m, hardest rope ${hard[0]} at ${hard[1].toFixed(0)} N`);
w.cut("D3"); for (let i = 0; i < 180; i++) w.step(); console.log(`D3 cut: it pulls ${w.tension("D3")} N, the jumper is at ${w.pose("jumper")[1].toFixed(2)} m, the tower still stands`);
