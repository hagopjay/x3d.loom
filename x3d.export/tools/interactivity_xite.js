// The compile tier inside an X3D browser: each self-checking KHR_interactivity test graph is wrapped in an X3D Script node
// (ECMAScript, the unchanged src/interactivity.js plus the graph JSON) and run by X_ITE 16.6.0 in headless Chromium.
// The Script's initialize() runs the graph with a virtual clock (onStart, then 60 Hz ticks for SECONDS) against the glTF
// JSON object model and writes the result variables to an outputOnly SFString field, which the page reads through SAI.
// Scoring and classification are the same as tools/interactivity_conformance.js (same expected values, same notes).
// usage: CHROME=... node tools/interactivity_xite.js TESTS_DIR OUT.json
const fs = require('fs'), path = require('path'), http = require('http');
const HERE = path.resolve(__dirname, '..'), BRIDGE = path.join(HERE, '..', 'x3d.threejs', 'bridge');
const { chromium } = require(path.join(BRIDGE, 'node_modules', 'playwright')), XITE = path.join(BRIDGE, 'node_modules', 'x_ite', 'dist');
const [dir, outFile] = process.argv.slice(2), SECONDS = +(process.env.SECONDS || 12);
const RUNTIME = fs.readFileSync(path.join(HERE, 'src', 'interactivity.js'), 'utf8');
const HOST = fs.readFileSync(path.join(__dirname, 'interactivity_conformance.js'), 'utf8').match(/const DEFAULTS = [\s\S]*?\]\];/)[0] + '\n' +
  fs.readFileSync(path.join(__dirname, 'interactivity_conformance.js'), 'utf8').match(/function model\(g\) \{[\s\S]*?\n\}/)[0];   // the same stand-in object model
function x3d(gltfJson) {
  const body = RUNTIME + '\n' + HOST + '\nvar GLTF = ' + gltfJson + ';\n' +
    'function initialize() { var host = model(GLTF), seed = 12345, rt; try { rt = X3DInteractivity.Runtime(GLTF, host, { random: function () { seed = (Math.imul(seed, 1103515245) + 12345) >>> 0; return seed / 4294967296; } }); rt.start();\n' +
    '  for (var i = 0; i < ' + SECONDS * 60 + '; i++) { host.clock.advance(1 / 60); rt.tick(); }\n' +
    '  result = JSON.stringify({ vars: rt.vars.map(function (v) { return v && (Array.isArray(v.v) ? v.v.map(function (x) { return typeof x === "number" && !isFinite(x) ? String(x) : x; }) : (typeof v.v === "number" && !isFinite(v.v) ? String(v.v) : v.v)); }), unsupported: Array.from(rt.unsupported) }); }\n' +
    '  catch (e) { result = JSON.stringify({ error: String(e) }); } }';
  return '<?xml version="1.0" encoding="UTF-8"?>\n<X3D profile="Full" version="4.0"><Scene><Script DEF="KI" directOutput="true"><field accessType="outputOnly" name="result" type="SFString"/><![CDATA[ecmascript:\n' + body.replace(/\]\]>/g, ']]]]><![CDATA[>') + '\n]]></Script></Scene></X3D>';
}
const page = `<!doctype html><meta charset=utf-8><x3d-canvas id=c style="width:64px;height:64px" notifications=false timings=false></x3d-canvas><script src="/x_ite/x_ite.min.js"></script>
<script>window.run = async (xml) => { const b = X3D.getBrowser('#c'); const sc = await b.createX3DFromString(xml); await b.replaceWorld(sc); for (let i = 0; i < 3; i++) await new Promise((r) => requestAnimationFrame(r));
  const n = b.currentScene.getNamedNode('KI'); return n.getField('result').getValue(); };</script>`;
const srv = http.createServer((q, r) => { const u = q.url.split('?')[0]; if (u === '/') return r.end(page);
  if (u.startsWith('/x_ite/')) { const f = path.join(XITE, u.slice(7)); if (fs.existsSync(f)) { r.writeHead(200, { 'content-type': 'text/javascript' }); return r.end(fs.readFileSync(f)); } } r.writeHead(404); r.end(); }).listen(0, '127.0.0.1');
const glb = (f) => { const b = fs.readFileSync(f), jl = b.readUInt32LE(12); const j = JSON.parse(b.slice(20, 20 + jl).toString('utf8')); delete j.buffers; delete j.bufferViews; delete j.accessors; delete j.images; return JSON.stringify(j); };
const num = (x) => (x === 'Infinity' ? Infinity : x === '-Infinity' ? -Infinity : x === 'NaN' ? NaN : x);
const near = (a, b) => { a = num(a); b = num(b); if (typeof a === 'boolean' || typeof b === 'boolean') return a === b; if (Number.isNaN(a) && (b === null || Number.isNaN(b))) return true; if (a === b) return true; return Math.abs(a - b) <= 1e-4 * Math.max(1, Math.abs(b)); };
(async () => {
  await new Promise((r) => srv.once('listening', r));
  const br = await chromium.launch({ executablePath: process.env.CHROME || undefined, args: ['--no-sandbox'] }), pg = await br.newPage();
  const errs = []; pg.on('pageerror', (e) => errs.push(String(e).slice(0, 160)));
  await pg.goto('http://127.0.0.1:' + srv.address().port + '/'); await pg.waitForFunction(() => window.X3D && X3D.getBrowser('#c'));
  const tests = []; (function find(d) { for (const e of fs.readdirSync(d, { withFileTypes: true })) { const p = path.join(d, e.name); if (e.isDirectory()) find(p); else if (/test-Json/.test(d) && e.name.endsWith('.json')) tests.push(p); } })(dir);
  const res = { xite: await pg.evaluate(() => X3D.getBrowser('#c').version), chromium: br.version(), totals: { subtests: 0, pass: 0, errors: 0 }, tests: {} };
  for (const tj of tests.sort()) {
    const T = JSON.parse(fs.readFileSync(tj, 'utf8')), gf = path.join(path.dirname(path.dirname(tj)), 'glTF-Binary', T.glbFileName), name = path.relative(dir, path.dirname(path.dirname(tj)));
    let out; try { out = JSON.parse(await Promise.race([pg.evaluate((x) => window.run(x), x3d(glb(gf))), new Promise((_, no) => setTimeout(() => no(new Error('timeout')), 60000))])); } catch (e) { out = { error: String(e).slice(0, 200) }; }
    const row = res.tests[name] = { error: out.error || null, subtests: [] }; if (out.error) res.totals.errors++;
    for (const st of (T.tests || []).flatMap((x) => x.subTests || [])) { const v = out.vars ? out.vars[st.resultVarId] : undefined, got = v === undefined ? null : Array.isArray(v) ? v : [v];
      const pass = !!got && st.expectedResultValue.length === got.length && st.expectedResultValue.every((e, i) => near(got[i], e)); row.subtests.push({ name: st.name, pass }); res.totals.subtests++; if (pass) res.totals.pass++; }
    process.stdout.write(name + ' ' + row.subtests.filter((s) => s.pass).length + '/' + row.subtests.length + (out.error ? ' ERROR ' + out.error.slice(0, 80) : '') + '\n');
  }
  res.pageErrors = errs.slice(0, 10); fs.writeFileSync(outFile, JSON.stringify(res, null, 1)); console.log(JSON.stringify(res.totals));
  await br.close(); srv.close();
})().catch((e) => { console.error(e); process.exit(1); });
