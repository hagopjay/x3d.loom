// node run.mjs jolt|floplab scene.json result.json   The Node half of forge/engines.py: same scene in, same poses out.
import { readFileSync, writeFileSync } from "node:fs";
const [, , name, src, dst] = process.argv, sc = JSON.parse(readFileSync(src, "utf8")), h = sc.h / sc.substeps, cuts = {};
for (const e of sc.events) (cuts[Math.round(e.t / sc.h)] ??= []).push(e.cut);
const rot = ([x, y, z, w], v) => { const t = [2 * (y * v[2] - z * v[1]), 2 * (z * v[0] - x * v[2]), 2 * (x * v[1] - y * v[0])]; return [v[0] + w * t[0] + y * t[2] - z * t[1], v[1] + w * t[1] + z * t[0] - x * t[2], v[2] + w * t[2] + x * t[1] - y * t[0]]; };
function inertia(b) {
  const m = b.mass, s = b.size; if (b.shape === "box") return [m * (s[1] ** 2 + s[2] ** 2) / 12, m * (s[0] ** 2 + s[2] ** 2) / 12, m * (s[0] ** 2 + s[1] ** 2) / 12];
  if (b.shape === "sphere") return Array(3).fill(0.4 * m * s[0] ** 2); const [r, L] = s;
  if (b.shape === "cylinder") return [m * (3 * r * r + L * L) / 12, m * r * r / 2, m * (3 * r * r + L * L) / 12];
  const vc = Math.PI * r * r * L, vs = 4 / 3 * Math.PI * r ** 3, mc = m * vc / (vc + vs), ms = m * vs / (vc + vs), side = mc * (3 * r * r + L * L) / 12 + ms * (0.4 * r * r + L * L / 4 + 3 * L * r / 8); return [side, mc * r * r / 2 + ms * 0.4 * r * r, side];
}
function loop(step, read, cut) { const pose = [read()], ms = []; for (let k = 0; k < sc.steps; k++) { for (const c of cuts[k] ?? []) cut(c); const t = performance.now(); step(); ms.push(performance.now() - t); pose.push(read()); } ms.sort((a, b) => a - b); return { pose, ms: ms[ms.length >> 1] }; }

async function jolt() {
  const J = await (await import("jolt-physics")).default(), set = new J.JoltSettings(), F = new J.ObjectLayerPairFilterTable(3), B = new J.BroadPhaseLayerInterfaceTable(3, 2);
  F.EnableCollision(0, 1); F.EnableCollision(1, 1); B.MapObjectToBroadPhaseLayer(0, new J.BroadPhaseLayer(0)); B.MapObjectToBroadPhaseLayer(1, new J.BroadPhaseLayer(1)); B.MapObjectToBroadPhaseLayer(2, new J.BroadPhaseLayer(1));
  set.mObjectLayerPairFilter = F; set.mBroadPhaseLayerInterface = B; set.mObjectVsBroadPhaseLayerFilter = new J.ObjectVsBroadPhaseLayerFilterTable(B, 2, F, 3); set.mMaxWorkerThreads = 0;
  const jolt = new J.JoltInterface(set), sys = jolt.GetPhysicsSystem(), bi = sys.GetBodyInterface(), H = {}, C = {}; sys.SetGravity(new J.Vec3(0, sc.gravity, 0));
  const ps = sys.GetPhysicsSettings(); ps.mAllowSleeping = false; sys.SetPhysicsSettings(ps);
  const groups = new J.GroupFilterTable(sc.bodies.length); sc.bodies.forEach((b, i) => b.i = i); const at = Object.fromEntries(sc.bodies.map((b) => [b.id, b]));
  for (const j of sc.joints) if (j.a && j.b) groups.DisableCollision(at[j.a].i, at[j.b].i);
  for (const b of sc.bodies) {
    const s = b.size, shape = b.shape === "box" ? new J.BoxShape(new J.Vec3(s[0] / 2, s[1] / 2, s[2] / 2), 0.01) : b.shape === "sphere" ? new J.SphereShape(s[0]) : b.shape === "capsule" ? new J.CapsuleShape(s[1] / 2, s[0]) : new J.CylinderShape(s[1] / 2, s[0], 0.005);
    const c = new J.BodyCreationSettings(shape, new J.RVec3(...b.p), new J.Quat(...b.q), b.fixed ? J.EMotionType_Static : J.EMotionType_Dynamic, b.fixed ? 0 : b.ghost ? 2 : 1);
    c.mFriction = b.friction; c.mRestitution = b.bounce; c.mLinearDamping = 0; c.mAngularDamping = 0; c.mApplyGyroscopicForce = true; c.mMaxAngularVelocity = 500; c.mCollisionGroup.SetGroupFilter(groups); c.mCollisionGroup.SetGroupID(0); c.mCollisionGroup.SetSubGroupID(b.i);
    if (!b.fixed) { c.mMassPropertiesOverride.mMass = b.mass; c.mOverrideMassProperties = J.EOverrideMassProperties_CalculateInertia; }     // Jolt's own solid inertia for the shape
    const body = bi.CreateBody(c); bi.AddBody(body.GetID(), J.EActivation_Activate); if (!b.fixed) { bi.SetLinearVelocity(body.GetID(), new J.Vec3(...b.v)); bi.SetAngularVelocity(body.GetID(), new J.Vec3(...b.w)); } H[b.id] = body;
  }
  const w = (id) => id ? H[id] : J.Body.prototype.sFixedToWorld;
  const add = (s, j) => { s.mSpace = J.EConstraintSpace_LocalToBodyCOM; s.mPoint1 = new J.RVec3(...j.pa); s.mPoint2 = new J.RVec3(...j.pb); const c = s.Create(w(j.a), w(j.b)); sys.AddConstraint(c); return c; };
  for (const j of sc.joints) add(new J.PointConstraintSettings(), j);
  for (const c of sc.cables) { const s = new J.DistanceConstraintSettings(); s.mMinDistance = 0; s.mMaxDistance = c.rest; const q = s.mLimitsSpringSettings; q.mMode = J.ESpringMode_StiffnessAndDamping; q.mStiffness = c.k; q.mDamping = c.c; C[c.id] = add(s, c); }
  const ids = sc.bodies.map((b) => H[b.id]), read = () => ids.map((b) => { const p = b.GetPosition(), q = b.GetRotation(); return [p.GetX(), p.GetY(), p.GetZ(), q.GetX(), q.GetY(), q.GetZ(), q.GetW()]; });
  return { version: "jolt-physics 1.1.2", ...loop(() => jolt.Step(sc.h, sc.substeps), read, (c) => sys.RemoveConstraint(C[c])) };
}

