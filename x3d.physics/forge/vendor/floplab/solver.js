// loom:sim
// ===== Flop Lab's compliant position solver (XPBD), carried from 2D to 3D =====
// No DOM, no clock, no randomness, no engine-approximated maths. What came across from
// x3d.gamelab/src/core.js: substeps, the push-out cap ("a pop that looks like a bounce"),
// friction after every push, block-solved pins, restitution at velocity level, FNV-1a pose hash.
// New here: quaternions, capsules at any angle, box manifolds, muscles with a torque ceiling,
// swing and twist limits, sleeping crates.
import { clamp, sin, cos, atan2 } from "./math.js";

let nextId = 1;
export class Body {
  constructor(o) {
    this.id = o.id || "b" + nextId++; this.role = o.role || ""; this.tag = o.tag || ""; this.shape = o.shape || "box";
    this.hx = (o.size ? o.size[0] : 1) / 2; this.hy = (o.size ? o.size[1] : 1) / 2; this.hz = (o.size ? o.size[2] : 1) / 2;
    this.r = o.r || 0; this.h = o.h || 0;                      // cylinder: radius r, half height h, axis local y
    [this.x, this.y, this.z] = o.p || [0, 0, 0]; [this.qx, this.qy, this.qz, this.qw] = o.q || [0, 0, 0, 1];
    this.px = this.x; this.py = this.y; this.pz = this.z; this.pqx = this.qx; this.pqy = this.qy; this.pqz = this.qz; this.pqw = this.qw;
    [this.vx, this.vy, this.vz] = o.v || [0, 0, 0]; [this.wx, this.wy, this.wz] = o.w || [0, 0, 0];
    this.a = o.a || null; this.b = o.b || null;                // capsule: end points in the body's frame
    this.mass = o.mass || 0; this.fric = o.fric ?? 0.6; this.rest = o.rest ?? 0.05; this.pad = o.pad || 0;
    this.group = o.group || 0; this.mask = o.mask ?? 0xffff; this.layer = o.layer ?? 1; this.off = !!o.off; this.kin = o.kin || null;
    this.gs = o.gs ?? 1; this.lock = !!o.lock; this.limp = false; this.seg = o.seg || ""; this.who = o.who || "";
    this.canSleep = !!o.canSleep; this.asleep = false; this.still = 0; this.spec = o;
    this.im = 0; this.ix = 0; this.iy = 0; this.iz = 0; this.iso = false;
    this.m = 0; this.jx = 0; this.jy = 0; this.jz = 0;          // the awake values of im, ix, iy, iz
    this.samples = []; this.minx = this.maxx = this.miny = this.maxy = this.minz = this.maxz = 0;
    if (this.shape === "ball") this.samples = [[0, 0, 0]];
    if (this.shape === "capsule") {
      const d = Math.sqrt((this.b[0] - this.a[0]) ** 2 + (this.b[1] - this.a[1]) ** 2 + (this.b[2] - this.a[2]) ** 2), n = Math.max(2, Math.ceil(d / (this.r * 1.7)) + 1);
      for (let i = 0; i < n; i++) { const t = i / (n - 1); this.samples.push([this.a[0] + (this.b[0] - this.a[0]) * t, this.a[1] + (this.b[1] - this.a[1]) * t, this.a[2] + (this.b[2] - this.a[2]) * t]); }
    }
    this.setMass(this.mass, o.inertia);
    if (o.asleep) this.sleep();
  }
  setMass(m, inertia) {
    if (!(m > 0) || this.kin) { this.m = 0; this.im = this.ix = this.iy = this.iz = this.jx = this.jy = this.jz = 0; return; }
    let a, b, c;
    if (inertia) a = b = c = inertia;
    else if (this.shape === "box") { const X = 4 * this.hx * this.hx, Y = 4 * this.hy * this.hy, Z = 4 * this.hz * this.hz; a = (m * (Y + Z)) / 12; b = (m * (X + Z)) / 12; c = (m * (X + Y)) / 12; }
    else if (this.shape === "cyl") { b = 0.5 * m * this.r * this.r; a = c = m * (3 * this.r * this.r + 4 * this.h * this.h) / 12; }
    else a = b = c = 0.4 * m * this.r * this.r;
    this.iso = a === b && b === c; this.m = this.im = 1 / m;
    const k = this.lock ? 0 : 1; this.jx = this.ix = k / a; this.jy = this.iy = k / b; this.jz = this.iz = k / c;
  }
  sleep() { this.asleep = true; this.im = this.ix = this.iy = this.iz = 0; this.vx = this.vy = this.vz = this.wx = this.wy = this.wz = 0; }
  wake() { if (!this.asleep) return; this.asleep = false; this.still = 0; this.im = this.m; this.ix = this.jx; this.iy = this.jy; this.iz = this.jz; }
  /** World position of a point given in the body's frame. */
  at(p) { const r = rotq(this, p[0], p[1], p[2]); return [this.x + r[0], this.y + r[1], this.z + r[2]]; }
  local(p) { const r = unrot(this, p[0] - this.x, p[1] - this.y, p[2] - this.z); return [r[0], r[1], r[2]]; }
  velAt(p) { const x = p[0] - this.x, y = p[1] - this.y, z = p[2] - this.z; return [this.vx + this.wy * z - this.wz * y, this.vy + this.wz * x - this.wx * z, this.vz + this.wx * y - this.wy * x]; }
  put(p, q) { [this.x, this.y, this.z] = p; if (q) [this.qx, this.qy, this.qz, this.qw] = q; this.px = this.x; this.py = this.y; this.pz = this.z; this.pqx = this.qx; this.pqy = this.qy; this.pqz = this.qz; this.pqw = this.qw; }
  speed() { return Math.sqrt(this.vx * this.vx + this.vy * this.vy + this.vz * this.vz); }
}
function rotq(b, x, y, z) {
  const tx = 2 * (b.qy * z - b.qz * y), ty = 2 * (b.qz * x - b.qx * z), tz = 2 * (b.qx * y - b.qy * x);
  return [x + b.qw * tx + b.qy * tz - b.qz * ty, y + b.qw * ty + b.qz * tx - b.qx * tz, z + b.qw * tz + b.qx * ty - b.qy * tx];
}
function rotp(b, x, y, z) { // with last substep's orientation
  const tx = 2 * (b.pqy * z - b.pqz * y), ty = 2 * (b.pqz * x - b.pqx * z), tz = 2 * (b.pqx * y - b.pqy * x);
  return [x + b.pqw * tx + b.pqy * tz - b.pqz * ty, y + b.pqw * ty + b.pqz * tx - b.pqx * tz, z + b.pqw * tz + b.pqx * ty - b.pqy * tx];
}
function unrot(b, x, y, z) {
  const tx = 2 * (-b.qy * z + b.qz * y), ty = 2 * (-b.qz * x + b.qx * z), tz = 2 * (-b.qx * y + b.qy * x);
  return [x + b.qw * tx - b.qy * tz + b.qz * ty, y + b.qw * ty - b.qz * tx + b.qx * tz, z + b.qw * tz - b.qx * ty + b.qy * tx];
}
/** World inverse inertia times a vector. */
function iinv(b, x, y, z) {
  if (b.iso || b.ix === 0) return [x * b.ix, y * b.ix, z * b.ix];
  const l = unrot(b, x, y, z); return rotq(b, l[0] * b.ix, l[1] * b.iy, l[2] * b.iz);
}
function turn(b, x, y, z) { // rotate by a small rotation vector
  const { qx, qy, qz, qw } = b;
  let a = qx + 0.5 * (x * qw + y * qz - z * qy), c = qy + 0.5 * (y * qw + z * qx - x * qz), d = qz + 0.5 * (z * qw + x * qy - y * qx), w = qw + 0.5 * (-x * qx - y * qy - z * qz);
  const l = 1 / Math.sqrt(a * a + c * c + d * d + w * w); b.qx = a * l; b.qy = c * l; b.qz = d * l; b.qw = w * l;
}
/** Generalised inverse mass of a push along n at arm r. */
function wn(b, rx, ry, rz, nx, ny, nz) {
  if (b.im === 0) return 0;
  const x = ry * nz - rz * ny, y = rz * nx - rx * nz, z = rx * ny - ry * nx, i = iinv(b, x, y, z);
  return b.im + x * i[0] + y * i[1] + z * i[2];
}
function push(b, rx, ry, rz, x, y, z) { // positional impulse (x,y,z) at arm r
  if (b.im === 0) return;
  b.x += x * b.im; b.y += y * b.im; b.z += z * b.im;
  const i = iinv(b, ry * z - rz * y, rz * x - rx * z, rx * y - ry * x); turn(b, i[0], i[1], i[2]);
}
function kick(b, rx, ry, rz, x, y, z) { // the same at velocity level
  if (b.im === 0) return;
  b.vx += x * b.im; b.vy += y * b.im; b.vz += z * b.im;
  const i = iinv(b, ry * z - rz * y, rz * x - rx * z, rx * y - ry * x); b.wx += i[0]; b.wy += i[1]; b.wz += i[2];
}
function kmat(b, rx, ry, rz, K) { // adds im*I - [r] Iinv [r] to K (xx,xy,xz,yy,yz,zz)
  if (b.im === 0) return;
  const c = (x, y, z) => { const i = iinv(b, ry * z - rz * y, rz * x - rx * z, rx * y - ry * x); return [i[1] * rz - i[2] * ry, i[2] * rx - i[0] * rz, i[0] * ry - i[1] * rx]; };
  const X = c(1, 0, 0), Y = c(0, 1, 0), Z = c(0, 0, 1);
  K[0] += b.im + X[0]; K[1] += X[1]; K[2] += X[2]; K[3] += b.im + Y[1]; K[4] += Y[2]; K[5] += b.im + Z[2];
}

