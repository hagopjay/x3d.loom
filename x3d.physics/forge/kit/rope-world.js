// Box3D with ropes that work: load a forge scene (plain JSON), step it, cut ropes, read what every rope carries.
//
//   import Box3D from "box3d-wasm/standard";                       // npm box3d-wasm 0.2.0 (MIT)
//   import { RopeWorld } from "./rope-world.js";
//   const w = new RopeWorld(await Box3D(), scene);                 // scenes/*.json, or your own
//   w.step(); w.cut("V3"); w.tension("V4"); w.pose("S0");          // SI units, y up, quaternions x y z w
//
// Runs in a browser and in Node. No other dependency, and it draws nothing.
//
// Why a wrapper: Box3D wants a spring as a frequency, and the right frequency for a rope of k N/m changes as the bodies move.
// Left at its first value a rope lost half its pull in our jump test. step() retunes every rope from where the bodies are now.
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const rot = (q, v) => { const t = cross(q, v).map((x) => 2 * x), c = cross(q, t); return v.map((x, i) => x + q[3] * t[i] + c[i]); };
const inv = (q) => [-q[0], -q[1], -q[2], q[3]], v3 = ([x, y, z]) => ({ x, y, z });

export function inertia(b) {
  const m = b.mass, s = b.size; if (b.shape === "box") return [s[1] ** 2 + s[2] ** 2, s[0] ** 2 + s[2] ** 2, s[0] ** 2 + s[1] ** 2].map((x) => m / 12 * x); if (b.shape === "sphere") return Array(3).fill(.4 * m * s[0] ** 2);
  const [r, L] = s; if (b.shape === "cylinder") return [m * (3 * r * r + L * L) / 12, m * r * r / 2, m * (3 * r * r + L * L) / 12];
  const vc = Math.PI * r * r * L, vs = 4 / 3 * Math.PI * r ** 3, mc = m * vc / (vc + vs), ms = m - mc, side = mc * (3 * r * r + L * L) / 12 + ms * (.4 * r * r + L * L / 4 + 3 * L * r / 8); return [side, mc * r * r / 2 + ms * .4 * r * r, side];
}