async function floplab() {
  const { World } = await import(process.env.FLOPLAB ?? "../vendor/floplab/solver.js"), w = new World({ g: -sc.gravity, substeps: Math.max(12, sc.substeps), damp: 0 }), H = {}, C = {};
  for (const b of sc.bodies) { const s = b.size, o = { id: b.id, p: b.p, q: b.q, v: b.v, w: b.w, mass: b.fixed ? 0 : b.mass, fric: b.friction, rest: b.bounce, off: false };
    if (b.shape === "box") Object.assign(o, { shape: "box", size: s }); if (b.shape === "sphere") Object.assign(o, { shape: "ball", r: s[0] }); if (b.shape === "capsule") Object.assign(o, { shape: "capsule", r: s[0], a: [0, -s[1] / 2, 0], b: [0, s[1] / 2, 0] }); if (b.shape === "cylinder") Object.assign(o, { shape: "cyl", r: s[0], h: s[1] / 2 });
    const B = H[b.id] = w.add(o); if (!b.fixed) { const I = inertia(b); [B.ix, B.iy, B.iz] = [B.jx, B.jy, B.jz] = I.map((x) => 1 / x); B.iso = I[0] === I[1] && I[1] === I[2]; } if (b.ghost) B.mask = 0; }
  for (const j of sc.joints) { const o = { la: j.pa, lb: j.pb }; if (j.a) o.a = H[j.a]; if (j.b) o.b = H[j.b]; if (!j.a) { o.a = H[j.b]; o.la = j.pb; delete o.b; o.lb = j.pa; } w.join(o); if (j.a && j.b) { H[j.a].group = H[j.b].group = 1; } }
  for (const c of sc.cables) { const o = { la: c.pa, lb: c.pb, rope: c.rest, comp: 1 / c.k }; if (c.a) { o.a = H[c.a]; if (c.b) o.b = H[c.b]; } else { o.a = H[c.b]; o.la = c.pb; o.lb = c.pa; } C[c.id] = w.join(o); }
  const ids = sc.bodies.map((b) => H[b.id]); return { version: "flop-lab-3d solver.js", ...loop(() => w.step(sc.h), () => ids.map((b) => [b.x, b.y, b.z, b.qx, b.qy, b.qz, b.qw]), (c) => w.unjoin(C[c])) };
}
// Inverse mass felt along a cable at the start: 1/m plus what turning adds, both ends. Box3D asks for a frequency, not a stiffness.
function feel(c, at) {
  const X = (s) => { const b = at[c[s]]; if (!b) return c["p" + s]; const r = rot(b.q, c["p" + s]); return b.p.map((x, i) => x + r[i]); }, A = X("a"), B = X("b"), d = B.map((x, i) => x - A[i]), l = Math.hypot(...d), n = l > 1e-6 ? d.map((x) => x / l) : [0, 1, 0]; let w = 0;
  for (const [s, e] of [["a", A], ["b", B]]) { const b = at[c[s]]; if (!b || b.fixed) continue; const r = e.map((x, i) => x - b.p[i]), t = rot([-b.q[0], -b.q[1], -b.q[2], b.q[3]], [r[1] * n[2] - r[2] * n[1], r[2] * n[0] - r[0] * n[2], r[0] * n[1] - r[1] * n[0]]), I = inertia(b); w += 1 / b.mass + t.reduce((q, x, i) => q + x * x / I[i], 0); }
  return w;
}
async function box3d() {
  const b3 = await (await import("box3d-wasm/standard")).default(), v = ([x, y, z]) => ({ x, y, z }), w = new b3.World({ gravity: v([0, sc.gravity, 0]), enableSleep: false, enableContinuous: true }), H = {}, C = {}, at = Object.fromEntries(sc.bodies.map((b) => [b.id, b]));
  for (const b of sc.bodies) {
    const s = b.size, B = H[b.id] = w.createBody({ type: b.fixed ? "static" : "dynamic", position: v(b.p), rotation: { x: b.q[0], y: b.q[1], z: b.q[2], w: b.q[3] }, linearVelocity: v(b.v), angularVelocity: v(b.w), linearDamping: 0, angularDamping: 0, enableSleep: false });
    const vol = b.shape === "box" ? s[0] * s[1] * s[2] : b.shape === "sphere" ? 4 / 3 * Math.PI * s[0] ** 3 : Math.PI * s[0] ** 2 * s[1] + (b.shape === "capsule" ? 4 / 3 * Math.PI * s[0] ** 3 : 0), m = { density: b.fixed ? 0 : b.mass / vol, friction: b.friction, restitution: b.bounce, ...(b.ghost ? { filter: { categoryBits: 2, maskBits: 0 } } : {}) };
    if (b.shape === "box") B.createBox({ halfExtents: v(s.map((x) => x / 2)), ...m }); else if (b.shape === "sphere") B.createSphere({ radius: s[0], ...m }); else if (b.shape === "capsule") B.createCapsule({ point1: v([0, -s[1] / 2, 0]), point2: v([0, s[1] / 2, 0]), height: s[1], radius: s[0], ...m });
    else B.createHull({ points: Array.from({ length: 32 }, (_, i) => v([s[0] * Math.cos(i * Math.PI / 8), (i < 16 ? -1 : 1) * s[1] / 2, s[0] * Math.sin(i * Math.PI / 8)])), ...m });
  }
  const world = w.createBody({ type: "static" }), g = (id) => id ? H[id] : world, F = (j) => ({ localFrameA: { position: v(j.pa) }, localFrameB: { position: v(j.pb) } });
  for (const j of sc.joints) w.createSphericalJoint(g(j.a), g(j.b), F(j));
  for (const c of sc.cables) { const q = feel(c, at); C[c.id] = w.createDistanceJoint(g(c.a), g(c.b), { ...F(c), length: c.rest, collideConnected: true, enableSpring: true, hertz: Math.sqrt(c.k * q) / 2 / Math.PI, dampingRatio: c.c / 2 * Math.sqrt(q / c.k), upperSpringForce: 0 }); }        // no push: a rope
  const ids = sc.bodies.map((b) => H[b.id]), mass = Math.max(...sc.bodies.filter((b) => !b.fixed).map((b) => Math.abs(H[b.id].getMass() / b.mass - 1))); if (mass > 1e-3) throw Error("mass was not taken over: " + mass);
  return { version: "box3d-wasm 0.2.0", ...loop(() => w.step(sc.h, sc.substeps), () => ids.map((b) => { const p = b.getPosition(), q = b.getRotation(); return [p.x, p.y, p.z, q.x, q.y, q.z, q.w]; }), (c) => C[c].destroy()) };
}
writeFileSync(dst, JSON.stringify(await ({ jolt, box3d, floplab })[name]()));