export const WORLD = new Body({ id: "WORLD" }); WORLD.off = false;

export class World {
  constructor(P) {
    this.P = Object.assign({ g: 9.81, substeps: 12, damp: 0.05, maxDepen: 2, slop: 0.002 }, P);
    this.bodies = []; this.joints = []; this.servos = []; this.zones = []; this.contacts = []; this.nc = 0; this.man = []; this.pairs = []; this.np = 0;
    this.events = []; this.time = 0; this.frame = 0; this.act = []; this.f64 = new Float64Array(7); this.u32 = new Uint32Array(this.f64.buffer); this.nopair = new Set();
  }
  add(o) { const b = o instanceof Body ? o : new Body(o); this.bodies.push(b); return b; }
  remove(b) { this.bodies = this.bodies.filter((x) => x !== b); this.joints = this.joints.filter((j) => j.a !== b && j.b !== b); }
  /** Pin a point of A to a point of B (or of the world). Anchors in each body's own frame.
   *  motor: {k, t} spring in N m per radian and torque ceiling in N m, chasing `target`, B's turn seen from A.
   *  lim: {x:[lo,hi], y:[lo,hi], z:[lo,hi]} swing about x and z, twist about y. comp: compliance in m/N. */
  join(o) { const j = Object.assign({ a: null, b: WORLD, la: [0, 0, 0], lb: [0, 0, 0], comp: 0, rope: 0, damp: 0, motor: null, target: [0, 0, 0, 1], rate: [0, 0, 0], tone: 1, lim: null, off: false, maxF: 0, load: 0, tw: 0 }, o); this.joints.push(j); return j; }
  unjoin(j) { const i = this.joints.indexOf(j); if (i >= 0) this.joints.splice(i, 1); }
  /** A servo drags one body toward a world position and turn, with a force and torque ceiling. */
  servo(o) { const s = Object.assign({ b: null, p: null, q: null, v: [0, 0, 0], k: 0, c: 0, f: 0, kq: 0, cq: 0, t: 0, w: [0, 0, 0], sy: 1 }, o); this.servos.push(s); return s; }

