// Score src/interactivity.js against the self-checking KHR_interactivity test assets (needle-tools/glTF-Interactivity-Sample-
// Assets, Tests/Interactivity, CC-BY-4.0): every test names result variables and their expected values. Each test GLB runs
// with a virtual clock (onStart, then 60 Hz ticks for SECONDS, default 12) against an object model that is the glTF JSON itself
// (JSON Pointer get/set with the spec's default values). A subtest passes when its result variable equals the expected value
// (floats within 1e-4 relative); the graph's own HasPassed variable is reported beside it.
// usage: node tools/interactivity_conformance.js TESTS_DIR [OUT.json]
const fs = require('fs'), path = require('path'), X = require('../src/interactivity.js');
const NOTES = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'cases', 'interactivity-asset-notes.json'), 'utf8'));
const [dir, outFile] = process.argv.slice(2), SECONDS = +(process.env.SECONDS || 12);
const DEFAULTS = [[/^\/nodes\/\d+\/translation$/, [0, 0, 0]], [/^\/nodes\/\d+\/rotation$/, [0, 0, 0, 1]], [/^\/nodes\/\d+\/scale$/, [1, 1, 1]],
  [/^\/nodes\/\d+\/extensions\/KHR_node_visibility\/visible$/, true], [/^\/materials\/\d+\/pbrMetallicRoughness\/baseColorFactor$/, [1, 1, 1, 1]],
  [/^\/materials\/\d+\/pbrMetallicRoughness\/(metallicFactor|roughnessFactor)$/, 1], [/^\/materials\/\d+\/emissiveFactor$/, [0, 0, 0]], [/^\/materials\/\d+\/alphaCutoff$/, 0.5],
  [/^\/extensions\/KHR_interactivity\/activeCamera\/position$/, [0, 0, 0]], [/^\/extensions\/KHR_interactivity\/activeCamera\/rotation$/, [0, 0, 0, 1]]];
