/* x3d.export KHR_interactivity runtime (the "compile tier" of the behaviour bridge): executes a glTF behaviour graph as the
   ratified specification describes it (KhronosGroup/glTF main da88a3b, extensions/2.0/Khronos/KHR_interactivity), against
   an object model the host provides. Plain ES2017 with no imports, so the same file runs in Node (scored against the
   self-checking KHR_interactivity test assets) and inside an X3D Script node (the host maps pointer/get|set to X3D fields).
     values: { t: type signature ('bool' 'int' 'float' 'float2' 'float3' 'float4' 'float2x2' 'float3x3' 'float4x4' 'custom'), v }
     host:   { get(pointer, sig) -> value | undefined, set(pointer, value, sig) -> bool, log(text), now() seconds,
               animation: { start(i, startTime, endTime, speed, done), stop(i), stopAt(i, t, done) } (optional) }
   What is not implemented is reported (`unsupported`), never guessed: an unknown operation rejects the graph as the spec says. */
(function (G) {
  const VEC = { float2: 2, float3: 3, float4: 4, float2x2: 4, float3x3: 9, float4x4: 16 };
  const zero = (t) => t === 'bool' ? false : t === 'int' ? 0 : t === 'float' ? NaN : VEC[t] ? new Array(VEC[t]).fill(NaN) : null;   // type-default values (spec: Custom Variable Types)
  const i32 = (x) => x | 0, f32 = Math.fround;
  const isNum = (t) => t === 'int' || t === 'float' || !!VEC[t];
  function lit(sig, value) {   // a literal from JSON: [x] for scalars, [x, y, ...] for vectors
    if (sig === 'bool') return { t: sig, v: !!value[0] };
    if (sig === 'int') return { t: sig, v: i32(value[0]) };
    if (sig === 'float') return { t: sig, v: value[0] === null ? NaN : +value[0] };
    if (VEC[sig]) return { t: sig, v: value.map((x) => (x === null ? NaN : +x)) };
    return { t: sig, v: value && value.length === 1 ? value[0] : value };
  }
  /* componentwise helpers for float, floatN, floatNxN; int and bool scalars separately */
  const map1 = (a, f) => ({ t: a.t, v: Array.isArray(a.v) ? a.v.map(f) : f(a.v) });
  const map2 = (a, b, f) => ({ t: a.t, v: Array.isArray(a.v) ? a.v.map((x, i) => f(x, b.v[i])) : f(a.v, b.v) });
  const map3 = (a, b, c, f) => ({ t: a.t, v: Array.isArray(a.v) ? a.v.map((x, i) => f(x, b.v[i], Array.isArray(c.v) ? c.v[i] : c.v)) : f(a.v, b.v, c.v) });
  const all2 = (a, b, f) => Array.isArray(a.v) ? a.v.every((x, i) => f(x, b.v[i])) : f(a.v, b.v);
  const B = (v) => ({ t: 'bool', v }), F = (v) => ({ t: 'float', v }), I = (v) => ({ t: 'int', v: i32(v) });
  const roundHalfAway = (x) => (x < 0 ? -Math.round(-x) : Math.round(x));
  const len = (v) => Math.hypot(...v), dot = (a, b) => a.reduce((s, x, i) => s + x * b[i], 0);
  // column-major N x N matrices
  const mmul = (a, b, n) => { const o = new Array(n * n).fill(0); for (let c = 0; c < n; c++) for (let r = 0; r < n; r++) { let s = 0; for (let k = 0; k < n; k++) s += a[k * n + r] * b[c * n + k]; o[c * n + r] = s; } return o; };
  const transpose = (a, n) => { const o = []; for (let c = 0; c < n; c++) for (let r = 0; r < n; r++) o[c * n + r] = a[r * n + c]; return o; };
  function det(a, n) { if (n === 2) return a[0] * a[3] - a[2] * a[1]; if (n === 3) return a[0] * (a[4] * a[8] - a[7] * a[5]) - a[3] * (a[1] * a[8] - a[7] * a[2]) + a[6] * (a[1] * a[5] - a[4] * a[2]);
    let d = 0; for (let c = 0; c < 4; c++) { const m = []; for (let cc = 0; cc < 4; cc++) if (cc !== c) for (let r = 1; r < 4; r++) m.push(a[cc * 4 + r]); d += (c % 2 ? -1 : 1) * a[c * 4] * det(m, 3); } return d; }
  function inverse(a, n) { const d = det(a, n); if (!d || !isFinite(d)) return null; const o = new Array(n * n);
    for (let c = 0; c < n; c++) for (let r = 0; r < n; r++) { const m = []; for (let cc = 0; cc < n; cc++) if (cc !== r) for (let rr = 0; rr < n; rr++) if (rr !== c) m.push(a[cc * n + rr]); o[c * n + r] = ((r + c) % 2 ? -1 : 1) * (n === 2 ? m[0] : det(m, n - 1)) / d; } return o; }
  const qmul = (a, b) => [a[3] * b[0] + a[0] * b[3] + a[1] * b[2] - a[2] * b[1], a[3] * b[1] - a[0] * b[2] + a[1] * b[3] + a[2] * b[0], a[3] * b[2] + a[0] * b[1] - a[1] * b[0] + a[2] * b[3], a[3] * b[3] - a[0] * b[0] - a[1] * b[1] - a[2] * b[2]];
  const cross3 = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const perp = (a) => { const o = Math.abs(a[0]) < 0.9 ? [1, 0, 0] : [0, 1, 0], c = cross3(a, o), l = len(c); return c.map((x) => x / l); };
  function quatFromMat3(m) {   // column-major 3x3 rotation -> unit quaternion (x, y, z, w)
    const m00 = m[0], m10 = m[1], m20 = m[2], m01 = m[3], m11 = m[4], m21 = m[5], m02 = m[6], m12 = m[7], m22 = m[8], tr = m00 + m11 + m22; let q;
    if (tr > 0) { const s = Math.sqrt(tr + 1) * 2; q = [(m21 - m12) / s, (m02 - m20) / s, (m10 - m01) / s, 0.25 * s]; }
    else if (m00 > m11 && m00 > m22) { const s = Math.sqrt(1 + m00 - m11 - m22) * 2; q = [0.25 * s, (m01 + m10) / s, (m02 + m20) / s, (m21 - m12) / s]; }
    else if (m11 > m22) { const s = Math.sqrt(1 + m11 - m00 - m22) * 2; q = [(m01 + m10) / s, 0.25 * s, (m12 + m21) / s, (m02 - m20) / s]; }
    else { const s = Math.sqrt(1 + m22 - m00 - m11) * 2; q = [(m02 + m20) / s, (m12 + m21) / s, 0.25 * s, (m10 - m01) / s]; }
    const n = len(q); return q.map((x) => x / n); }
  function slerp(a, b, t) { let d = dot(a, b); /* no hemisphere flip: the spec's quatSlerp takes the inputs as given */ if (d > 0.9995) { const v = a.map((x, i) => x + (b[i] - x) * t), n = len(v); return v.map((x) => x / n); }
    const th = Math.acos(Math.max(-1, Math.min(1, d))), s = Math.sin(th); return a.map((x, i) => (Math.sin((1 - t) * th) * x + Math.sin(t * th) * b[i]) / s); }

  /* pure operations: (inputs by socket id, node, ctx) -> { socket: value } */
  const M = {
    'math/E': () => ({ value: F(Math.E) }), 'math/Pi': () => ({ value: F(Math.PI) }), 'math/Tau': () => ({ value: F(2 * Math.PI) }),
    'math/Inf': () => ({ value: F(Infinity) }), 'math/NaN': () => ({ value: F(NaN) }),
    'math/abs': ({ a }) => ({ value: a.t === 'int' ? I(Math.abs(a.v) | 0) : map1(a, Math.abs) }),
    'math/sign': ({ a }) => ({ value: a.t === 'int' ? I(Math.sign(a.v)) : map1(a, (x) => (isNaN(x) ? NaN : x > 0 ? 1 : x < 0 ? -1 : x)) }),
    'math/trunc': ({ a }) => ({ value: map1(a, Math.trunc) }), 'math/floor': ({ a }) => ({ value: map1(a, Math.floor) }), 'math/ceil': ({ a }) => ({ value: map1(a, Math.ceil) }),
    'math/round': ({ a }) => ({ value: map1(a, roundHalfAway) }), 'math/fract': ({ a }) => ({ value: map1(a, (x) => x - Math.floor(x)) }),
    'math/neg': ({ a }) => ({ value: a.t === 'int' ? I(-a.v) : map1(a, (x) => -x) }),
    'math/add': ({ a, b }) => ({ value: a.t === 'int' ? I(a.v + b.v) : map2(a, b, (x, y) => x + y) }),
    'math/sub': ({ a, b }) => ({ value: a.t === 'int' ? I(a.v - b.v) : map2(a, b, (x, y) => x - y) }),
    'math/mul': ({ a, b }) => ({ value: a.t === 'int' ? I(Math.imul(a.v, b.v)) : map2(a, b, (x, y) => x * y) }),
    'math/div': ({ a, b }) => ({ value: a.t === 'int' ? I(b.v === 0 ? 0 : Math.trunc(a.v / b.v)) : map2(a, b, (x, y) => x / y) }),
    'math/rem': ({ a, b }) => ({ value: a.t === 'int' ? I(b.v === 0 ? 0 : a.v % b.v) : map2(a, b, (x, y) => x % y) }),
    'math/min': ({ a, b }) => ({ value: a.t === 'int' ? I(Math.min(a.v, b.v)) : map2(a, b, (x, y) => (isNaN(x) || isNaN(y) ? NaN : Math.min(x, y))) }),
    'math/max': ({ a, b }) => ({ value: a.t === 'int' ? I(Math.max(a.v, b.v)) : map2(a, b, (x, y) => (isNaN(x) || isNaN(y) ? NaN : Math.max(x, y))) }),
    'math/clamp': ({ a, b, c }) => ({ value: a.t === 'int' ? I(Math.min(Math.max(a.v, Math.min(b.v, c.v)), Math.max(b.v, c.v))) : map3(a, b, c, (x, y, z) => Math.min(Math.max(x, Math.min(y, z)), Math.max(y, z))) }),
    'math/saturate': ({ a }) => ({ value: map1(a, (x) => Math.min(Math.max(x, 0), 1)) }),
    'math/mix': ({ a, b, c }) => ({ value: map3(a, b, c, (x, y, t) => (1 - t) * x + t * y) }),
    'math/eq': ({ a, b }) => ({ value: B(all2(a, b, (x, y) => x === y)) }),
    'math/lt': ({ a, b }) => ({ value: B(a.v < b.v) }), 'math/le': ({ a, b }) => ({ value: B(a.v <= b.v) }),
    'math/gt': ({ a, b }) => ({ value: B(a.v > b.v) }), 'math/ge': ({ a, b }) => ({ value: B(a.v >= b.v) }),
    'math/isNaN': ({ a }) => ({ value: B(isNaN(a.v)) }), 'math/isInf': ({ a }) => ({ value: B(a.v === Infinity || a.v === -Infinity) }),
    'math/select': ({ condition, a, b }) => ({ value: condition.v ? a : b }),
    'math/rad': ({ a }) => ({ value: map1(a, (x) => x * Math.PI / 180) }), 'math/deg': ({ a }) => ({ value: map1(a, (x) => x * 180 / Math.PI) }),
    'math/sin': ({ a }) => ({ value: map1(a, Math.sin) }), 'math/cos': ({ a }) => ({ value: map1(a, Math.cos) }), 'math/tan': ({ a }) => ({ value: map1(a, Math.tan) }),
    'math/asin': ({ a }) => ({ value: map1(a, Math.asin) }), 'math/acos': ({ a }) => ({ value: map1(a, Math.acos) }), 'math/atan': ({ a }) => ({ value: map1(a, Math.atan) }),
    'math/atan2': ({ a, b }) => ({ value: map2(a, b, Math.atan2) }),
    'math/exp': ({ a }) => ({ value: map1(a, Math.exp) }), 'math/log': ({ a }) => ({ value: map1(a, Math.log) }), 'math/log2': ({ a }) => ({ value: map1(a, Math.log2) }), 'math/log10': ({ a }) => ({ value: map1(a, Math.log10) }),
    'math/sinh': ({ a }) => ({ value: map1(a, Math.sinh) }), 'math/cosh': ({ a }) => ({ value: map1(a, Math.cosh) }), 'math/tanh': ({ a }) => ({ value: map1(a, Math.tanh) }),
    'math/asinh': ({ a }) => ({ value: map1(a, Math.asinh) }), 'math/acosh': ({ a }) => ({ value: map1(a, Math.acosh) }), 'math/atanh': ({ a }) => ({ value: map1(a, Math.atanh) }),
    'math/sqrt': ({ a }) => ({ value: map1(a, Math.sqrt) }), 'math/cbrt': ({ a }) => ({ value: map1(a, Math.cbrt) }), 'math/pow': ({ a, b }) => ({ value: map2(a, b, Math.pow) }),
    'math/smoothStep': ({ a, b, c }) => ({ value: map3(c, a, b, (x, e0, e1) => { const t = Math.min(Math.max((x - e0) / (e1 - e0), 0), 1); return t * t * (3 - 2 * t); }) }),
    'math/length': ({ a }) => ({ value: F(len(a.v)) }), 'math/dot': ({ a, b }) => ({ value: F(dot(a.v, b.v)) }),
    'math/normalize': ({ a }) => { const l = len(a.v); return { value: { t: a.t, v: l > 0 && isFinite(l) ? a.v.map((x) => x / l) : a.v.map(() => NaN) }, isValid: B(l > 0 && isFinite(l)) }; },
    'math/cross': ({ a, b }) => ({ value: { t: 'float3', v: [a.v[1] * b.v[2] - a.v[2] * b.v[1], a.v[2] * b.v[0] - a.v[0] * b.v[2], a.v[0] * b.v[1] - a.v[1] * b.v[0]] } }),
    'math/rotate2D': ({ a, angle }) => { const c = Math.cos(angle.v), s = Math.sin(angle.v); return { value: { t: 'float2', v: [a.v[0] * c - a.v[1] * s, a.v[0] * s + a.v[1] * c] } }; },
    'math/rotate3D': ({ a, rotation }) => { const q = rotation.v, p = [...a.v, 0], r = qmul(qmul(q, p), [-q[0], -q[1], -q[2], q[3]]); return { value: { t: 'float3', v: r.slice(0, 3) } }; },
    'math/transform': ({ a, b }) => { const n = VEC[a.t], o = new Array(n).fill(0); for (let r = 0; r < n; r++) for (let k = 0; k < n; k++) o[r] += b.v[k * n + r] * a.v[k]; return { value: { t: a.t, v: o } }; },
    'math/transpose': ({ a }) => { const n = Math.sqrt(VEC[a.t]); return { value: { t: a.t, v: transpose(a.v, n) } }; },
    'math/determinant': ({ a }) => ({ value: F(det(a.v, Math.sqrt(VEC[a.t]))) }),
    'math/inverse': ({ a }) => { const n = Math.sqrt(VEC[a.t]), r = inverse(a.v, n); return { value: { t: a.t, v: r || a.v.map(() => 0) }, isValid: B(!!r) }; },
    'math/matMul': ({ a, b }) => ({ value: { t: a.t, v: mmul(a.v, b.v, Math.sqrt(VEC[a.t])) } }),
    'math/matCompose': ({ translation: T, rotation: R, scale: S }) => { const [x, y, z, w] = R.v, [sx, sy, sz] = S.v, [tx, ty, tz] = T.v;
      return { value: { t: 'float4x4', v: [sx * (1 - 2 * (y * y + z * z)), sx * 2 * (x * y + z * w), sx * 2 * (x * z - y * w), 0, sy * 2 * (x * y - z * w), sy * (1 - 2 * (x * x + z * z)), sy * 2 * (y * z + x * w), 0, sz * 2 * (x * z + y * w), sz * 2 * (y * z - x * w), sz * (1 - 2 * (x * x + y * y)), 0, tx, ty, tz, 1] } }; },
    'math/matDecompose': ({ a }) => { const m = a.v, sx = Math.hypot(m[0], m[1], m[2]), sy = Math.hypot(m[4], m[5], m[6]), sz = Math.hypot(m[8], m[9], m[10]), tr = { t: 'float3', v: [m[12], m[13], m[14]] };
      if (![sx, sy, sz].every((x) => x > 0 && isFinite(x))) return { translation: tr, rotation: { t: 'float4', v: [0, 0, 0, 1] }, scale: { t: 'float3', v: [sx, sy, sz] } };
      const b = [m[0] / sx, m[1] / sx, m[2] / sx, m[4] / sy, m[5] / sy, m[6] / sy, m[8] / sz, m[9] / sz, m[10] / sz], d = det(b, 3), sgn = d < 0 ? -1 : 1;
      const c = b.map((x) => x * sgn); return { translation: tr, rotation: { t: 'float4', v: quatFromMat3(c) }, scale: { t: 'float3', v: [sx * sgn, sy * sgn, sz * sgn] } }; },
    'math/quatFromDirections': ({ a, b }) => { const c = dot(a.v, b.v); if (c > 1 - 1e-7) return { value: { t: 'float4', v: [0, 0, 0, 1] } }; if (c < -1 + 1e-7) { const p = perp(a.v); return { value: { t: 'float4', v: [...p, 0] } }; }
      const r = cross3(a.v, b.v), l = len(r), h = Math.sqrt(0.5 - 0.5 * c); return { value: { t: 'float4', v: [r[0] / l * h, r[1] / l * h, r[2] / l * h, Math.sqrt(0.5 + 0.5 * c)] } }; },
    'math/quatFromUpForward': ({ up, forward }) => { const y = up.v, r = forward.v; let s = cross3(y, r); const l = len(s); s = l < 1e-7 ? perp(r) : s.map((x) => x / l); const t = cross3(r, s);
      return { value: { t: 'float4', v: quatFromMat3([s[0], s[1], s[2], t[0], t[1], t[2], r[0], r[1], r[2]]) } }; },
    'math/quatConjugate': ({ a }) => ({ value: { t: 'float4', v: [-a.v[0], -a.v[1], -a.v[2], a.v[3]] } }),
    'math/quatMul': ({ a, b }) => ({ value: { t: 'float4', v: qmul(a.v, b.v) } }),
    'math/quatAngleBetween': ({ a, b }) => ({ value: F(2 * Math.acos(Math.min(1, Math.abs(dot(a.v, b.v))))) }),
    'math/quatFromAxisAngle': ({ axis, angle }) => { const s = Math.sin(angle.v / 2); return { value: { t: 'float4', v: [axis.v[0] * s, axis.v[1] * s, axis.v[2] * s, Math.cos(angle.v / 2)] } }; },
    'math/quatToAxisAngle': ({ a }) => { const w = Math.min(1, Math.max(-1, a.v[3])), ang = 2 * Math.acos(w), s = Math.sqrt(1 - w * w); return { axis: { t: 'float3', v: s < 1e-9 ? [1, 0, 0] : [a.v[0] / s, a.v[1] / s, a.v[2] / s] }, angle: F(ang) }; },
    'math/quatSlerp': ({ a, b, c }) => ({ value: { t: 'float4', v: slerp(a.v, b.v, c.v) } }),
    'math/slerp': ({ a, b, c }) => ({ value: { t: a.t, v: slerp(a.v, b.v, c.v) } }),
    'math/combine2': (x) => ({ value: { t: 'float2', v: [x.a.v, x.b.v] } }), 'math/combine3': (x) => ({ value: { t: 'float3', v: [x.a.v, x.b.v, x.c.v] } }),
    'math/combine4': (x) => ({ value: { t: 'float4', v: [x.a.v, x.b.v, x.c.v, x.d.v] } }),
    'math/combine2x2': (x) => ({ value: { t: 'float2x2', v: 'abcd'.split('').map((k) => x[k].v) } }),
    'math/combine3x3': (x) => ({ value: { t: 'float3x3', v: 'abcdefghi'.split('').map((k) => x[k].v) } }),
    'math/combine4x4': (x) => ({ value: { t: 'float4x4', v: 'abcdefghijklmnop'.split('').map((k) => x[k].v) } }),
    'math/extract2': ({ a }) => ({ 0: F(a.v[0]), 1: F(a.v[1]) }), 'math/extract3': ({ a }) => ({ 0: F(a.v[0]), 1: F(a.v[1]), 2: F(a.v[2]) }),
    'math/extract4': ({ a }) => ({ 0: F(a.v[0]), 1: F(a.v[1]), 2: F(a.v[2]), 3: F(a.v[3]) }),
    'math/extract2x2': ({ a }) => Object.fromEntries(a.v.map((x, i) => [i, F(x)])), 'math/extract3x3': ({ a }) => Object.fromEntries(a.v.map((x, i) => [i, F(x)])), 'math/extract4x4': ({ a }) => Object.fromEntries(a.v.map((x, i) => [i, F(x)])),
    'math/not': ({ a }) => ({ value: a.t === 'bool' ? B(!a.v) : I(~a.v) }),
    'math/and': ({ a, b }) => ({ value: a.t === 'bool' ? B(a.v && b.v) : I(a.v & b.v) }), 'math/or': ({ a, b }) => ({ value: a.t === 'bool' ? B(a.v || b.v) : I(a.v | b.v) }),
    'math/xor': ({ a, b }) => ({ value: a.t === 'bool' ? B(a.v !== b.v) : I(a.v ^ b.v) }),
    'math/asr': ({ a, b }) => ({ value: I(a.v >> (b.v & 31)) }), 'math/lsl': ({ a, b }) => ({ value: I(a.v << (b.v & 31)) }),
    'math/clz': ({ a }) => ({ value: I(Math.clz32(a.v)) }), 'math/ctz': ({ a }) => ({ value: I(a.v === 0 ? 32 : 31 - Math.clz32(a.v & -a.v)) }),
    'math/popcnt': ({ a }) => { let x = a.v >>> 0, c = 0; while (x) { c += x & 1; x >>>= 1; } return { value: I(c) }; },
    'math/random': (x, n, ctx) => ({ value: F(ctx.randomFor(n)) }),   // the same value until another flow activation (spec), then a new one
    'type/boolToInt': ({ a }) => ({ value: I(a.v ? 1 : 0) }), 'type/boolToFloat': ({ a }) => ({ value: F(a.v ? 1 : 0) }),
    'type/intToBool': ({ a }) => ({ value: B(a.v !== 0) }), 'type/intToFloat': ({ a }) => ({ value: F(a.v) }),
    'type/floatToBool': ({ a }) => ({ value: B(!(a.v === 0 || isNaN(a.v))) }), 'type/floatToInt': ({ a }) => ({ value: I(isFinite(a.v) ? Math.trunc(a.v) : 0) }),
  };

  /* the runtime for one graph */
  function Runtime(gltf, host, opts) {
    const ix = gltf.extensions.KHR_interactivity, gr = ix.graphs[ix.graph || 0], decl = gr.declarations, types = (gr.types || []).map((t) => t.signature);
    const vars = (gr.variables || []).map((v) => (v.value !== undefined ? lit(types[v.type], v.value) : { t: types[v.type], v: zero(types[v.type]) }));
    const nodes = gr.nodes, st = nodes.map(() => ({})), outs = nodes.map(() => ({})), unsupported = new Set(), logs = [];
    const rnd = (opts && opts.random) || Math.random, rcache = new Map(); let epoch = 0;
    const ctx = { random: rnd, randomFor: (n) => { const c = rcache.get(n); if (c && c.e === epoch) return c.v; const v = rnd(); rcache.set(n, { e: epoch, v }); return v; } };
    const op = (n) => decl[n.declaration].op;
    let queue = [], depth = 0, budget = (opts && opts.budget) || 1e6;
    /* evaluate an input value socket of node k */
    function input(k, s, want) {
      const n = nodes[k], v = n.values && n.values[s];
      if (!v) return want ? { t: want, v: zero(want) } : undefined;
      if (v.node !== undefined) { const r = output(v.node, v.socket || 'value'); if (r === undefined) throw new Error('invalid graph: node ' + v.node + ' (' + op(nodes[v.node]) + ') has no output value socket "' + (v.socket || 'value') + '"'); return r; }
      return lit(types[v.type], v.value);
    }
    function inputs(k) { const n = nodes[k], o = {}; for (const s of Object.keys(n.values || {})) o[s] = input(k, s); return o; }
    function output(k, s) {   // a value output: pure nodes recompute, flow nodes report their last output
      const n = nodes[k], o = op(n);
      if (M[o]) { const r = M[o](inputs(k), n, ctx); return r[s]; }
      if (PURE[o]) { const r = PURE[o](k, n); return r[s]; }
      return outs[k][s] !== undefined ? outs[k][s] : (FLOW[o] && FLOW[o].init ? FLOW[o].init(k, n)[s] : undefined);
    }
    function fire(k, s) { const f = nodes[k].flows && nodes[k].flows[s]; if (f) activate(f.node, f.socket || 'in'); }
    function activate(k, s) { epoch++; if (--budget < 0) throw new Error('KHR_interactivity: execution budget exceeded'); depth++; try { const o = op(nodes[k]); if (FLOW[o]) FLOW[o].run(k, s, nodes[k]); } finally { depth--; } }
    const cfg = (n, key) => n.configuration && n.configuration[key] && n.configuration[key].value;
    const flowIds = (n) => Object.keys(n.flows || {}).sort();   // Socket Order: UTF-16 code unit order (JS string compare)
    const PURE = {
      'variable/get': (k, n) => { const vs = cfg(n, 'variables') || [cfg(n, 'variable') && cfg(n, 'variable')[0]]; const o = {}; vs.forEach((vi) => { o[String(vi)] = vars[vi]; }); if (vs.length === 1) o.value = vars[vs[0]]; return o; },
      'pointer/get': (k, n) => { const p = pointer(k, n); const t = types[(cfg(n, 'type') || [0])[0]]; const v = p === null ? undefined : host.get(p, t); return { value: v === undefined ? { t, v: zero(t) } : v, isValid: B(v !== undefined) }; },
      'math/switch': (k, n) => { const sel = input(k, 'selection'), cs = cfg(n, 'cases') || []; return { value: cs.includes(sel.v) ? input(k, String(sel.v)) : input(k, 'default') }; },
    };
    function pointer(k, n) {   // a JSON Pointer template with {param} segments from int inputs
      let p = (cfg(n, 'pointer') || [''])[0], bad = false;
      p = p.replace(/\{([^}]+)\}/g, (m, name) => { const v = input(k, name); if (!v || v.v < 0) { bad = true; return '0'; } return String(v.v); });
      return bad ? null : p;
    }
    const FLOW = {
      'event/onStart': { run: (k) => fire(k, 'out') },
      'event/onTick': { run: (k) => fire(k, 'out'), init: () => ({ timeSinceStart: F(NaN), timeSinceLastTick: F(NaN) }) },
      'event/onSelect': { run: (k) => fire(k, 'out') }, 'event/onHoverIn': { run: (k) => fire(k, 'out') }, 'event/onHoverOut': { run: (k) => fire(k, 'out') },
      'event/receive': { run: (k) => fire(k, 'out'), init: (k, n) => { const def = ((gr.events || [])[(cfg(n, 'event') || [0])[0]] || {}).values || {}, o = {}; for (const [id, d] of Object.entries(def)) o[id] = d.value !== undefined ? lit(types[d.type], d.value) : { t: types[d.type], v: zero(types[d.type]) }; return o; } },
      'event/send': { run: (k, s, n) => { const e = (cfg(n, 'event') || [0])[0], def = ((gr.events || [])[e] || {}).values || {}, vals = {};
        for (const [id, d] of Object.entries(def)) vals[id] = (n.values || {})[id] ? input(k, id, types[d.type]) : (d.value !== undefined ? lit(types[d.type], d.value) : { t: types[d.type], v: zero(types[d.type]) });
        queue.push(() => { for (const [j, m] of nodes.entries()) if (op(m) === 'event/receive' && (cfg(m, 'event') || [0])[0] === e) { outs[j] = Object.assign({}, vals); activate(j, 'in'); } }); fire(k, 'out'); } },
      'flow/sequence': { run: (k, s, n) => { for (const id of flowIds(n)) fire(k, id); } },
      'flow/branch': { run: (k) => fire(k, input(k, 'condition', 'bool').v ? 'true' : 'false') },
      'flow/switch': { run: (k, s, n) => { const sel = input(k, 'selection', 'int').v, cs = (cfg(n, 'cases') || []); fire(k, cs.includes(sel) ? String(sel) : 'default'); } },
      'flow/while': { run: (k) => { while (input(k, 'condition', 'bool').v) fire(k, 'loopBody'); fire(k, 'completed'); } },
      'flow/for': { init: (k, n) => ({ index: I((cfg(n, 'initialIndex') || [0])[0]) }),
        run: (k) => { const a = input(k, 'startIndex', 'int').v, b = input(k, 'endIndex', 'int').v; for (let i = a; i < b; i++) { outs[k].index = I(i); fire(k, 'loopBody'); } outs[k].index = I(Math.max(a, b)); fire(k, 'completed'); } },
      'flow/doN': { init: () => ({ currentCount: I(0) }), run: (k, s) => { const c = st[k].c || 0; if (s === 'reset') { st[k].c = 0; outs[k].currentCount = I(0); return; } if (c < input(k, 'n', 'int').v) { st[k].c = c + 1; outs[k].currentCount = I(c + 1); fire(k, 'out'); } } },
      'flow/multiGate': { init: () => ({ lastIndex: I(-1) }), run: (k, s, n) => {
        const ids = flowIds(n), R = !!(cfg(n, 'isRandom') || [false])[0], L = !!(cfg(n, 'isLoop') || [false])[0];
        if (s === 'reset') { st[k].used = []; outs[k].lastIndex = I(-1); return; }
        let used = st[k].used || (st[k].used = []); if (used.length >= ids.length) { if (!L) return; used = st[k].used = []; }
        const free = ids.map((_, i) => i).filter((i) => !used.includes(i)), i = R ? free[Math.floor(rnd() * free.length)] : free[0];
        used.push(i); outs[k].lastIndex = I(i); fire(k, ids[i]); } },
      'flow/waitAll': { init: (k, n) => ({ remainingInputs: I((cfg(n, 'inputFlows') || [0])[0]) }), run: (k, s, n) => {
        const N = (cfg(n, 'inputFlows') || [0])[0]; if (s === 'reset') { st[k].got = new Set(); outs[k].remainingInputs = I(N); return; }
        const got = st[k].got || (st[k].got = new Set()); got.add(s); outs[k].remainingInputs = I(N - got.size); if (got.size >= N) fire(k, 'completed'); else fire(k, 'out'); } },   // stays at 0 until reset (spec)
      'flow/setDelay': { init: () => ({ lastDelayIndex: I(-1) }), run: (k, s, n) => {
        if (s === 'cancel') { st[k].d = []; return; }
        const d = input(k, 'duration', 'float').v; if (!(d >= 0) || !isFinite(d)) { fire(k, 'err'); return; }
        const id = (Runtime.delayId = (Runtime.delayId || 0) + 1); (st[k].d || (st[k].d = [])).push({ id, at: host.now() + d }); outs[k].lastDelayIndex = I(id); outs[k].lastDelay = { t: 'int', v: id }; fire(k, 'out'); } },
      'flow/cancelDelay': { run: (k) => { const id = input(k, 'delayIndex', 'int').v; for (const s2 of st) if (s2.d) s2.d = s2.d.filter((x) => x.id !== id); fire(k, 'out'); } },
      'flow/throttle': { init: () => ({ lastRemainingTime: F(NaN) }), run: (k, s) => {
        if (s === 'reset') { st[k].ts = undefined; outs[k].lastRemainingTime = F(NaN); return; }
        const d = input(k, 'duration', 'float').v; if (!(d >= 0) || !isFinite(d)) { fire(k, 'err'); return; }
        const now = host.now(); if (st[k].ts !== undefined) { const rem = st[k].ts + d - now; if (rem > 0) { outs[k].lastRemainingTime = F(rem); return; } }
        st[k].ts = now; outs[k].lastRemainingTime = F(0); fire(k, 'out'); } },
      'variable/set': { run: (k, s, n) => { const vs = cfg(n, 'variables') || [cfg(n, 'variable') && cfg(n, 'variable')[0]]; const vals = vs.map((vi) => input(k, vs.length === 1 && !(n.values || {})[String(vi)] ? 'value' : String(vi), vars[vi].t)); vs.forEach((vi, j) => { vars[vi] = { t: vars[vi].t, v: vals[j].v }; }); fire(k, 'out'); } },
      'variable/interpolate': { run: (k, s, n) => {
        const vi = (cfg(n, 'variable') || [-1])[0], slerpOn = !!(cfg(n, 'useSlerp') || [false])[0], target = input(k, 'value', vars[vi].t), d = input(k, 'duration', 'float').v, p1 = input(k, 'p1', 'float2').v, p2 = input(k, 'p2', 'float2').v;
        if (!(d >= 0) || !isFinite(d) || [p1[0], p2[0]].some((x) => !(x >= 0 && x <= 1)) || [...p1, ...p2].some((x) => !isFinite(x))) { fire(k, 'err'); return; }
        const from = vars[vi].v, t0 = host.now(); interps.set(vi, { k, from: Array.isArray(from) ? from.slice() : from, to: target.v, d, p1, p2, t0, slerp: slerpOn }); fire(k, 'out');
        if (d === 0) { vars[vi] = { t: vars[vi].t, v: target.v }; interps.delete(vi); queue.push(() => fire(k, 'done')); } } },
      'pointer/set': { run: (k, s, n) => { const p = pointer(k, n), t = types[(cfg(n, 'type') || [0])[0]]; if (p !== null && host.set(p, input(k, 'value', t), t)) fire(k, 'out'); else fire(k, 'err'); } },
      'debug/log': { run: (k, s, n) => { const msg = String((cfg(n, 'message') || [''])[0]).replace(/\{([^}]+)\}/g, (m, name) => { const v = input(k, name); return v ? JSON.stringify(v.v) : m; }); logs.push(msg); host.log && host.log(msg); fire(k, 'out'); } },
      'animation/start': { run: (k) => { const a = host.animation; if (!a) { unsupported.add('animation/start (no host animation)'); fire(k, 'err'); return; } const ai = input(k, 'animation'); const ok = a.start(+String(ai.v).split('/').pop(), input(k, 'startTime', 'float').v, input(k, 'endTime', 'float').v, input(k, 'speed', 'float').v, () => queue.push(() => fire(k, 'done'))); fire(k, ok === false ? 'err' : 'out'); } },
      'animation/stop': { run: (k) => { const a = host.animation; if (a) a.stop(+String(input(k, 'animation').v).split('/').pop()); fire(k, 'out'); } },
      'animation/stopAt': { run: (k) => { const a = host.animation; if (a) a.stopAt(+String(input(k, 'animation').v).split('/').pop(), input(k, 'stopTime', 'float').v, () => queue.push(() => fire(k, 'done'))); fire(k, 'out'); } },
    };
    for (const n of nodes) { const o = op(n); if (!M[o] && !FLOW[o] && !PURE[o]) unsupported.add(o); }
    const interps = new Map();
    function bezierEase(p1, p2, x) {   // cubic Bezier (0,0) p1 p2 (1,1): y at the parameter where the curve's x equals x
      const bx = (u) => 3 * (1 - u) * (1 - u) * u * p1[0] + 3 * (1 - u) * u * u * p2[0] + u * u * u, by = (u) => 3 * (1 - u) * (1 - u) * u * p1[1] + 3 * (1 - u) * u * u * p2[1] + u * u * u;
      let lo = 0, hi = 1; for (let i = 0; i < 40; i++) { const m = (lo + hi) / 2; if (bx(m) < x) lo = m; else hi = m; } return by((lo + hi) / 2); }
    function stepInterps(now) { for (const [vi, it] of [...interps]) { const u = it.d > 0 ? Math.min(1, (now - it.t0) / it.d) : 1, e = bezierEase(it.p1, it.p2, u);
      const v = Array.isArray(it.from) ? (it.slerp ? slerp(it.from, it.to, e) : it.from.map((x, i) => x + (it.to[i] - x) * e)) : it.from + (it.to - it.from) * e;
      vars[vi] = { t: vars[vi].t, v: u >= 1 ? it.to : v }; if (u >= 1) { interps.delete(vi); queue.push(() => fire(it.k, 'done')); } } }
    let t0 = null, last = null;
    const api = {
      unsupported, logs, vars,
      start() { t0 = host.now(); last = t0; nodes.forEach((n, k) => { if (op(n) === 'event/onStart') activate(k, 'in'); }); api.drain(); },
      tick() { const now = host.now(); stepInterps(now);
        for (const [k, s] of st.entries()) if (s.d && s.d.length) { const due = s.d.filter((x) => x.at <= now); s.d = s.d.filter((x) => x.at > now); for (const x of due) queue.push(() => fire(k, 'done')); }
        nodes.forEach((n, k) => { if (op(n) === 'event/onTick') { outs[k].timeSinceStart = F(now - t0); outs[k].timeSinceLastTick = F(now - last); activate(k, 'in'); } });
        last = now; api.drain(); },
      drain() { let guard = 0; while (queue.length && guard++ < 1e5) queue.shift()(); },
      select(nodeIndex) { nodes.forEach((n, k) => { if (op(n) === 'event/onSelect') { const ni = (cfg(n, 'nodeIndex') || [-1])[0]; if (ni === -1 || ni === nodeIndex) { outs[k].selectedNodeIndex = I(nodeIndex); activate(k, 'in'); } } }); api.drain(); },
      variable: (i) => vars[i],
    };
    return api;
  }
  const API = { Runtime, ops: Object.keys(M) };
  if (typeof module !== 'undefined' && module.exports) module.exports = API; else G.X3DInteractivity = API;
})(typeof window !== 'undefined' ? window : globalThis);