  solvePin(j, h) {
    const A = j.a, B = j.b; if (j.off || A.off || B.off || A.im + B.im === 0) return;
    const ra = rotq(A, j.la[0], j.la[1], j.la[2]), rb = rotq(B, j.lb[0], j.lb[1], j.lb[2]);
    let dx = B.x + rb[0] - A.x - ra[0], dy = B.y + rb[1] - A.y - ra[1], dz = B.z + rb[2] - A.z - ra[2];
    if (j.rope) { const l = Math.sqrt(dx * dx + dy * dy + dz * dz); if (l <= j.rope) return; const k = (l - j.rope) / l, n = 1 / l, nx = dx * n, ny = dy * n, nz = dz * n, w = wn(A, ra[0], ra[1], ra[2], nx, ny, nz) + wn(B, rb[0], rb[1], rb[2], nx, ny, nz) + j.comp / (h * h), s = (l * k) / w; push(A, ra[0], ra[1], ra[2], nx * s, ny * s, nz * s); push(B, rb[0], rb[1], rb[2], -nx * s, -ny * s, -nz * s); return; }
    const c = j.comp / (h * h), K = [c, 0, 0, c, 0, c]; kmat(A, ra[0], ra[1], ra[2], K); kmat(B, rb[0], rb[1], rb[2], K);
    const [a, b, d, e, f, g] = K, c0 = e * g - f * f, c1 = d * f - b * g, c2 = b * f - d * e, det = a * c0 + b * c1 + d * c2; if (Math.abs(det) < 1e-18) return;
    let X = (c0 * dx + c1 * dy + c2 * dz) / det, Y = (c1 * dx + (a * g - d * d) * dy + (b * d - a * f) * dz) / det, Z = (c2 * dx + (b * d - a * f) * dy + (a * e - b * b) * dz) / det;
    const F = Math.sqrt(X * X + Y * Y + Z * Z) / (h * h); j.load = F;
    if (j.maxF && F > j.maxF) { const s = j.maxF / F; X *= s; Y *= s; Z *= s; }
    push(A, ra[0], ra[1], ra[2], X, Y, Z); push(B, rb[0], rb[1], rb[2], -X, -Y, -Z);
  }
  /** Turn B by rotation vector e relative to A, shared by inertia. k: stiffness (0 = rigid), t: torque ceiling. */
  solveTurn(A, B, x, y, z, k, t, h) {
    const l = Math.sqrt(x * x + y * y + z * z); if (l < 1e-9) return 0;
    const nx = x / l, ny = y / l, nz = z / l, ia = iinv(A, nx, ny, nz), ib = iinv(B, nx, ny, nz), w = ia[0] * nx + ia[1] * ny + ia[2] * nz + ib[0] * nx + ib[1] * ny + ib[2] * nz; if (w === 0) return 0;
    let s = l / (w + (k ? 1 / (k * h * h) : 0)); const cap = t * h * h; if (t && s > cap) s = cap;
    turn(A, -ia[0] * s, -ia[1] * s, -ia[2] * s); turn(B, ib[0] * s, ib[1] * s, ib[2] * s); return s / (h * h);
  }
  solveAngles(j, h) {
    const A = j.a, B = j.b; if (j.off || A.off || B.off) return;
    if (j.motor && j.tone > 0) { // muscle: error = A * target * conj(B), as a world rotation vector
      const t = j.target, ax = A.qx, ay = A.qy, az = A.qz, aw = A.qw;
      const mx = aw * t[0] + ax * t[3] + ay * t[2] - az * t[1], my = aw * t[1] - ax * t[2] + ay * t[3] + az * t[0], mz = aw * t[2] + ax * t[1] - ay * t[0] + az * t[3], mw = aw * t[3] - ax * t[0] - ay * t[1] - az * t[2];
      const e = err(mx, my, mz, mw, B); j.tw = this.solveTurn(A, B, e[0], e[1], e[2], j.motor.k * j.tone, j.motor.t * j.tone, h);
    } else j.tw = 0;
    if (j.lim) {
      // relative turn, split into twist about y and swing about x and z
      const rx = -A.qx, ry = -A.qy, rz = -A.qz, rw = A.qw; let x = rw * B.qx + rx * B.qw + ry * B.qz - rz * B.qy, y = rw * B.qy - rx * B.qz + ry * B.qw + rz * B.qx, z = rw * B.qz + rx * B.qy - ry * B.qx + rz * B.qw, w = rw * B.qw - rx * B.qx - ry * B.qy - rz * B.qz;
      if (w < 0) { x = -x; y = -y; z = -z; w = -w; }
      const n = Math.sqrt(y * y + w * w); if (n < 1e-6) return;
      const ty = y / n, tw = w / n, sx = x * tw + z * ty, sz = z * tw - x * ty, sw = n;       // q = swing * twist
      const s = Math.sqrt(sx * sx + sz * sz), ang = 2 * atan2(s, sw), kk = s > 1e-9 ? ang / s : 2, L = j.lim, X = sx * kk, Z = sz * kk, T = 2 * atan2(ty, tw);
      const cx = clamp(X, L.x[0], L.x[1]), cz = clamp(Z, L.z[0], L.z[1]), ct = clamp(T, L.y[0], L.y[1]);
      if (cx === X && cz === Z && ct === T) return;
      const a = Math.sqrt(cx * cx + cz * cz), sn = a > 1e-9 ? sin(a / 2) / a : 0.5, ux = cx * sn, uz = cz * sn, uw = cos(a / 2), vy = sin(ct / 2), vw = cos(ct / 2);
      const gx = ux * vw - uz * vy, gy = uw * vy, gz = uz * vw + ux * vy, gw = uw * vw;       // the nearest allowed relative turn
      const mx = A.qw * gx + A.qx * gw + A.qy * gz - A.qz * gy, my = A.qw * gy - A.qx * gz + A.qy * gw + A.qz * gx, mz = A.qw * gz + A.qx * gy - A.qy * gx + A.qz * gw, mw = A.qw * gw - A.qx * gx - A.qy * gy - A.qz * gz;
      const e = err(mx, my, mz, mw, B); this.solveTurn(A, B, e[0], e[1], e[2], 6000, 900, h);
    }
  }
  solveServo(s, h) {
    const b = s.b; if (!b || b.off || b.im === 0) return;
    if (s.p && s.k > 0) {
      let dx = s.p[0] - b.x, dy = (s.p[1] - b.y) * s.sy, dz = s.p[2] - b.z; const w = b.im + 1 / (s.k * h * h);
      let X = dx / w, Y = dy / w, Z = dz / w; const l = Math.sqrt(X * X + Y * Y + Z * Z), cap = s.f * h * h; if (l > cap) { const m = cap / l; X *= m; Y *= m; Z *= m; }
      b.x += X * b.im; b.y += Y * b.im; b.z += Z * b.im;
    }
    if (s.q && s.kq > 0) { const e = err(s.q[0], s.q[1], s.q[2], s.q[3], b); this.solveTurn(WORLD, b, e[0], e[1], e[2], s.kq, s.t, h); }
  }

