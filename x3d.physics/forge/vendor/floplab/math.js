// loom:sim
// Portable maths for the simulation: only + - * / and Math.sqrt, so two JavaScript
// engines can agree bit for bit. sin, cos and atan2 are Flop Lab's own (x3d.gamelab/src/core.js).
export const PI = Math.PI, TAU = 2 * PI, DEG = PI / 180;
export const clamp = (v, a, b) => (v < a ? a : v > b ? b : v);
export const lerp = (a, b, t) => a + (b - a) * t;
export const smooth = (t) => { t = clamp(t, 0, 1); return t * t * (3 - 2 * t); };
const A = 1.5707963267341256, B = 6.077100506506192e-11;
const sk = (r) => { const q = r * r; return r * (1 + q * (-1 / 6 + q * (1 / 120 + q * (-1 / 5040 + q * (1 / 362880 + q * (-1 / 39916800 + q * (1 / 6227020800 + q * (-1 / 1307674368000)))))))); };
const ck = (r) => { const q = r * r; return 1 + q * (-1 / 2 + q * (1 / 24 + q * (-1 / 720 + q * (1 / 40320 + q * (-1 / 3628800 + q * (1 / 479001600 + q * (-1 / 87178291200))))))); };
export function sin(x) { const k = Math.round(x * 0.6366197723675814), r = x - k * A - k * B, q = k & 3; return q === 0 ? sk(r) : q === 1 ? ck(r) : q === 2 ? -sk(r) : -ck(r); }
export function cos(x) { const k = Math.round(x * 0.6366197723675814), r = x - k * A - k * B, q = k & 3; return q === 0 ? ck(r) : q === 1 ? -sk(r) : q === 2 ? -ck(r) : sk(r); }
export function atan2(y, x) {
  const ax = Math.abs(x), ay = Math.abs(y); if (ax === 0 && ay === 0) return 0;
  let t = ax > ay ? ay / ax : ax / ay;
  t = t / (1 + Math.sqrt(1 + t * t)); t = t / (1 + Math.sqrt(1 + t * t));
  const q = t * t; let sum = 0; for (let n = 27; n >= 1; n -= 2) sum = (n % 4 === 1 ? 1 : -1) / n + q * sum;
  let r = 4 * t * sum; if (ay > ax) r = PI / 2 - r; if (x < 0) r = PI - r; return y < 0 ? -r : r;
}
export function rng(seed) {
  let s = seed >>> 0;
  return () => { s = (s + 0x6d2b79f5) >>> 0; let t = s; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
// small vectors and quaternions as arrays [x,y,z] and [x,y,z,w]
export const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
export const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
export const mul = (a, k) => [a[0] * k, a[1] * k, a[2] * k];
export const mad = (a, b, k) => [a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k];
export const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
export const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
export const len = (a) => Math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2]);
export const norm = (a) => { const l = len(a) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };
export const mixv = (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
export const I4 = [0, 0, 0, 1];
export const conj = (q) => [-q[0], -q[1], -q[2], q[3]];
export const qmul = (a, b) => [a[3] * b[0] + a[0] * b[3] + a[1] * b[2] - a[2] * b[1], a[3] * b[1] - a[0] * b[2] + a[1] * b[3] + a[2] * b[0], a[3] * b[2] + a[0] * b[1] - a[1] * b[0] + a[2] * b[3], a[3] * b[3] - a[0] * b[0] - a[1] * b[1] - a[2] * b[2]];
export const qnorm = (q) => { const l = Math.sqrt(q[0] * q[0] + q[1] * q[1] + q[2] * q[2] + q[3] * q[3]) || 1; return [q[0] / l, q[1] / l, q[2] / l, q[3] / l]; };
export function rot(q, v) {
  const tx = 2 * (q[1] * v[2] - q[2] * v[1]), ty = 2 * (q[2] * v[0] - q[0] * v[2]), tz = 2 * (q[0] * v[1] - q[1] * v[0]);
  return [v[0] + q[3] * tx + q[1] * tz - q[2] * ty, v[1] + q[3] * ty + q[2] * tx - q[0] * tz, v[2] + q[3] * tz + q[0] * ty - q[1] * tx];
}
export const axis = (a, t) => { const s = sin(t / 2); return [a[0] * s, a[1] * s, a[2] * s, cos(t / 2)]; };
/** Rotation vector (axis times angle) of a quaternion, short way round. */
export function qlog(q) {
  let [x, y, z, w] = q; if (w < 0) { x = -x; y = -y; z = -z; w = -w; }
  const s = Math.sqrt(x * x + y * y + z * z); if (s < 1e-9) return [2 * x, 2 * y, 2 * z];
  const k = (2 * atan2(s, w)) / s; return [x * k, y * k, z * k];
}
export const qexp = (v) => { const a = len(v); return a < 1e-9 ? qnorm([v[0] / 2, v[1] / 2, v[2] / 2, 1]) : axis([v[0] / a, v[1] / a, v[2] / a], a); };
/** Normalised lerp. Clip poses are 24 to a beat, close enough that slerp adds nothing. */
export function qmix(a, b, t) { const d = a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3], s = d < 0 ? -t : t, r = 1 - t; return qnorm([a[0] * r + b[0] * s, a[1] * r + b[1] * s, a[2] * r + b[2] * s, a[3] * r + b[3] * s]); }
export function between(a, b) {
  const u = norm(a), v = norm(b), d = dot(u, v);
  if (d < -0.99999) { const p = Math.abs(u[0]) < 0.9 ? [1, 0, 0] : [0, 1, 0], c = norm(cross(u, p)); return [c[0], c[1], c[2], 0]; }
  const c = cross(u, v); return qnorm([c[0], c[1], c[2], 1 + d]);
}
export const wrap = (a) => a - TAU * Math.round(a / TAU);
