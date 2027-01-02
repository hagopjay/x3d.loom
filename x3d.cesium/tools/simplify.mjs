// A long-lived helper: one request per mesh part on stdin, one answer on stdout. Started by x3dcesium/lod.py.
//   request   u32 x 5 (vertices, indices, attribute floats per vertex, flags, 0), f64 x 1 (error, metres of the mesh's own frame),
//             f32 attribute weights, f32 positions, f32 attributes, u32 indices
//   answer    u32 count, u32 indices
import { MeshoptSimplifier as S } from 'meshoptimizer';
await S.ready;
let pending = Buffer.alloc(0);
const need = (b) => { const h = new Uint32Array(b.buffer.slice(b.byteOffset, b.byteOffset + 20)); return [h, 28 + 4 * h[2] + 12 * h[0] + 4 * h[2] * h[0] + 4 * h[1]]; };
for await (const chunk of process.stdin) {
  pending = Buffer.concat([pending, chunk]);
  while (pending.length >= 20) {
    const [[nv, ni, na, lock], size] = need(pending);
    if (pending.length < size) break;
    const b = pending.buffer.slice(pending.byteOffset, pending.byteOffset + size);
    pending = pending.subarray(size);
    const error = new DataView(b).getFloat64(20, true);
    let o = 28;
    const take = (T, n) => { const a = new T(b.slice(o, o + 4 * n)); o += 4 * n; return a; };
    const weights = Array.from(take(Float32Array, na)), pos = take(Float32Array, 3 * nv), attr = take(Float32Array, na * nv), idx = take(Uint32Array, ni);
    const flags = ['ErrorAbsolute', ...(lock ? ['LockBorder'] : [])];
    const [out] = na ? S.simplifyWithAttributes(idx, pos, 3, attr, na, weights, null, 0, error, flags) : S.simplify(idx, pos, 3, 0, error, flags);
    const head = new Uint32Array([out.length]);
    process.stdout.write(Buffer.concat([Buffer.from(head.buffer), Buffer.from(out.buffer, out.byteOffset, out.byteLength)]));
  }
}
