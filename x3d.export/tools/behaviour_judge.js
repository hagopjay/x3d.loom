// Play the same inputs on the X3D source in X_ITE and on its glTF + KHR_interactivity in Babylon, and record what moves.
// For every scene of a tools/behaviour_roundtrip.js run with a mapped clock:
//   X_ITE 16.6.0 loads A; Babylon 9.32.0 (WebGL2, babylonjs-loaders 9.32.0, glTF animationStartMode NONE so only the graph starts
//   animations) loads OUT/gltf/NAME.gltf with the exported camera; both 256x256 on SwiftShader.
//   Inputs: none for load clocks; one real mouse click at 0.5 s on each select target (the screen point Babylon projects for the
//   target's bounding box centre, used in both engines). Every target's translation / rotation / scale is sampled every frame for
//   the scene's duration. tools/behaviour_judge.py grades the two recordings.
// Planted controls (CONTROL=retarget|reverse|speed2|nostart) edit the glTF before Babylon loads it; each must be caught.
// usage: CHROME=... BABYLON_DIR=.../package LOADERS_JS=.../babylonjs.loaders.js node tools/behaviour_judge.js OUTDIR [NAME...]
const fs = require('fs'), path = require('path'), http = require('http');
const HERE = path.resolve(__dirname, '..'), BRIDGE = path.join(HERE, '..', 'x3d.threejs', 'bridge');
const { chromium } = require(path.join(BRIDGE, 'node_modules', 'playwright')), XITE = path.join(BRIDGE, 'node_modules', 'x_ite', 'dist');
const [out, ...only] = process.argv.slice(2), W = 256, H = 256, CONTROL = process.env.CONTROL || '', COMPAT = process.env.COMPAT || '', FLOOR = !!process.env.FLOOR;   // FLOOR=1: X_ITE against X_ITE (the rig's own noise floor)
const BJ = process.env.BABYLON_JS, LJ = process.env.LOADERS_JS;
const run = JSON.parse(fs.readFileSync(path.join(out, 'behaviour.json'), 'utf8'));
const files = {
  '/xite.html': `<!doctype html><meta charset=utf-8><link rel=stylesheet href="/x_ite/x_ite.css"><body style="margin:0"><x3d-canvas id=c style="width:${W}px;height:${H}px;display:block" notifications=false timings=false contextMenu=false></x3d-canvas><script src="/x_ite/x_ite.min.js"></script>
<script>window.load = async (xml) => { const b = X3D.getBrowser('#c'); try { b.setBrowserOption('Notifications', false); b.setBrowserOption('Timings', false); } catch (e) {} const sc = await b.createX3DFromString(xml); await b.replaceWorld(sc); for (let i = 0; i < 4; i++) await new Promise((r) => requestAnimationFrame(r)); };
const BASE = { Material: 'diffuseColor', PhysicalMaterial: 'baseColor', UnlitMaterial: 'emissiveColor' };
window.record = (targets, ms, ptr) => new Promise((done) => { const sc = X3D.getBrowser('#c').currentScene, nodes = targets.map((t) => [t, sc.getNamedNode(t)]), rec = [], t0 = performance.now(); window.__t0 = t0;
  const pn = (ptr || []).map((p) => [p, sc.getNamedNode(p.def)]);
  const tick = () => { const t = performance.now() - t0; const row = { t }; for (const [n, x] of nodes) { const a = x.translation, r = x.rotation, s = x.scale; row[n] = { translation: [a.x, a.y, a.z], rotation: [r.x, r.y, r.z, r.angle], scale: [s.x, s.y, s.z] }; }
    for (const [p, x] of pn) { let v; if (p.kind === 'vis') v = [p.eq !== undefined && p.eq !== null ? +(x.whichChoice === p.eq && p.childVisible) : +x.visible];
      else if (p.field === 'emissiveFactor') { const c = x.emissiveColor; v = [c.r, c.g, c.b]; } else { const c = p.vertexColours ? { r: 1, g: 1, b: 1 } : x[BASE[p.matType]]; v = [c.r, c.g, c.b, 1 - x.transparency]; }   // under a Color node the material gives no base colour: the factor is white
      row['ptr:' + p.id] = { value: v }; }
    rec.push(row); if (t < ms) requestAnimationFrame(tick); else done(rec); }; requestAnimationFrame(tick); });
window.__clicks = []; addEventListener('pointerdown', () => window.__clicks.push(performance.now() - window.__t0), true);   /* the input's own time, in this engine's clock */
window.mark = () => window.__clicks[window.__clicks.length - 1];
window.info = () => ({ name: X3D.getBrowser('#c').name, version: X3D.getBrowser('#c').version });</script>`,
  '/bab.html': `<!doctype html><meta charset=utf-8><body style="margin:0"><canvas id=c width=${W} height=${H} style="width:${W}px;height:${H}px;display:block;touch-action:none"></canvas><script src="/babylon.js"></script><script src="/loaders.js"></script>
<script>const eng = new BABYLON.Engine(document.getElementById('c'), true, { preserveDrawingBuffer: true }); let scene = null;
BABYLON.SceneLoader.OnPluginActivatedObservable.add((p) => { if (p.name === 'gltf') p.animationStartMode = BABYLON.GLTFLoaderAnimationStartMode.NONE; });
window.load = async (json) => { if (scene) { scene.dispose(); } scene = new BABYLON.Scene(eng); new BABYLON.HemisphericLight('h', new BABYLON.Vector3(0, 1, 0), scene);
  await BABYLON.SceneLoader.AppendAsync('', 'data:' + json, scene, null, '.gltf');
  const cam = scene.cameras.find((c) => c.name === 'x3d-camera') || scene.cameras[0]; if (cam) scene.activeCamera = cam; eng.runRenderLoop(() => scene.render());
  for (let i = 0; i < 4; i++) await new Promise((r) => requestAnimationFrame(r)); return { cameras: scene.cameras.map((c) => c.name), groups: scene.animationGroups.map((g) => g.name + ':' + g.isPlaying) }; };
window.where = (name) => { const n = scene.getTransformNodeByName(name) || scene.getMeshByName(name); if (!n) return null; const { min, max } = n.getHierarchyBoundingVectors(true);
  const rw = eng.getRenderWidth(), rh = eng.getRenderHeight(), vp = scene.activeCamera.viewport.toGlobal(rw, rh), M = scene.getTransformMatrix(), pts = [];
  for (const x of [min.x, max.x]) for (const y of [min.y, max.y]) for (const z of [min.z, max.z]) pts.push(BABYLON.Vector3.Project(new BABYLON.Vector3(x, y, z), BABYLON.Matrix.Identity(), M, vp));
  const x0 = Math.min(...pts.map((p) => p.x)), x1 = Math.max(...pts.map((p) => p.x)), y0 = Math.min(...pts.map((p) => p.y)), y1 = Math.max(...pts.map((p) => p.y)), cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
  let best = null;   /* a point Babylon's own picker puts on the target (a coincident surface can win the centre: FM 617), nearest the centre */
  for (let i = 0; i <= 10; i++) for (let j = 0; j <= 10; j++) { const x = x0 + (x1 - x0) * (0.1 + 0.08 * i), y = y0 + (y1 - y0) * (0.1 + 0.08 * j), h = scene.pick(x, y);
    if (h && h.hit && (h.pickedMesh === n || h.pickedMesh.isDescendantOf(n))) { const d = Math.hypot(x - cx, y - cy); if (!best || d < best[2]) best = [x, y, d]; } }
  const p = best || [cx, cy]; return [p[0] * ${W} / rw, p[1] * ${H} / rh, !!best]; };
const byName = (n) => scene.getTransformNodeByName(n) || scene.getMeshByName(n);
window.record = (targets, ms, ptr) => new Promise((done) => { const nodes = targets.map((t) => [t, byName(t)]), rec = [], t0 = performance.now(); window.__t0 = t0;
  const pn = (ptr || []).map((p) => { if (p.kind === 'vis') return [p, byName(p.target)]; const n = byName(p.shape), m = n && [n, ...n.getChildMeshes()].find((x) => x.material); return [p, m && m.material]; });
  const ob = scene.onAfterRenderObservable.add(() => { const t = performance.now() - t0, row = { t }; for (const [n, x] of nodes) { if (!x) continue; const q = x.rotationQuaternion || BABYLON.Quaternion.FromEulerVector(x.rotation); row[n] = { translation: [x.position.x, x.position.y, x.position.z], quat: [q.x, q.y, q.z, q.w], scale: [x.scaling.x, x.scaling.y, x.scaling.z] }; }
    for (const [p, x] of pn) { if (!x) continue; let v; if (p.kind === 'vis') { const ms = (x.getTotalVertices ? [x] : []).concat(x.getChildMeshes()); v = [+ms.some((m) => m.isVisible && m.isEnabled())]; }   /* effective: is any mesh under the node drawn (KHR_node_visibility is hierarchical) */
      else if (p.field === 'emissiveFactor') { const c = x.emissiveColor; v = [c.r, c.g, c.b]; } else { const c = x.albedoColor || x.diffuseColor; v = [c.r, c.g, c.b, x.alpha]; }
      row['ptr:' + p.id] = { value: v }; }
    rec.push(row);
    if (t >= ms) { scene.onAfterRenderObservable.remove(ob); done(rec); } }); });
window.__clicks = []; addEventListener('pointerdown', () => window.__clicks.push(performance.now() - window.__t0), true);
window.mark = () => window.__clicks[window.__clicks.length - 1];</script>`,
};
const isFile = (f) => fs.existsSync(f) && fs.statSync(f).isFile();   // a folder is a 404: a request for "/" resolves to OUT/A, and reading it threw EISDIR and ended the run
const srv = http.createServer((q, r) => { const u = decodeURIComponent(q.url.split('?')[0]);
  if (files[u]) { r.writeHead(200, { 'content-type': 'text/html' }); return r.end(files[u]); }
  if (u === '/babylon.js') { r.writeHead(200, { 'content-type': 'text/javascript' }); return r.end(fs.readFileSync(BJ)); }
  if (u === '/loaders.js') { r.writeHead(200, { 'content-type': 'text/javascript' }); return r.end(fs.readFileSync(LJ)); }
  if (u.startsWith('/x_ite/')) { const f = path.join(XITE, u.slice(7)); if (isFile(f)) { r.writeHead(200, { 'content-type': f.endsWith('.css') ? 'text/css' : 'text/javascript' }); return r.end(fs.readFileSync(f)); } }
  const f = path.join(out, 'A', path.basename(u)); if (isFile(f)) { r.writeHead(200); return r.end(fs.readFileSync(f)); }
  r.writeHead(404); r.end(); }).listen(0, '127.0.0.1');