function glb(f) { const b = fs.readFileSync(f), jl = b.readUInt32LE(12); return JSON.parse(b.slice(20, 20 + jl).toString('utf8')); }
function model(g) {   // the glTF Asset Object Model over the JSON itself: JSON Pointer walk, .length on arrays, derived /nodes/i/parent, spec defaults
  const seg = (p) => p.split('/').slice(1).map((s) => s.replace(/~1/g, '/').replace(/~0/g, '~'));
  const walk = (p) => { let o = g; for (const k of seg(p)) { if (o === null || typeof o !== 'object' || !(k in o)) return { ok: false }; o = o[k]; } return { ok: true, v: o }; };
  const parentOf = (p) => p.slice(0, p.lastIndexOf('/'));
  const derived = (p) => { let m;
    if ((m = p.match(/^(.*)\.length$/))) { const r = walk(m[1]); if (r.ok && Array.isArray(r.v)) return { ok: true, v: r.v.length }; const w = m[1].match(/^\/nodes\/(\d+)\/weights$/); if (w && g.nodes[+w[1]] && g.nodes[+w[1]].mesh !== undefined) { const mw = (g.meshes[g.nodes[+w[1]].mesh] || {}).weights; if (mw) return { ok: true, v: mw.length }; } if (/\/(children|nodes|joints|primitives)$/.test(m[1]) && walk(parentOf(m[1])).ok) return { ok: true, v: 0 }; return { ok: false }; }
    if ((m = p.match(/^\/nodes\/(\d+)\/parent$/))) { if (!g.nodes[+m[1]]) return { ok: false }; const i = g.nodes.findIndex((n) => (n.children || []).includes(+m[1])); return i >= 0 ? { ok: true, v: i } : { ok: false }; }
    if ((m = p.match(/^\/nodes\/(\d+)\/weights\/(\d+)$/))) { const n = g.nodes[+m[1]]; if (!n) return { ok: false }; const w = n.weights || (n.mesh !== undefined && (g.meshes[n.mesh] || {}).weights); return w && +m[2] < w.length ? { ok: true, v: w[+m[2]] } : { ok: false }; }
    if ((m = p.match(/^\/nodes\/(\d+)\/(matrix|globalMatrix)$/))) { let i = +m[1]; if (!g.nodes[i]) return { ok: false }; let M = local(i); if (m[2] === 'globalMatrix') for (let q = parentIdx(i); q >= 0; q = parentIdx(q)) M = mul(local(q), M); return { ok: true, v: M }; }
    if (p === '/scene') return g.scene !== undefined ? { ok: true, v: g.scene } : (g.scenes && g.scenes.length ? { ok: true, v: 0 } : { ok: false });
    return null; };
  const parentIdx = (i) => g.nodes.findIndex((n) => (n.children || []).includes(i));
  const mul = (a, b) => { const o = new Array(16).fill(0); for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) for (let k = 0; k < 4; k++) o[c * 4 + r] += a[k * 4 + r] * b[c * 4 + k]; return o; };
  const local = (i) => { const n = g.nodes[i]; if (n.matrix) return n.matrix.slice(); const [tx, ty, tz] = n.translation || [0, 0, 0], [x, y, z, w] = n.rotation || [0, 0, 0, 1], [sx, sy, sz] = n.scale || [1, 1, 1];   // column-major, as the spec's matCompose
    return [sx * (1 - 2 * (y * y + z * z)), sx * 2 * (x * y + z * w), sx * 2 * (x * z - y * w), 0, sy * 2 * (x * y - z * w), sy * (1 - 2 * (x * x + z * z)), sy * 2 * (y * z + x * w), 0, sz * 2 * (x * z + y * w), sz * 2 * (y * z - x * w), sz * (1 - 2 * (x * x + y * y)), 0, tx, ty, tz, 1]; };
  const LIGHT = { color: [1, 1, 1], intensity: 1, range: Infinity, 'spot/innerConeAngle': 0, 'spot/outerConeAngle': Math.PI / 4 };
  const dflt = (p) => { for (const [re, v] of DEFAULTS) if (re.test(p)) return v; const m = p.match(/^\/extensions\/KHR_lights_punctual\/lights\/\d+\/(.*)$/); if (m && LIGHT[m[1]] !== undefined && walk(p.replace(/\/(color|intensity|range|spot\/innerConeAngle|spot\/outerConeAngle)$/, '')).ok) return LIGHT[m[1]]; return undefined; };
  const owner = (p) => { const m = p.match(/^\/(nodes|materials|meshes|cameras|animations|skins|scenes)\/(\d+)/); return m ? !!(g[m[1]] && g[m[1]][+m[2]]) : true; };
  let t = 0;
  return { clock: { advance: (dt) => { t += dt; } }, now: () => t, log() {},
    get(p, sig) { const d = derived(p); let r = d || walk(p); if (!r.ok) { if (!owner(p)) return undefined; const v = dflt(p); if (v === undefined) return undefined; r = { ok: true, v }; }
      const v = r.v; if (v === null || (typeof v === 'object' && !Array.isArray(v))) return undefined; return { t: sig, v: Array.isArray(v) ? v.slice() : sig === 'int' ? v | 0 : v }; },
    set(p, val) { if (derived(p)) return false; if (!owner(p)) return false;   // a stand-in object model: any property under an existing object may be written (an engine would check its schema)
      const ks = seg(p); let o = g; for (let i = 0; i < ks.length - 1; i++) { if (o[ks[i]] === undefined) o[ks[i]] = {}; o = o[ks[i]]; } o[ks[ks.length - 1]] = Array.isArray(val.v) ? val.v.slice() : val.v; return true; } };
}
const num = (x) => (x === 'Infinity' ? Infinity : x === '-Infinity' ? -Infinity : x === 'NaN' ? NaN : x);
const near = (a, b) => { a = num(a); b = num(b); if (typeof a === 'boolean' || typeof b === 'boolean') return a === b; if (Number.isNaN(a) && (b === null || Number.isNaN(b))) return true; if (a === b) return true; return Math.abs(a - b) <= 1e-4 * Math.max(1, Math.abs(b)); };
const tests = []; (function find(d) { for (const e of fs.readdirSync(d, { withFileTypes: true })) { const p = path.join(d, e.name); if (e.isDirectory()) find(p); else if (/test-Json/.test(d) && e.name.endsWith('.json')) tests.push(p); } })(dir);
const res = { tests: {}, totals: { subtests: 0, pass: 0, graphSaysPass: 0, rejected: 0, errors: 0 } };
for (const tj of tests.sort()) {
  const T = JSON.parse(fs.readFileSync(tj, 'utf8')), gf = path.join(path.dirname(path.dirname(tj)), 'glTF-Binary', T.glbFileName);
  const name = path.relative(dir, path.dirname(path.dirname(tj))); const row = res.tests[name] = { subtests: [], unsupported: [] };
  if (!fs.existsSync(gf)) { row.error = 'no glb'; continue; }
  const g = glb(gf), host = model(g); let rt;
  try { let seed = 12345; rt = X.Runtime(g, host, { random: () => { seed = (Math.imul(seed, 1103515245) + 12345) >>> 0; return seed / 4294967296; } }); } catch (e) { row.error = String(e).slice(0, 200); res.totals.errors++; continue; }
  row.unsupported = [...rt.unsupported];
  if (row.unsupported.length) res.totals.rejected++;
  try { rt.start(); for (let i = 0; i < SECONDS * 60; i++) { host.clock.advance(1 / 60); rt.tick(); } } catch (e) { row.error = String(e).slice(0, 200); res.totals.errors++; }
  for (const st of (T.tests || []).flatMap((x) => x.subTests || [])) {
    const v = rt.variable(st.resultVarId), exp = st.expectedResultValue, got = v ? (Array.isArray(v.v) ? v.v : [v.v]) : null;
    const rejected = /invalid graph/.test(row.error || '');   // an invalid graph MUST be rejected (spec): none of its subtests can pass, even ones that ran before the error
    const pass = !rejected && !!got && exp.length === got.length && exp.every((e, i) => near(got[i], e)), hp = rt.variable(st.successResultVarId);
    let cls = pass ? 'pass' : null;
    if (!pass) {
      const gr = g.extensions.KHR_interactivity.graphs[0], v0 = (gr.variables || [])[st.resultVarId], init = v0 && v0.value, decl = gr.declarations;
      const writes = gr.nodes.filter((n) => decl[n.declaration].op === 'variable/set' && ((n.configuration.variables || n.configuration.variable || {}).value || []).includes(st.resultVarId)).map((n) => (n.values || {})[String(st.resultVarId)] || (n.values || {}).value);
      const litEq = (w) => w && w.node === undefined && JSON.stringify(w.value) === JSON.stringify(init);
      if (init && got && near(got[0], init[0]) && writes.length && writes.every(litEq) && !near(exp[0], init[0])) cls = 'unreachable: the variable starts at ' + JSON.stringify(init) + ' and every write sets that same value, so ' + JSON.stringify(exp) + ' cannot occur';
      else if (/Monte Carlo/i.test(st.name) && hp && hp.v) cls = 'statistical: a sampled estimate; the graph\'s own tolerance check passes';
      else { const op = Object.keys(NOTES.spec).find((o) => name === o || name.endsWith('/' + o.split('/')[1]) || (T.tests || []).some((x) => (x.usedSchemas || []).includes(o) && name.includes(o.split('/')[1]))); if (op) cls = 'asset vs ratified spec (line ' + NOTES.spec[op].line + '): ' + NOTES.spec[op].why; }
      if (!cls) cls = 'runtime';
    }
    res.totals[cls === 'pass' ? 'pass_' : cls.split(':')[0].split(' (')[0]] = (res.totals[cls === 'pass' ? 'pass_' : cls.split(':')[0].split(' (')[0]] || 0) + 1;
    row.subtests.push({ name: st.name, pass, class: cls, got: got && got.map((x) => (typeof x === 'number' && !isFinite(x) ? String(x) : x)), expected: exp, graphSaysPass: hp ? !!hp.v : null });
    res.totals.subtests++; if (pass) res.totals.pass++; if (hp && hp.v) res.totals.graphSaysPass++;
  }
}
res.totals.tests = tests.length;
console.log(JSON.stringify(res.totals));
for (const [n, r] of Object.entries(res.tests)) { const p = r.subtests.filter((s) => s.pass).length; if (p < r.subtests.length || r.error || r.unsupported.length) { console.log(`  ${n}: ${p}/${r.subtests.length}${r.unsupported.length ? ' unsupported ' + r.unsupported.join(',') : ''}${r.error ? ' ERROR ' + r.error.slice(0, 120) : ''}`); for (const s2 of r.subtests) if (!s2.pass) console.log('      ' + s2.name.slice(0, 50) + ' -> ' + s2.class.slice(0, 110)); } }
if (outFile) fs.writeFileSync(outFile, JSON.stringify(res, null, 1));