  // ---- broad phase: sweep and prune along x ----
  broad(dt) {
    const act = this.act; act.length = 0;
    for (const b of this.bodies) {
      if (b.off) continue;
      let ex, ey, ez, cx = b.x, cy = b.y, cz = b.z;
      if (b.shape === "box" || b.shape === "cyl") {
        const hx = b.shape === "box" ? b.hx : b.r, hy = b.shape === "box" ? b.hy : b.h, hz = b.shape === "box" ? b.hz : b.r, X = rotq(b, hx, 0, 0), Y = rotq(b, 0, hy, 0), Z = rotq(b, 0, 0, hz);
        ex = Math.abs(X[0]) + Math.abs(Y[0]) + Math.abs(Z[0]); ey = Math.abs(X[1]) + Math.abs(Y[1]) + Math.abs(Z[1]); ez = Math.abs(X[2]) + Math.abs(Y[2]) + Math.abs(Z[2]);
      } else if (b.shape === "ball") ex = ey = ez = b.r;
      else { const p = rotq(b, b.a[0], b.a[1], b.a[2]), q = rotq(b, b.b[0], b.b[1], b.b[2]); cx += (p[0] + q[0]) / 2; cy += (p[1] + q[1]) / 2; cz += (p[2] + q[2]) / 2; ex = Math.abs(p[0] - q[0]) / 2 + b.r; ey = Math.abs(p[1] - q[1]) / 2 + b.r; ez = Math.abs(p[2] - q[2]) / 2 + b.r; }
      const m = b.im === 0 && !b.kin ? 0.02 : 0.03 + (Math.abs(b.vx) + Math.abs(b.vy) + Math.abs(b.vz) + (Math.abs(b.wx) + Math.abs(b.wy) + Math.abs(b.wz)) * (ex + ey + ez) * 0.5) * dt;
      b.minx = cx - ex - m; b.maxx = cx + ex + m; b.miny = cy - ey - m; b.maxy = cy + ey + m; b.minz = cz - ez - m; b.maxz = cz + ez + m; act.push(b);
    }
    const s = act.slice().sort((p, q) => p.minx - q.minx); let np = 0;
    for (let i = 0; i < s.length; i++) {
      const a = s[i];
      for (let j = i + 1; j < s.length && s[j].minx <= a.maxx; j++) {
        const b = s[j];
        if (a.im === 0 && b.im === 0) { if (!(a.asleep && b.kin) && !(b.asleep && a.kin)) continue; }
        if (a.maxy < b.miny || b.maxy < a.miny || a.maxz < b.minz || b.maxz < a.minz) continue;
        if (!(a.mask & b.layer) || !(b.mask & a.layer)) continue;
        if (a.group && a.group === b.group && (!a.limp || this.nopair.has(a.seg + "|" + b.seg))) continue;
        this.pairs[np++] = a; this.pairs[np++] = b;
      }
    }
    this.np = np;
  }
  contact(a, b, nx, ny, nz, px, py, pz, d) {
    const c = this.contacts[this.nc] || (this.contacts[this.nc] = {}); this.nc++;
    c.a = a; c.b = b; c.nx = nx; c.ny = ny; c.nz = nz; c.d = d; c.ln = 0; c.x = px; c.y = py; c.z = pz;
    const rax = px - a.x, ray = py - a.y, raz = pz - a.z, rbx = px - b.x, rby = py - b.y, rbz = pz - b.z, la = unrot(a, rax, ray, raz), lb = unrot(b, rbx, rby, rbz);
    c.la = la; c.lb = lb;
    c.vn0 = (b.vx + b.wy * rbz - b.wz * rby - a.vx - a.wy * raz + a.wz * ray) * nx + (b.vy + b.wz * rbx - b.wx * rbz - a.vy - a.wz * rax + a.wx * raz) * ny + (b.vz + b.wx * rby - b.wy * rbx - a.vz - a.wx * ray + a.wy * rax) * nz;
    c.mu = Math.sqrt(a.fric * b.fric); c.e = Math.max(a.rest, b.rest); c.pad = Math.max(a.pad, b.pad);
    if (a.asleep !== b.asleep) { const s = a.asleep ? a : b, o = a.asleep ? b : a; if (o.kin || (o.im > 0 && (o.still < 0.25 || !o.canSleep) && (c.vn0 < -0.12 || !o.canSleep))) s.wake(); }
    if (c.vn0 < -1.5) this.events.push({ a, b, speed: -c.vn0, x: px, y: py, z: pz });
    return c;
  }
  ballBall(a, ax, ay, az, ar, b, bx, by, bz, br) {
    const dx = bx - ax, dy = by - ay, dz = bz - az, R = ar + br, q = dx * dx + dy * dy + dz * dz; if (q >= R * R) return;
    const l = Math.sqrt(q), nx = l > 1e-9 ? dx / l : 0, ny = l > 1e-9 ? dy / l : 1, nz = l > 1e-9 ? dz / l : 0, d = R - l, m = ar - d / 2;
    this.contact(a, b, nx, ny, nz, ax + nx * m, ay + ny * m, az + nz * m, d);
  }
  ballBox(c, cx, cy, cz, r, B) {
    const l = unrot(B, cx - B.x, cy - B.y, cz - B.z), qx = clamp(l[0], -B.hx, B.hx), qy = clamp(l[1], -B.hy, B.hy), qz = clamp(l[2], -B.hz, B.hz);
    let x = l[0] - qx, y = l[1] - qy, z = l[2] - qz, d; const q = x * x + y * y + z * z;
    if (q > 1e-14) { if (q >= r * r) return; const s = Math.sqrt(q); x /= s; y /= s; z /= s; d = r - s; }
    else { const ox = B.hx - Math.abs(l[0]), oy = B.hy - Math.abs(l[1]), oz = B.hz - Math.abs(l[2]); x = y = z = 0; if (oy <= ox && oy <= oz) { y = l[1] < 0 ? -1 : 1; d = oy + r; } else if (ox <= oz) { x = l[0] < 0 ? -1 : 1; d = ox + r; } else { z = l[2] < 0 ? -1 : 1; d = oz + r; } }
    const n = rotq(B, x, y, z), m = r - d / 2; this.contact(B, c, n[0], n[1], n[2], cx - n[0] * m, cy - n[1] * m, cz - n[2] * m, d);
  }
  ballCyl(c, cx, cy, cz, r, B) {
    const l = unrot(B, cx - B.x, cy - B.y, cz - B.z), s = Math.sqrt(l[0] * l[0] + l[2] * l[2]), k = s > B.r ? B.r / s : 1, qx = l[0] * k, qy = clamp(l[1], -B.h, B.h), qz = l[2] * k;
    let x = l[0] - qx, y = l[1] - qy, z = l[2] - qz, d; const q = x * x + y * y + z * z;
    if (q > 1e-14) { if (q >= r * r) return; const t = Math.sqrt(q); x /= t; y /= t; z /= t; d = r - t; }
    else { const oy = B.h - Math.abs(l[1]), os = B.r - s; x = y = z = 0; if (oy <= os || s < 1e-6) { y = l[1] < 0 ? -1 : 1; d = oy + r; } else { x = l[0] / s; z = l[2] / s; d = os + r; } }
    const n = rotq(B, x, y, z), m = r - d / 2; this.contact(B, c, n[0], n[1], n[2], cx - n[0] * m, cy - n[1] * m, cz - n[2] * m, d);
  }
  boxCyl(A, B) { // a crate on a disc: its corners against the disc
    for (let i = 0; i < 8; i++) { const p = A.at([i & 1 ? A.hx : -A.hx, i & 2 ? A.hy : -A.hy, i & 4 ? A.hz : -A.hz]); this.ballCyl(A, p[0], p[1], p[2], 0.01, B); }
  }
  boxBox(A, B) { // separating axes, then clip the incident face; edge against edge gives one point
    const a = [rotq(A, 1, 0, 0), rotq(A, 0, 1, 0), rotq(A, 0, 0, 1)], b = [rotq(B, 1, 0, 0), rotq(B, 0, 1, 0), rotq(B, 0, 0, 1)], ha = [A.hx, A.hy, A.hz], hb = [B.hx, B.hy, B.hz];
    const T = [B.x - A.x, B.y - A.y, B.z - A.z], D = (u, v) => u[0] * v[0] + u[1] * v[1] + u[2] * v[2];
    const C = [], Q = [], ta = [], tb = [];
    for (let i = 0; i < 3; i++) { C[i] = []; Q[i] = []; ta[i] = D(T, a[i]); tb[i] = D(T, b[i]); for (let j = 0; j < 3; j++) { C[i][j] = D(a[i], b[j]); Q[i][j] = Math.abs(C[i][j]) + 1e-7; } }
    let best = -1e9, kind = -1, bi = 0, bj = 0;
    for (let i = 0; i < 3; i++) { const s = Math.abs(ta[i]) - ha[i] - hb[0] * Q[i][0] - hb[1] * Q[i][1] - hb[2] * Q[i][2]; if (s > 0) return; if (s > best + 1e-4) { best = s; kind = 0; bi = i; } }
    for (let j = 0; j < 3; j++) { const s = Math.abs(tb[j]) - hb[j] - ha[0] * Q[0][j] - ha[1] * Q[1][j] - ha[2] * Q[2][j]; if (s > 0) return; if (s > best + 1e-4) { best = s; kind = 1; bi = j; } }
    let en = null;
    for (let i = 0; i < 3; i++) for (let j = 0; j < 3; j++) {
      const n = [a[i][1] * b[j][2] - a[i][2] * b[j][1], a[i][2] * b[j][0] - a[i][0] * b[j][2], a[i][0] * b[j][1] - a[i][1] * b[j][0]], l = Math.sqrt(D(n, n)); if (l < 0.05) continue;
      n[0] /= l; n[1] /= l; n[2] /= l; let ra = 0, rb = 0; for (let k = 0; k < 3; k++) { ra += ha[k] * Math.abs(D(n, a[k])); rb += hb[k] * Math.abs(D(n, b[k])); }
      const t = D(T, n), s = Math.abs(t) - ra - rb; if (s > 0) return; if (s > best * 0.9 + 0.004) { best = s; kind = 2; bi = i; bj = j; en = t < 0 ? [-n[0], -n[1], -n[2]] : n; }
    }
    if (kind === 2) {
      const p = [A.x, A.y, A.z], q = [B.x, B.y, B.z];
      for (let k = 0; k < 3; k++) { if (k !== bi) { const s = D(en, a[k]) > 0 ? ha[k] : -ha[k]; for (let c = 0; c < 3; c++) p[c] += a[k][c] * s; } if (k !== bj) { const s = D(en, b[k]) > 0 ? -hb[k] : hb[k]; for (let c = 0; c < 3; c++) q[c] += b[k][c] * s; } }
      const u = a[bi], v = b[bj], w = [q[0] - p[0], q[1] - p[1], q[2] - p[2]], uv = D(u, v), dd = 1 - uv * uv, s = clamp((D(u, w) - uv * D(v, w)) / dd, -ha[bi], ha[bi]), t = clamp((uv * D(u, w) - D(v, w)) / dd, -hb[bj], hb[bj]);
      this.contact(A, B, en[0], en[1], en[2], (p[0] + u[0] * s + q[0] + v[0] * t) / 2, (p[1] + u[1] * s + q[1] + v[1] * t) / 2, (p[2] + u[2] * s + q[2] + v[2] * t) / 2, -best); return;
    }
    const ref = kind === 0 ? A : B, inc = kind === 0 ? B : A, ra = kind === 0 ? a : b, ia = kind === 0 ? b : a, hr = kind === 0 ? ha : hb, hi = kind === 0 ? hb : ha, sg = (kind === 0 ? ta[bi] : -tb[bi]) < 0 ? -1 : 1, n = [ra[bi][0] * sg, ra[bi][1] * sg, ra[bi][2] * sg];
    let f = 0, fd = 0; for (let k = 0; k < 3; k++) { const d = D(n, ia[k]); if (Math.abs(d) > Math.abs(fd)) { fd = d; f = k; } }
    const fs = fd > 0 ? -1 : 1, f1 = (f + 1) % 3, f2 = (f + 2) % 3, r1 = (bi + 1) % 3, r2 = (bi + 2) % 3, O = [ref.x, ref.y, ref.z];
    let P = [[1, 1], [-1, 1], [-1, -1], [1, -1]].map(([u, v]) => { const w = [0, 0, 0]; for (let c = 0; c < 3; c++) w[c] = (c === 0 ? inc.x : c === 1 ? inc.y : inc.z) + ia[f][c] * fs * hi[f] + ia[f1][c] * u * hi[f1] + ia[f2][c] * v * hi[f2] - O[c]; return [D(w, ra[r1]), D(w, ra[r2]), D(w, n)]; });
    for (const [ax, s, l] of [[0, 1, hr[r1]], [0, -1, hr[r1]], [1, 1, hr[r2]], [1, -1, hr[r2]]]) {
      const o = []; for (let k = 0; k < P.length; k++) { const p = P[k], q = P[(k + 1) % P.length], dp = p[ax] * s - l, dq = q[ax] * s - l; if (dp <= 0) o.push(p); if (dp < 0 !== dq < 0 && dp !== dq) { const t = dp / (dp - dq); o.push([p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t, p[2] + (q[2] - p[2]) * t]); } } P = o; if (!P.length) return;
    }
    P = P.filter((p) => p[2] <= hr[bi]); if (!P.length) return;
    if (P.length > 4) { const pick = [[1, 1], [-1, 1], [-1, -1], [1, -1]].map(([u, v]) => P.reduce((m, p) => (p[0] * u + p[1] * v > m[0] * u + m[1] * v + 1e-9 ? p : m))); P = [...new Set(pick)]; }
    const k0 = this.nc;
    for (const p of P) { const d = hr[bi] - p[2], z = p[2] + d / 2, w = [0, 0, 0]; for (let c = 0; c < 3; c++) w[c] = O[c] + ra[r1][c] * p[0] + ra[r2][c] * p[1] + n[c] * z; const s = kind === 0 ? 1 : -1; this.contact(A, B, n[0] * s, n[1] * s, n[2] * s, w[0], w[1], w[2], d); }
    this.man.push(k0, this.nc);
  }
  detect() {
    this.nc = 0; this.man.length = 0; const P = this.pairs;
    for (let i = 0; i < this.np; i += 2) {
      let a = P[i], b = P[i + 1]; if (a.off || b.off) continue;
      const sa = a.samples.length, sb = b.samples.length;
      if (!sa && !sb) { if (a.shape === "box" && b.shape === "box") this.boxBox(a, b); else if (a.shape === "box") this.boxCyl(a, b); else if (b.shape === "box") this.boxCyl(b, a); continue; }
      if (!sa) { const t = a; a = b; b = t; }
      if (!b.samples.length) { for (const s of a.samples) { const p = rotq(a, s[0], s[1], s[2]); if (b.shape === "box") this.ballBox(a, a.x + p[0], a.y + p[1], a.z + p[2], a.r, b); else this.ballCyl(a, a.x + p[0], a.y + p[1], a.z + p[2], a.r, b); } continue; }
      this.roundRound(a, b);
    }
  }
  roundRound(a, b) { // ball or capsule against ball or capsule: closest points of two segments
    const pa = a.shape === "ball" ? [0, 0, 0] : rotq(a, a.a[0], a.a[1], a.a[2]), qa = a.shape === "ball" ? pa : rotq(a, a.b[0], a.b[1], a.b[2]), pb = b.shape === "ball" ? [0, 0, 0] : rotq(b, b.a[0], b.a[1], b.a[2]), qb = b.shape === "ball" ? pb : rotq(b, b.b[0], b.b[1], b.b[2]);
    const ux = qa[0] - pa[0], uy = qa[1] - pa[1], uz = qa[2] - pa[2], vx = qb[0] - pb[0], vy = qb[1] - pb[1], vz = qb[2] - pb[2], wx = a.x + pa[0] - b.x - pb[0], wy = a.y + pa[1] - b.y - pb[1], wz = a.z + pa[2] - b.z - pb[2];
    const A = ux * ux + uy * uy + uz * uz, E = vx * vx + vy * vy + vz * vz, F = vx * wx + vy * wy + vz * wz, C = ux * wx + uy * wy + uz * wz, Bq = ux * vx + uy * vy + uz * vz; let s = 0, t = 0;
    if (A < 1e-12) t = E < 1e-12 ? 0 : clamp(F / E, 0, 1);
    else if (E < 1e-12) s = clamp(-C / A, 0, 1);
    else { const d = A * E - Bq * Bq; s = d > 1e-9 ? clamp((Bq * F - C * E) / d, 0, 1) : 0.5; t = (Bq * s + F) / E; if (t < 0) { t = 0; s = clamp(-C / A, 0, 1); } else if (t > 1) { t = 1; s = clamp((Bq - C) / A, 0, 1); } }
    this.ballBall(a, a.x + pa[0] + ux * s, a.y + pa[1] + uy * s, a.z + pa[2] + uz * s, a.r, b, b.x + pb[0] + vx * t, b.y + pb[1] + vy * t, b.z + pb[2] + vz * t, b.r);
  }
  /** A crate on a face touches at up to four corners. Push once at their middle first: corner by corner
   *  leaves a little spin every substep and stacks rock themselves over (Flop Lab's failure mode 164, in 3D). */
  solveFace(i, e, h) {
    const n = e - i, c = this.contacts[i]; if (n < 3) return; const la = [0, 0, 0], lb = [0, 0, 0]; let d = 0, vn = 0;
    for (let k = i; k < e; k++) { const q = this.contacts[k]; d += q.d / n; vn += q.vn0 / n; for (let j = 0; j < 3; j++) { la[j] += q.la[j] / n; lb[j] += q.lb[j] / n; } }
    const f = this.face || (this.face = {}); f.a = c.a; f.b = c.b; f.nx = c.nx; f.ny = c.ny; f.nz = c.nz; f.la = la; f.lb = lb; f.d = d; f.vn0 = vn; f.ln = 0;
    this.solveContact(f, h); for (let k = i; k < e; k++) this.contacts[k].ln += f.ln / n;
  }
  solveContact(c, h) {
    const A = c.a, B = c.b, ra = rotq(A, c.la[0], c.la[1], c.la[2]), rb = rotq(B, c.lb[0], c.lb[1], c.lb[2]); c.ra = ra; c.rb = rb;
    const sep = (B.x + rb[0] - A.x - ra[0]) * c.nx + (B.y + rb[1] - A.y - ra[1]) * c.ny + (B.z + rb[2] - A.z - ra[2]) * c.nz;
    // push far enough to stop this substep's approach, plus a slow bleed of any older overlap
    const d = Math.min(c.d - sep - this.P.slop, (Math.max(0, -c.vn0) + this.P.maxDepen) * h); if (d <= 0) return;
    const w = wn(A, ra[0], ra[1], ra[2], c.nx, c.ny, c.nz) + wn(B, rb[0], rb[1], rb[2], c.nx, c.ny, c.nz); if (w === 0) return;
    const l = d / w; c.ln += l; push(A, ra[0], ra[1], ra[2], -c.nx * l, -c.ny * l, -c.nz * l); push(B, rb[0], rb[1], rb[2], c.nx * l, c.ny * l, c.nz * l);
  }
  rub(A, B, la, lb, n, ln, mu) { // friction: undo this substep's slide, up to mu times the push
    const ra = rotq(A, la[0], la[1], la[2]), rb = rotq(B, lb[0], lb[1], lb[2]), pa = rotp(A, la[0], la[1], la[2]), pb = rotp(B, lb[0], lb[1], lb[2]);
    let x = B.x + rb[0] - B.px - pb[0] - A.x - ra[0] + A.px + pa[0], y = B.y + rb[1] - B.py - pb[1] - A.y - ra[1] + A.py + pa[1], z = B.z + rb[2] - B.pz - pb[2] - A.z - ra[2] + A.pz + pa[2];
    const k = x * n[0] + y * n[1] + z * n[2]; x -= n[0] * k; y -= n[1] * k; z -= n[2] * k; const s = Math.sqrt(x * x + y * y + z * z); if (s < 1e-10) return;
    x /= s; y /= s; z /= s; const w = wn(A, ra[0], ra[1], ra[2], x, y, z) + wn(B, rb[0], rb[1], rb[2], x, y, z); if (w === 0) return;
    const l = Math.min(s / w, mu * ln); push(A, ra[0], ra[1], ra[2], x * l, y * l, z * l); push(B, rb[0], rb[1], rb[2], -x * l, -y * l, -z * l);
  }
  friction() {
    let m = 0;
    for (let k = 0; k < this.nc; k++) {
      while (m < this.man.length && this.man[m + 1] <= k) m += 2;
      if (m < this.man.length && this.man[m] === k) { // a face: one pull at its middle, plus one that stops it spinning flat on the floor
        const e = this.man[m + 1], c = this.contacts[k]; let ln = 0; const la = [0, 0, 0], lb = [0, 0, 0];
        for (let i = k; i < e; i++) { const q = this.contacts[i]; ln += q.ln; for (let j = 0; j < 3; j++) { la[j] += q.la[j] / (e - k); lb[j] += q.lb[j] / (e - k); } }
        if (ln > 0) { const sp = e - k > 1 ? 0.5 : 1; this.rub(c.a, c.b, la, lb, [c.nx, c.ny, c.nz], ln, c.mu * sp); if (sp < 1) for (let r = 0; r < e - k; r++) { const i = this.flip ? k + r : e - 1 - r, q = this.contacts[i]; if (q.ln > 0) this.rub(q.a, q.b, q.la, q.lb, [q.nx, q.ny, q.nz], q.ln, q.mu * 0.5); } }
        k = e - 1; continue;
      }
      const c = this.contacts[k]; if (c.ln > 0) this.rub(c.a, c.b, c.la, c.lb, [c.nx, c.ny, c.nz], c.ln, c.mu);
    }
  }
  bounce(c) {
    if (c.ln <= 0 || c.vn0 > -0.8) return; const A = c.a, B = c.b, ra = c.ra, rb = c.rb;
    const v = (B.vx + B.wy * rb[2] - B.wz * rb[1] - A.vx - A.wy * ra[2] + A.wz * ra[1]) * c.nx + (B.vy + B.wz * rb[0] - B.wx * rb[2] - A.vy - A.wz * ra[0] + A.wx * ra[2]) * c.ny + (B.vz + B.wx * rb[1] - B.wy * rb[0] - A.vz - A.wx * ra[1] + A.wy * ra[0]) * c.nz;
    const g = Math.max(-c.e * c.vn0, c.pad) - v; if (g <= 0) return;
    const w = wn(A, ra[0], ra[1], ra[2], c.nx, c.ny, c.nz) + wn(B, rb[0], rb[1], rb[2], c.nx, c.ny, c.nz); if (w === 0) return; const j = g / w;
    kick(A, ra[0], ra[1], ra[2], -c.nx * j, -c.ny * j, -c.nz * j); kick(B, rb[0], rb[1], rb[2], c.nx * j, c.ny * j, c.nz * j);
  }
  dampJoints(h) {
    for (const j of this.joints) {
      const A = j.a, B = j.b; if (!j.damp || j.off || A.off || B.off) continue; const w = A.ix + B.ix; if (w === 0) continue;
      const t = rotq(A, j.rate[0], j.rate[1], j.rate[2]), k = Math.min(1, j.damp * h) / w, s = j.tone, x = (B.wx - A.wx - t[0] * s) * k, y = (B.wy - A.wy - t[1] * s) * k, z = (B.wz - A.wz - t[2] * s) * k;
      A.wx += x * A.ix; A.wy += y * A.ix; A.wz += z * A.ix; B.wx -= x * B.ix; B.wy -= y * B.ix; B.wz -= z * B.ix;
    }
    for (const s of this.servos) {
      const b = s.b; if (!b || b.off || b.im === 0) continue;
      if (s.p && s.c > 0) { let x = s.v[0] - b.vx, y = (s.v[1] - b.vy) * s.sy, z = s.v[2] - b.vz; const k = Math.min(1, s.c * h), l = Math.sqrt(x * x + y * y + z * z) * k, cap = s.f * b.im * h, m = l > cap ? (k * cap) / l : k; b.vx += x * m; b.vy += y * m; b.vz += z * m; }
      if (s.q && s.cq > 0) { const k = Math.min(1, s.cq * h); b.wx += (s.w[0] - b.wx) * k; b.wy += (s.w[1] - b.wy) * k; b.wz += (s.w[2] - b.wz) * k; }
    }
  }
  substep(h) {
    const g = this.P.g * h, dk = 1 - this.P.damp * h;
    for (const z of this.zones) this.field(z, h);
    for (const b of this.act) {
      b.px = b.x; b.py = b.y; b.pz = b.z; b.pqx = b.qx; b.pqy = b.qy; b.pqz = b.qz; b.pqw = b.qw;
      if (b.im === 0 && !b.kin) continue;
      if (b.im > 0) b.vy -= g * b.gs;
      b.x += b.vx * h; b.y += b.vy * h; b.z += b.vz * h; turn(b, b.wx * h, b.wy * h, b.wz * h);
    }
    this.detect();
    for (const s of this.servos) this.solveServo(s, h);
    for (const j of this.joints) this.solveAngles(j, h);
    for (const j of this.joints) this.solvePin(j, h);
    for (let r = 0; r < 2; r++) for (let m = 0; m < this.man.length; m += 2) this.solveFace(this.man[m], this.man[m + 1], h);
    if (this.flip) for (let k = this.nc - 1; k >= 0; k--) this.solveContact(this.contacts[k], h); else for (let k = 0; k < this.nc; k++) this.solveContact(this.contacts[k], h);
    this.flip = !this.flip; this.friction();
    for (const b of this.act) {
      if (b.im === 0) continue;
      b.vx = ((b.x - b.px) / h) * dk; b.vy = ((b.y - b.py) / h) * dk; b.vz = ((b.z - b.pz) / h) * dk;
      let x = 2 * (-b.qw * b.pqx + b.qx * b.pqw - b.qy * b.pqz + b.qz * b.pqy), y = 2 * (-b.qw * b.pqy + b.qx * b.pqz + b.qy * b.pqw - b.qz * b.pqx), z = 2 * (-b.qw * b.pqz - b.qx * b.pqy + b.qy * b.pqx + b.qz * b.pqw), w = b.qw * b.pqw + b.qx * b.pqx + b.qy * b.pqy + b.qz * b.pqz;
      const s = (w < 0 ? -1 : 1) * dk / h; b.wx = x * s; b.wy = y * s; b.wz = z * s;
    }
    for (let k = 0; k < this.nc; k++) this.bounce(this.contacts[k]);
    this.dampJoints(h);
  }
  field(z, h) { // wind and foam: boxes of air that push or drag
    if (z.kind !== "wind" && z.kind !== "foam") return;
    for (const b of this.act) {
      if (b.im === 0 || b.lock || Math.abs(b.x - z.p[0]) > z.size[0] / 2 || Math.abs(b.y - z.p[1]) > z.size[1] / 2 || Math.abs(b.z - z.p[2]) > z.size[2] / 2) continue;
      if (z.kind === "wind") { b.vx += z.f[0] * h; b.vy += z.f[1] * h; b.vz += z.f[2] * h; }
      else { const top = z.p[1] + z.size[1] / 2, f = clamp((top - b.y) / 0.5, 0, 1), k = 1 - Math.min(1, 7 * f * h); b.vx *= k; b.vy = b.vy * k + 6.5 * f * h; b.vz *= k; b.wx *= k; b.wy *= k; b.wz *= k; }
    }
  }
  step(dt) {
    this.events.length = 0; const t1 = this.time + dt;
    for (const b of this.bodies) if (b.kin && !b.off) { // a moving set piece: aim its speed at where it should be next
      const t = b.kin(t1), q = t.q || [b.qx, b.qy, b.qz, b.qw]; b.vx = (t.p[0] - b.x) / dt; b.vy = (t.p[1] - b.y) / dt; b.vz = (t.p[2] - b.z) / dt; const e = err(q[0], q[1], q[2], q[3], b); b.wx = e[0] / dt; b.wy = e[1] / dt; b.wz = e[2] / dt;
    }
    this.broad(dt); const n = this.P.substeps, h = dt / n; for (let i = 0; i < n; i++) this.substep(h);
    for (const b of this.bodies) if (b.canSleep && !b.asleep && !b.off) { const v = b.vx * b.vx + b.vy * b.vy + b.vz * b.vz + 0.1 * (b.wx * b.wx + b.wy * b.wy + b.wz * b.wz); b.still = v < 0.006 ? b.still + dt : 0; if (b.still > 0.6) b.sleep(); }
    this.time = t1; this.frame++;
  }
  /** Highest solid point under (x, z) at or below y. The feet use it to find the ground. */
  ground(x, y, z, ok) {
    let best = -1e9, body = null, n = [0, 1, 0];
    for (const b of this.bodies) {
      if (b.off || (b.shape !== "box" && b.shape !== "cyl") || (ok && !ok(b))) continue;
      const R = b.shape === "box" ? Math.sqrt(b.hx * b.hx + b.hy * b.hy + b.hz * b.hz) : b.r + b.h; if (Math.abs(x - b.x) > R || Math.abs(z - b.z) > R || b.y - R > y) continue;
      const o = unrot(b, x - b.x, y - b.y, z - b.z), d = unrot(b, 0, -1, 0); let t = -1, nn = null;
      if (b.shape === "box") { // slab test, entering face only
        let t0 = -1e9, t1 = 1e9, ax = 0; const H = [b.hx, b.hy, b.hz]; let miss = false;
        for (let k = 0; k < 3; k++) { if (Math.abs(d[k]) < 1e-9) { if (Math.abs(o[k]) > H[k]) miss = true; continue; } const u = (-H[k] - o[k]) / d[k], v = (H[k] - o[k]) / d[k], lo = Math.min(u, v), hi = Math.max(u, v); if (lo > t0) { t0 = lo; ax = k; } if (hi < t1) t1 = hi; }
        if (miss || t0 > t1 || t1 < 0) continue; if (t0 < 0) continue; t = t0; nn = [0, 0, 0]; nn[ax] = d[ax] > 0 ? -1 : 1;
      } else { if (Math.abs(d[1]) < 0.3) continue; t = ((d[1] < 0 ? b.h : -b.h) - o[1]) / d[1]; if (t < 0) continue; const hx = o[0] + d[0] * t, hz = o[2] + d[2] * t; if (hx * hx + hz * hz > b.r * b.r) continue; nn = [0, d[1] < 0 ? 1 : -1, 0]; }
      if (y - t > best) { best = y - t; body = b; n = rotq(b, nn[0], nn[1], nn[2]); }
    }
    return { y: best, body, n };
  }
  energy() { let e = 0; for (const b of this.bodies) if (b.im > 0 && !b.off) { const l = unrot(b, b.wx, b.wy, b.wz); e += 0.5 * (b.vx * b.vx + b.vy * b.vy + b.vz * b.vz) / b.im + (b.ix ? 0.5 * (l[0] * l[0] / b.ix + l[1] * l[1] / b.iy + l[2] * l[2] / b.iz) : 0) + this.P.g * b.gs * b.y / b.im; } return e; }
  hash() { let s = 0x811c9dc5; const f = this.f64, u = this.u32; for (const b of this.bodies) { f[0] = b.x; f[1] = b.y; f[2] = b.z; f[3] = b.qx; f[4] = b.qy; f[5] = b.qz; f[6] = b.qw; for (let i = 0; i < 14; i++) { s ^= u[i]; s = Math.imul(s, 16777619); } } return (s >>> 0).toString(16).padStart(8, "0"); }
}
/** World rotation vector that takes body B's turn to quaternion m. */
function err(mx, my, mz, mw, B) {
  let x = -mw * B.qx + mx * B.qw - my * B.qz + mz * B.qy, y = -mw * B.qy + mx * B.qz + my * B.qw - mz * B.qx, z = -mw * B.qz - mx * B.qy + my * B.qx + mz * B.qw, w = mw * B.qw + mx * B.qx + my * B.qy + mz * B.qz;
  if (w < 0) { x = -x; y = -y; z = -z; w = -w; } const s = Math.sqrt(x * x + y * y + z * z); if (s < 1e-9) return [2 * x, 2 * y, 2 * z]; const k = (2 * atan2(s, w)) / s; return [x * k, y * k, z * k];
}
export { rotq, unrot, err };