const tmo = (p, ms, w) => Promise.race([p, new Promise((_, no) => setTimeout(() => no(new Error('timeout: ' + w)), ms))]);
function control(g, kind) {   // planted faults in the glTF, each one a real way a converter goes wrong
  const an = g.animations || [], gr = g.extensions && g.extensions.KHR_interactivity && g.extensions.KHR_interactivity.graphs[0];
  if (kind === 'retarget') { const done = { materials: false, nodes: false };   // pointer channels: another material / another node, when the file has one
    for (const a of an) for (const c of a.channels) { const e = c.target.extensions && c.target.extensions.KHR_animation_pointer; if (!e) continue; const m = e.pointer.match(/^\/(nodes|materials)\/(\d+)\/(.*)$/); if (!m) continue;
      const n = (g[m[1]] || []).length, i = +m[2]; if (n < 2) continue; let j = (i + 1) % n;
      if (m[1] === 'nodes') { while (j !== i && (g.nodes[j].camera !== undefined || (g.nodes[j].extensions && g.nodes[j].extensions.KHR_lights_punctual))) j = (j + 1) % n; if (j === i) continue; (g.nodes[j].extensions ||= {}).KHR_node_visibility ||= { visible: true }; }
      const nm = (x) => (g[m[1]][x] || {}).name; e.pointer = '/' + m[1] + '/' + j + '/' + m[3]; if (!(m[1] === 'materials' && nm(i) && nm(i) === nm(j))) done[m[1]] = true; }   // two copies of one X3D material swapped: nothing changes (not a retarget)
    g.__retargeted = done; }
  if (kind === 'retarget') { const tg = an.flatMap((a) => a.channels.filter((c) => c.target.path !== 'pointer').map((c) => c.target)); if (tg.length) { const nodes = [...new Set(tg.map((t) => t.node))]; if (nodes.length > 1) for (const t of tg) t.node = nodes[(nodes.indexOf(t.node) + 1) % nodes.length]; else { const other = g.nodes.findIndex((n, i) => i !== nodes[0] && n.mesh === undefined && n.camera === undefined); for (const t of tg) t.node = other >= 0 ? other : t.node; } } }
  if (kind === 'reverse') for (const a of an) for (const s of a.samplers) { const acc = g.accessors[s.input]; acc.__rev = true; }
  if (kind === 'speed2' && gr) for (const n of gr.nodes) if (n.values && n.values.speed) n.values.speed.value = [2];
  if (kind === 'nostart' && gr) for (const n of gr.nodes) delete n.flows;
  return g;
}
function compatVisMeshes(g) {   // COMPAT=vis-meshes: Babylon 9.32 animates node visibility only on the node's own mesh primitives (FM 626), so move each
  // animated visibility from a mesh-less node onto its mesh-bearing descendants (static value and channel); spec-equivalent when they have none of their own
  const vis = (n) => n.extensions && n.extensions.KHR_node_visibility, meshesUnder = (i, o = []) => { for (const c of g.nodes[i].children || []) { if (vis(g.nodes[c])) continue; if (g.nodes[c].mesh !== undefined) o.push(c); meshesUnder(c, o); } return o; };
  for (const a of g.animations || []) { const add = [];
    for (const c of a.channels) { const e = c.target.extensions && c.target.extensions.KHR_animation_pointer, m = e && e.pointer.match(/^\/nodes\/(\d+)\/extensions\/KHR_node_visibility\/visible$/); if (!m) continue;
      const i = +m[1], n = g.nodes[i]; if (n.mesh !== undefined) continue; const st = vis(n).visible; vis(n).visible = true;
      const kids = meshesUnder(i); kids.forEach((k, j) => { (g.nodes[k].extensions ||= {}).KHR_node_visibility = { visible: st }; if (j === 0) e.pointer = '/nodes/' + k + '/extensions/KHR_node_visibility/visible'; else add.push({ sampler: c.sampler, target: { path: 'pointer', extensions: { KHR_animation_pointer: { pointer: '/nodes/' + k + '/extensions/KHR_node_visibility/visible' } } } }); }); }
    a.channels.push(...add); }
  return g;
}
function reverseOutputs(g) {   // reverse each sampler's output order (the keyValues of an interpolator written backwards)
  const bin = (b) => Buffer.from(b.uri.split(',')[1], 'base64');
  const bufs = g.buffers.map(bin);
  for (const a of g.animations || []) for (const s of a.samplers) { const acc = g.accessors[s.output], v = g.bufferViews[acc.bufferView], w = { VEC3: 3, VEC4: 4, SCALAR: 1 }[acc.type], b = bufs[v.buffer], off = v.byteOffset + (acc.byteOffset || 0);
    const T = acc.componentType === 5121 ? Uint8Array : Float32Array, f = new T(b.buffer.slice(b.byteOffset + off, b.byteOffset + off + acc.count * w * T.BYTES_PER_ELEMENT)), r = new T(f.length); for (let i = 0; i < acc.count; i++) for (let k = 0; k < w; k++) r[i * w + k] = f[(acc.count - 1 - i) * w + k];
    Buffer.from(r.buffer).copy(b, off); }
  g.buffers.forEach((b, i) => { b.uri = 'data:application/octet-stream;base64,' + bufs[i].toString('base64'); });
  for (const a of g.accessors) delete a.__rev; return g;
}
(async () => {
  await new Promise((r) => srv.once('listening', r)); const base = 'http://127.0.0.1:' + srv.address().port;
  const br = await chromium.launch({ executablePath: process.env.CHROME || undefined, args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--no-sandbox'] });
  const xp = await br.newPage({ viewport: { width: W, height: H } }), bp = await br.newPage({ viewport: { width: W, height: H } });
  const errs = { xite: [], babylon: [] }; xp.on('pageerror', (e) => errs.xite.push(String(e).slice(0, 160))); bp.on('pageerror', (e) => errs.babylon.push(String(e).slice(0, 160)));
  bp.on('console', (m) => { if (m.type() === 'error' || m.type() === 'warning') errs.babylon.push(m.text().slice(0, 160)); });
  await xp.goto(base + '/xite.html'); await xp.waitForFunction(() => window.X3D && X3D.getBrowser('#c')); await bp.goto(base + (FLOOR ? '/xite.html' : '/bab.html')); if (FLOOR) await bp.waitForFunction(() => window.X3D && X3D.getBrowser('#c'));
  const rec = { chromium: br.version(), xite: await xp.evaluate(() => window.info()), babylon: FLOOR ? null : await bp.evaluate(() => BABYLON.Engine.Version), control: CONTROL || (FLOOR ? 'floor' : null), compat: COMPAT || null, scenes: {} };
  const recFile = path.join(out, 'recordings' + (COMPAT ? '-compat-' + COMPAT : '') + (CONTROL ? '-' + CONTROL : FLOOR ? '-floor' : '') + '.json');
  for (const [name, s] of Object.entries(run.scenes)) {
    if (only.length && !only.includes(name)) continue; if (!s.clocks || !s.clocks.length) continue;
    const isPtr = (c) => c.kind === 'mat' || c.kind === 'vis', pid = (c) => c.target + '.' + c.field + (c.eq !== undefined && c.eq !== null ? '#' + c.eq : '') + (c.vertexColours ? '~vc' : '');
    const targets = [...new Set(s.clocks.flatMap((k) => k.chans.filter((c) => !isPtr(c)).map((c) => c.def)))], sel = s.select || [];
    const ptr = s.clocks.flatMap((k) => k.chans.filter(isPtr).map((c) => ({ id: pid(c), kind: c.kind, def: c.def, field: c.field, eq: c.eq, childVisible: c.childVisible, matType: c.matType, vertexColours: c.vertexColours, shape: c.shape, target: c.target })));
    const dur = Math.min(23500, 1000 + 1000 * Math.max(...s.clocks.map((k) => (k.loop ? Math.min(Math.max(2 * k.cycleInterval, k.cycleInterval + 1.5), 22) : k.cycleInterval + (k.trigger === 'load' ? 0 : 0.6)))));
    let g = JSON.parse(fs.readFileSync(path.join(out, 'gltf', name + '.gltf'), 'utf8')); if (COMPAT === 'vis-meshes') g = compatVisMeshes(g); if (CONTROL) { g = control(g, CONTROL); if (CONTROL === 'reverse') g = reverseOutputs(g); }
    const r = (rec.scenes[name] = { targets, ptr: ptr.map((p) => p.id), select: sel, dur });
    if (CONTROL === 'retarget') r.retargeted = g.__retargeted || null; delete g.__retargeted;
    try {
      await tmo(xp.evaluate((x) => window.load(x), fs.readFileSync(path.join(out, 'A', name + '.x3d'), 'utf8')), 20000, 'xite load');
      if (FLOOR) { await tmo(bp.evaluate((x) => window.load(x), fs.readFileSync(path.join(out, 'A', name + '.x3d'), 'utf8')), 20000, 'xite 2 load'); }
      else r.babylonLoad = await tmo(bp.evaluate((j) => window.load(j), JSON.stringify(g)), 30000, 'babylon load');
      r.clickAt = {}; if (sel.length) { const pr = FLOOR ? (rec.__pos || {}) : null; for (const t of sel) r.clickAt[t] = FLOOR ? ((JSON.parse(fs.readFileSync(path.join(out, 'recordings.json'), 'utf8')).scenes[name] || {}).clickAt || {})[t] : await bp.evaluate((n) => window.where(n), t); }
      const play = async (pg, key) => { const p = pg.evaluate(([t, ms, pp]) => window.record(t, ms, pp), [targets, dur, ptr]); const clicks = [];
        if (sel.length) { await pg.waitForTimeout(500); for (const t of sel) { const xy = r.clickAt[t]; if (!xy) continue; await pg.mouse.click(xy[0], xy[1]); clicks.push(await pg.evaluate(() => window.mark())); } }
        r[key] = { samples: await p, clicks }; };
      await Promise.all([play(xp, 'xite'), play(bp, 'babylon')]);
    } catch (e) { r.error = String(e).slice(0, 300); }
    process.stdout.write(name + (r.error ? ' ERROR ' + r.error.slice(0, 100) : ` xite ${r.xite.samples.length} samples, babylon ${r.babylon.samples.length}`) + '\n');
    fs.writeFileSync(recFile, JSON.stringify(rec));
  }
  rec.errors = { xite: errs.xite.slice(0, 20), babylon: [...new Set(errs.babylon)].slice(0, 30) }; fs.writeFileSync(recFile, JSON.stringify(rec));
  await br.close(); srv.close();
})().catch((e) => { console.error(e); process.exit(1); });