export class RopeWorld {
  constructor(b3, scene) {
    this.scene = scene; this.time = 0; this.h = scene.h; this.substeps = scene.substeps; this.world = new b3.World({ gravity: v3([0, scene.gravity, 0]), enableSleep: false, enableContinuous: true });
    this.bodies = {}; this.ropes = {}; this.grips = {}; this.joints = {}; this.ground = this.world.createBody({ type: "static" });
    for (const b of scene.bodies) this.addBody(b); for (const j of scene.joints) this.joints[j.id] = this.world[j.type === "hinge" ? "createRevoluteJoint" : "createSphericalJoint"](this.body(j.a), this.body(j.b), { localFrameA: { position: v3(j.pa), ...(j.type === "hinge" ? { rotation: zTo(j.axis) } : {}) }, localFrameB: { position: v3(j.pb), ...(j.type === "hinge" ? { rotation: zTo(j.axis) } : {}) } });
    for (const c of scene.cables) this.addRope(c); for (const g of scene.grips || []) this.addGrip(g); this.events = [...(scene.events || [])].sort((a, b) => a.t - b.t);
  }
  body(id) { return id ? this.bodies[id].h : this.ground; }
  addBody(b) {
    const s = b.size, h = this.world.createBody({ type: b.fixed ? "static" : "dynamic", position: v3(b.p), rotation: { x: b.q[0], y: b.q[1], z: b.q[2], w: b.q[3] }, linearVelocity: v3(b.v), angularVelocity: v3(b.w), linearDamping: 0, angularDamping: 0, enableSleep: false });
    const ball = 4 / 3 * Math.PI * s[0] ** 3, vol = b.shape === "box" ? s[0] * s[1] * s[2] : b.shape === "sphere" ? ball : Math.PI * s[0] ** 2 * s[1] + (b.shape === "capsule" ? ball : 0);
    const m = { density: b.fixed ? 0 : b.mass / vol, friction: b.friction, restitution: b.bounce, ...(b.ghost ? { filter: { categoryBits: 2, maskBits: 0 } } : {}) };
    if (b.shape === "box") h.createBox({ halfExtents: v3(s.map((x) => x / 2)), ...m }); else if (b.shape === "sphere") h.createSphere({ radius: s[0], ...m }); else if (b.shape === "capsule") h.createCapsule({ point1: v3([0, -s[1] / 2, 0]), point2: v3([0, s[1] / 2, 0]), height: s[1], radius: s[0], ...m });
    else h.createHull({ points: Array.from({ length: 32 }, (_, i) => v3([s[0] * Math.cos(i * Math.PI / 8), (i < 16 ? -1 : 1) * s[1] / 2, s[0] * Math.sin(i * Math.PI / 8)])), ...m });
    if (!b.fixed && b.shape !== "cylinder" && Math.abs(h.getMass() / b.mass - 1) > 1e-3) throw Error(`${b.id}: the engine made it ${h.getMass()} kg, not ${b.mass}`);
    this.bodies[b.id] = { h, b, I: b.fixed ? null : inertia(b), p: [...b.p], q: [...b.q] };
  }
  addRope(c) { const d = this.span(c), s = this.tune(c, d); this.ropes[c.id] = { c, j: this.world.createDistanceJoint(this.body(c.a), this.body(c.b), { localFrameA: { position: v3(c.pa) }, localFrameB: { position: v3(c.pb) }, length: c.rest, collideConnected: true, enableSpring: true, ...s, upperSpringForce: 0 }) }; }     // upperSpringForce 0: it never pushes
  cut(id) { const r = this.ropes[id]; if (!r || !r.j) return false; r.j.destroy(); r.j = null; return true; }
  step() {
    while (this.events.length && this.events[0].t <= this.time + this.h / 2) this.cut(this.events.shift().cut);
    for (const { c, j } of Object.values(this.ropes)) if (j) { const s = this.tune(c, this.span(c)); j.setSpringHertz(s.hertz); j.setSpringDampingRatio(s.dampingRatio); }
    this.world.step(this.h, this.substeps); this.time += this.h;
    for (const o of Object.values(this.bodies)) { if (o.b.fixed) continue; const p = o.h.getPosition(), q = o.h.getRotation(); o.p = [p.x, p.y, p.z]; o.q = [q.x, q.y, q.z, q.w]; }
  }
  pose(id) { const o = this.bodies[id]; return [...o.p, ...o.q]; }
  at(id, local) { if (!id) return local; const o = this.bodies[id], r = rot(o.q, local); return o.p.map((x, i) => x + r[i]); }
  span(c) { const A = this.at(c.a, c.pa), B = this.at(c.b, c.pb), d = B.map((x, i) => x - A[i]), l = Math.hypot(...d); return { A, B, l, n: l > 1e-6 ? d.map((x) => x / l) : [0, 1, 0] }; }
  // Inverse mass felt along the rope: 1/m plus what turning adds, both ends.
  tune(c, { A, B, n }) {
    let w = 0; for (const [id, e] of [[c.a, A], [c.b, B]]) { const o = id && this.bodies[id]; if (!o || o.b.fixed) continue; const t = rot(inv(o.q), cross(e.map((x, i) => x - o.p[i]), n)); w += 1 / o.b.mass + t.reduce((q, x, i) => q + x * x / o.I[i], 0); }
    return { hertz: Math.sqrt(c.k * w) / 2 / Math.PI, dampingRatio: c.c / 2 * Math.sqrt(w / c.k) };
  }
  // A hand: {id, a, b, pa, pb, limit N}. It holds like a ball joint up to its limit, then slides while still pulling with that limit,
  // as a real grip does. limit can change while it runs: tired = less.
  addGrip(g) { this.grips[g.id] = { g: { ...g }, j: this.world.createMotorJoint(this.body(g.a), this.body(g.b), { localFrameA: { position: v3(g.pa) }, localFrameB: { position: v3(g.pb) }, linearVelocity: v3([0, 0, 0]), maxVelocityForce: g.limit, maxVelocityTorque: 0, collideConnected: false }) }; }
  setGrip(id, limit) { const o = this.grips[id]; o.g.limit = limit; if (o.j) o.j.setMaxVelocityForce(limit); }
  letGo(id) { const o = this.grips[id]; if (!o || !o.j) return false; o.j.destroy(); o.j = null; return true; }
  grip(id) { const { g, j } = this.grips[id], slid = this.span(g).l; if (!j) return { load: 0, slid, holding: false }; const f = j.getConstraintForce(), load = Math.hypot(f.x, f.y, f.z); return { load, slid, holding: load < .999 * g.limit }; }
  // Newtons in a rope, from its stretch. 0 when it is slack or cut.
  tension(id) { const r = this.ropes[id]; return r && r.j ? Math.max(0, r.c.k * (this.span(r.c).l - r.c.rest)) : 0; }
  ends(id) { const { A, B } = this.span(this.ropes[id].c); return [A, B]; }
}
function zTo(d) { const l = Math.hypot(...d), n = d.map((x) => x / l), w = 1 + n[2]; if (w < 1e-9) return { x: 1, y: 0, z: 0, w: 0 }; const m = Math.hypot(n[0], n[1], w); return { x: -n[1] / m, y: n[0] / m, z: 0, w: w / m }; }

// What the top grip of a hanging chain carries, from the motion alone, so it works with any engine or solver:
// everything below the grip needs this force. bodies: [{mass, v}] below the grip, now and one step earlier. Newtons.
export function gripLoad(now, before, h, gravity = -9.81) {
  const f = [0, 0, 0]; now.forEach((b, i) => { for (let k = 0; k < 3; k++) f[k] += b.mass * ((b.v[k] - before[i].v[k]) / h - (k === 1 ? gravity : 0)); }); return Math.hypot(...f);
}
