// The engine -> X3D round trip, three.js bridge. For every scene A:
//   1. the three.js bridge body builds A;
//   2. ECHO   = the bridge's own X3D world written back (reader nodes, carry-through: an upper bound, not a grade);
//   3. strip every userData of the built scene (so nothing the reader attached can leak), then
//      WALKED = src/walk-three.js on engine state only;
//   4. the bridge builds WALKED and it is walked again: WALKED2. Convergence: diff(WALKED, WALKED2) must be empty
//      (x3d-blender-io docs/IO_SYNC.md: E(I(E(I(F)))) = E(I(F))).
//   5. X_ITE (the reference) draws A, WALKED and ECHO at 128x128; tools/judge.py grades them with the render
//      oracle's pre-registered judge (object-pixel MAE: AGREE <= 2, NEAR <= 8, FAR > 8).
// usage: CHROME=/usr/bin/google-chrome node tools/roundtrip.js OUTDIR SCENE.x3d...
//        ENGINE=babylon BABYLON_JS=.../babylon.js (npm pack babylonjs@9.32.0) for the Babylon bridge (WebGPU on SwiftShader, the render oracle's offscreen stub)
const fs = require('fs'), path = require('path'), http = require('http');
const HERE = path.resolve(__dirname, '..'), BRIDGE = path.resolve(process.env.BRIDGE || path.join(HERE, '..', 'x3d.threejs', 'bridge'));
const req = (m) => require(path.join(BRIDGE, 'node_modules', m));
const { chromium } = req('playwright');
const bundle = require(path.join(BRIDGE, 'tools', 'bundle.js'));
const XITE = path.join(BRIDGE, 'node_modules', 'x_ite', 'dist'), THREE = path.join(BRIDGE, 'node_modules', 'three', 'build');
const [out, ...scenes] = process.argv.slice(2), W = 128, H = 128, ENGINE = process.env.ENGINE || 'three';
const BBR = path.join(HERE, '..', 'x3d.webgpu', 'bridge'), bbundle = ENGINE === 'babylon' ? require(path.join(BBR, 'tools', 'bundle.js')) : null;
const STUB = () => {
  window.requestAnimationFrame = (cb) => setTimeout(() => cb(performance.now()), 300);
  const o = HTMLCanvasElement.prototype.getContext;
  HTMLCanvasElement.prototype.getContext = function (t, op) { if (t !== 'webgpu') return o.call(this, t, op); const canvas = this;
    return { _t: null, _d: null, _f: 'bgra8unorm', canvas, configure(c) { this._d = c.device; this._f = c.format; }, unconfigure() {},
      getCurrentTexture() { const w = canvas.width, h = canvas.height; if (!this._t || this._t.width !== w || this._t.height !== h) { this._t = this._d.createTexture({ size: [w, h], format: this._f, usage: GPUTextureUsage.RENDER_ATTACHMENT | GPUTextureUsage.COPY_SRC | GPUTextureUsage.TEXTURE_BINDING }); } return this._t; } }; };
};
const src = (f) => fs.readFileSync(path.join(HERE, 'src', f), 'utf8');
const mime = { '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.html': 'text/html', '.png': 'image/png', '.jpg': 'image/jpeg', '.json': 'application/json', '.wav': 'audio/wav' };
const files = {
  '/babylon.html': ENGINE !== 'babylon' ? '' : `<!doctype html><meta charset=utf-8><body style="margin:0;background:#000"><canvas id=c width=${W} height=${H} style="width:${W}px;height:${H}px;display:block"></canvas><script src="/babylon.js"></script><script src="/bbundle-body.js"></script><script src="/x3d-export.js"></script><script>
window.pageReady = (async () => { const body = new Body(document.getElementById('c'), { onNote: (m) => (window.__notes = window.__notes || []).push(m) }); await body.init(); X3DSAI.setBody(body); window.__body = body; body.setTone('none'); })();
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
window.load = async (xml) => { await window.pageReady; const sc = await X3DSAI.B.createX3DFromString(xml); await X3DSAI.B.replaceWorld(sc); for (let i = 0; i < 6; i++) await X3DSAI.B.nextFrame(); await sleep(400); };
window.snap = () => BABYLON.Tools.CreateScreenshotUsingRenderTargetAsync(__body.engine, __body.scene.activeCamera, { width: ${W}, height: ${H} });
const rel = (u) => u.startsWith(location.origin + '/') ? u.slice(location.origin.length + 1) : u;
window.echo = () => { const w = __body.world; return X3DWriter.write({ type: 'Scene', f: { children: w.children }, routes: (w.routes || []).map((r) => ({ from: r.from, fromField: r.fromField, to: r.to, toField: r.toField })) }, { generator: 'x3d.export echo (reader world, carry-through)' }); };
window.walk = (strip) => { const b = __body, sc = b.scene; const kept = []; if (strip) for (const x of [...sc.meshes, ...sc.transformNodes, ...sc.lights, ...sc.materials]) { kept.push([x, x.metadata, x.node]); x.metadata = null; if ('node' in x) x.node = undefined; }   // tags stripped while the walk runs, put back after so the engine keeps running
  let r; try { r = X3DWalkBabylon.walkBabylon({ BABYLON, scene: sc, root: b.root, camera: sc.activeCamera, convention: 'bridge', relativeUrl: rel, aspect: ${W} / ${H} }); } finally { for (const [x, m, n] of kept) { x.metadata = m; if (n !== undefined) x.node = n; } }
  return Object.assign(X3DWriter.write(r.ir, { generator: 'x3d.export walk-babylon (engine state, convention bridge)', losses: r.losses }), { walkLosses: r.losses }); };
window.xdiff = (a, b) => X3DDiff.diff(a, b);</script>`,
  '/bbundle-body.js': ENGINE === 'babylon' ? bbundle('body') : '', '/babylon.js': ENGINE === 'babylon' ? fs.readFileSync(process.env.BABYLON_JS, 'utf8') : '',
  '/bundle-body.js': bundle('body'), '/x3d-export.js': ['catalogue.js', 'writer.js', 'walk-three.js', 'walk-babylon.js', 'diff.js'].map(src).join('\n'),
  '/three.html': `<!doctype html><meta charset=utf-8><body style="margin:0;background:#000"><canvas id=c width=${W} height=${H} style="width:${W}px;height:${H}px;display:block"></canvas>
<script type="module">import * as THREE from '/three/three.module.js'; window.THREE = THREE;
const add = (s) => new Promise((ok, no) => { const e = document.createElement('script'); e.src = s; e.onload = ok; e.onerror = no; document.body.appendChild(e); });
window.pageReady = add('/bundle-body.js').then(() => add('/x3d-export.js')).then(async () => { const b = new Body(document.getElementById('c'), { tone: 'none', fontBase: '/x_ite/assets/fonts/', onNote: (m) => (window.__notes = window.__notes || []).push(m) }); await b.init(); X3DSAI.setBody(b); window.__body = b; });
window.load = async (xml) => { await window.pageReady; window.__notes = []; const sc = await X3DSAI.B.createX3DFromString(xml); await X3DSAI.B.replaceWorld(sc); for (let i = 0; i < 6; i++) await X3DSAI.B.nextFrame(); };
const rel = (u) => u.startsWith(location.origin + '/') ? u.slice(location.origin.length + 1) : u;
window.echo = () => { const w = __body.world; return X3DWriter.write({ type: 'Scene', f: { children: w.children }, routes: (w.routes || []).map((r) => ({ from: r.from, fromField: r.fromField, to: r.to, toField: r.toField })) }, { generator: 'x3d.export echo (reader world, carry-through)' }); };
window.walk = (strip) => { const b = __body, kept = []; if (strip) b.scene.traverse((o) => { kept.push([o, o.userData]); o.userData = {}; if (o.geometry) { kept.push([o.geometry, o.geometry.userData]); o.geometry.userData = {}; } for (const m of [].concat(o.material || [])) if (m) { kept.push([m, m.userData]); m.userData = {}; } });   // tags stripped while the walk runs, put back after
  let r; try { r = X3DWalkThree.walkThree({ THREE, root: b.root, scene: b.scene, camera: b.cam, headlight: b.headlight, backdrop: b.bgGroup, convention: '${process.env.CONVENTION || 'bridge'}', relativeUrl: rel, ambient: b.ambient }); } finally { for (const [x, u] of kept) x.userData = u; }
  return Object.assign(X3DWriter.write(r.ir, { generator: 'x3d.export walk-three (engine state, convention bridge)', losses: r.losses }), { walkLosses: r.losses }); };
window.xdiff = (a, b) => X3DDiff.diff(a, b);</script>`,
  '/xite.html': `<!doctype html><meta charset=utf-8><link rel=stylesheet href="/x_ite/x_ite.css"><body style="margin:0"><x3d-canvas id=c style="width:${W}px;height:${H}px;display:block" notifications=false timings=false></x3d-canvas><script src="/x_ite/x_ite.min.js"></script>
<script>window.load = async (xml) => { const b = X3D.getBrowser('#c'); try { b.setBrowserOption('Notifications', false); b.setBrowserOption('Timings', false); } catch (e) {} const sc = await b.createX3DFromString(xml); await b.replaceWorld(sc); for (let i = 0; i < 6; i++) await new Promise((r) => requestAnimationFrame(r)); };
window.info = () => ({ name: X3D.getBrowser('#c').name, version: X3D.getBrowser('#c').version });</script>`,
};
const dirs = { '/x_ite/': XITE, '/three/': THREE };
const sceneDirs = [...new Set(scenes.map((s) => path.dirname(path.resolve(s))))];
const srv = http.createServer((q, r) => {
  const u = decodeURIComponent(q.url.split('?')[0]);
  if (files[u]) { r.writeHead(200, { 'content-type': mime[path.extname(u)] || 'text/html' }); return r.end(files[u]); }
  for (const [p, d] of Object.entries(dirs)) if (u.startsWith(p)) { const f = path.join(d, u.slice(p.length)); if (fs.existsSync(f)) { r.writeHead(200, { 'content-type': mime[path.extname(f)] || 'application/octet-stream' }); return r.end(fs.readFileSync(f)); } }
  for (const d of sceneDirs) { const sf = path.join(d, u.replace(/^\/+/, '')); if (sf.startsWith(d) && fs.existsSync(sf) && fs.statSync(sf).isFile()) { r.writeHead(200, { 'content-type': mime[path.extname(sf)] || 'application/octet-stream' }); return r.end(fs.readFileSync(sf)); } }
  r.writeHead(404); r.end();
}).listen(0, '127.0.0.1');
const tmo = (p, ms, what) => Promise.race([p, new Promise((_, no) => setTimeout(() => no(new Error('timeout: ' + what)), ms))]);
(async () => {
  await new Promise((r) => srv.once('listening', r));
  const base = 'http://127.0.0.1:' + srv.address().port;
  const br = await chromium.launch({ executablePath: process.env.CHROME || undefined, args: ['--enable-unsafe-webgpu', '--use-webgpu-adapter=swiftshader', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--no-sandbox'] });
  for (const d of ['A', 'echo', 'walked', 'walked2', 'xite/A', 'xite/echo', 'xite/walked', 'engine/A', 'engine/walked']) fs.mkdirSync(path.join(out, d), { recursive: true });
  const env = { chromium: br.version(), three: req('three/package.json').version, babylon: ENGINE === 'babylon' ? (fs.readFileSync(process.env.BABYLON_JS, 'utf8').match(/Version\(\)\{return"([\d.]+)"/) || [])[1] || '9.32.0' : null, xite: null, rig: { w: W, h: H }, results: {} };
  const three = await br.newPage({ viewport: { width: W, height: H } }); const errs = []; three.on('pageerror', (e) => errs.push(String(e).slice(0, 200)));
  if (ENGINE === 'babylon') { await three.addInitScript(STUB); env.engine = 'babylon'; } else env.engine = 'three';
  await three.goto(base + '/' + ENGINE + '.html'); await three.evaluate(() => window.pageReady);
  const eshot = async (file) => { if (ENGINE === 'babylon') { const d = await tmo(three.evaluate(() => window.snap()), 20000, 'engine screenshot'); fs.writeFileSync(file, Buffer.from(d.split(',')[1], 'base64')); } else { await three.waitForTimeout(150); fs.writeFileSync(file, await three.screenshot({ clip: { x: 0, y: 0, width: W, height: H }, type: 'png' })); } };
  const xite = await br.newPage({ viewport: { width: W, height: H } }); await xite.goto(base + '/xite.html'); await xite.waitForFunction(() => window.X3D && X3D.getBrowser('#c')); env.xite = await xite.evaluate(() => window.info());
  const shot = async (xml, file) => { await tmo(xite.evaluate((x) => window.load(x), xml), 20000, 'xite'); await xite.waitForTimeout(150); fs.writeFileSync(file, await xite.screenshot({ clip: { x: 0, y: 0, width: W, height: H }, type: 'png' })); };
  for (const s of scenes) {
    const name = path.basename(s, '.x3d'), A = fs.readFileSync(s, 'utf8'), res = (env.results[name] = {}); const t0 = Date.now();
    try {
      fs.writeFileSync(path.join(out, 'A', name + '.x3d'), A);
      await tmo(three.evaluate((x) => window.load(x), A), 20000, 'three load A'); await eshot(path.join(out, 'engine/A', name + '.png'));
      const E = await three.evaluate(() => window.echo()); fs.writeFileSync(path.join(out, 'echo', name + '.x3d'), E.xml); res.echo = { nodeTypes: E.nodeTypes, losses: E.losses };
      const Wk = await three.evaluate(() => window.walk(true)); fs.writeFileSync(path.join(out, 'walked', name + '.x3d'), Wk.xml); res.walked = { nodeTypes: Wk.nodeTypes, losses: Wk.losses, version: Wk.version };
      await tmo(three.evaluate((x) => window.load(x), Wk.xml), 20000, 'three load walked'); await eshot(path.join(out, 'engine/walked', name + '.png'));
      const W2 = await three.evaluate(() => window.walk(true)); fs.writeFileSync(path.join(out, 'walked2', name + '.x3d'), W2.xml);
      res.convergence = await three.evaluate(([a, b]) => window.xdiff(a, b), [Wk.xml, W2.xml]);
      await shot(A, path.join(out, 'xite/A', name + '.png')); await shot(E.xml, path.join(out, 'xite/echo', name + '.png')); await shot(Wk.xml, path.join(out, 'xite/walked', name + '.png'));
    } catch (e) { res.error = String(e).slice(0, 300); try { await three.goto(base + '/' + ENGINE + '.html'); await tmo(three.evaluate(() => window.pageReady), 60000, 'reload'); await xite.goto(base + '/xite.html'); await xite.waitForFunction(() => window.X3D && X3D.getBrowser('#c')); } catch (e2) { res.error += ' | reload failed: ' + String(e2).slice(0, 80); } }
    res.ms = Date.now() - t0; fs.writeFileSync(path.join(out, 'roundtrip.json'), JSON.stringify(env, null, 1));   // written after every scene, so a stopped run keeps what it measured
    process.stdout.write(name + (res.error ? ' ERROR ' + res.error.slice(0, 80) : ' conv ' + (res.convergence || []).length) + '\n');
  }
  env.pageErrors = errs.slice(0, 20); fs.writeFileSync(path.join(out, 'roundtrip.json'), JSON.stringify(env, null, 1));
  await br.close(); srv.close();
})().catch((e) => { console.error(e); process.exit(1); });
