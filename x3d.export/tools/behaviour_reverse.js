// glTF + KHR_interactivity -> X3D with ROUTEs (the reverse direction of tools/behaviour_roundtrip.js), for every NAME.gltf in IN:
//   1. three's GLTFLoader reads the glTF; static KHR_node_visibility is applied to the objects (three r187's loader ignores it);
//      every glTF node keeps its name (an unnamed node is called gltf_node_<i>), so it becomes the X3D DEF a ROUTE can target;
//   2. src/walk-three.js (convention 'physical', the one for GLTFLoader scenes) writes the static X3D; each material is named
//      after its glTF material (onMaterial), and the glTF material index -> X3D Material map is kept (parser.associations);
//   3. src/behaviour-gltf.js toX3D() turns the behaviour graph into TimeSensors, interpolators, sequencers, TouchSensors and
//      ROUTEs, with a ledger line for every graph node, animation or channel it cannot express;
//   4. src/writer.js writes OUT/A/NAME.x3d; OUT/reverse.json holds the ledger, the losses and the counts.
// Then: tools/behaviour_roundtrip.js on OUT/A (forward again) gives the canon to compare with the source glTF's (convergence of
// glTF -> X3D -> glTF), and tools/behaviour_judge.js plays the X3D in X_ITE against the SOURCE glTF in Babylon.
// usage: CHROME=... node tools/behaviour_reverse.js IN_DIR OUT_DIR [NAME...]
const fs = require('fs'), path = require('path'), http = require('http');
const HERE = path.resolve(__dirname, '..'), BRIDGE = path.join(HERE, '..', 'x3d.threejs', 'bridge');
const { chromium } = require(path.join(BRIDGE, 'node_modules', 'playwright'));
const THREE = path.join(BRIDGE, 'node_modules', 'three'), [inDir, out, ...only] = process.argv.slice(2);
const src = (f) => fs.readFileSync(path.join(HERE, 'src', f), 'utf8');
const files = {
  '/lib.js': ['catalogue.js', 'writer.js', 'walk-three.js', 'behaviour-gltf.js'].map(src).join('\n;\n'),
  '/p.html': `<!doctype html><meta charset=utf-8><body>
<script type="importmap">{"imports":{"three":"/three/build/three.module.js","three/addons/":"/three/examples/jsm/"}}</script>
<script type="module">import * as THREE from 'three'; import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'; window.THREE = THREE; window.GLTFLoader = GLTFLoader; window.ready = true;</script>
<script src="/lib.js"></script>
<script>
window.reverse = async (json) => {
  const g = JSON.parse(json), B = X3DBehaviourGltf;
  (g.nodes || []).forEach((n, i) => { if (!n.name) n.name = 'gltf_node_' + i; });   // every node gets a name: a DEF for ROUTEs
  const res = await new Promise((ok, no) => new GLTFLoader().parse(JSON.stringify(g), '', ok, no));
  const assoc = res.parser.associations, byNode = new Map(), byMat = new Map(), cams = [];
  res.scene.traverse((o) => { const a = assoc.get(o); if (a && a.nodes !== undefined && !byNode.has(a.nodes)) byNode.set(a.nodes, o); if (o.isCamera) cams.push(o); });
  for (const [i, o] of byNode) { const v = g.nodes[i].extensions && g.nodes[i].extensions.KHR_node_visibility; if (v && v.visible === false) o.visible = false; }
  const irMats = new Map(), names = new Map();
  const onMaterial = (m, ir) => { const a = assoc.get(m), i = a && a.materials; if (i === undefined) return; const nm = (g.materials[i] && g.materials[i].name) || ('gltf_material_' + i); ir.def = nm; if (!irMats.has(i)) irMats.set(i, []); irMats.get(i).push(ir); };
  const cam = cams.find((c) => c.name === 'x3d-camera') || cams[0] || null; if (cam) cam.parent.updateMatrixWorld(true);
  const W = X3DWalkThree.walkThree({ THREE, root: res.scene, scene: res.scene, camera: cam, convention: 'physical', skip: cams, onMaterial });
  const defs = new Map(), walk = (n) => { if (!n || typeof n !== 'object' || !n.type) return; if (n.def && !defs.has(n.def)) defs.set(n.def, n); for (const v of Object.values(n.f || {})) { if (Array.isArray(v)) v.forEach(walk); else walk(v); } };
  W.ir.f.children.forEach(walk);
  const nodeIR = (i) => { const o = byNode.get(i); return o ? defs.get(o.name) || null : null; };
  const readAcc = B.accessorReader(g), rev = B.toX3D(g, readAcc, { node: nodeIR, materials: (i) => irMats.get(i) || [] });
  /* a glTF material copied per mesh (one X3D Material USEd by two Shapes, exported twice): identical copies become one DEF/USE again */
  const firstOf = new Map(); for (const [i, list] of irMats) for (const ir of list) { const k = ir.def + JSON.stringify(ir.f); if (!firstOf.has(k)) firstOf.set(k, ir); }
  const swap = (n) => { if (!n || typeof n !== 'object' || !n.type) return; for (const [k, v] of Object.entries(n.f || {})) { if (Array.isArray(v)) v.forEach(swap); else if (v && v.type) { if (/Material$/.test(v.type) && v.def) { const f = firstOf.get(v.def + JSON.stringify(v.f)); if (f && f !== v) n.f[k] = f; } swap(v); } } };
  W.ir.f.children.forEach(swap); for (const r of rev.routes) for (const end of ['from', 'to']) if (/Material$/.test(r[end].type) && r[end].def) { const f = firstOf.get(r[end].def + JSON.stringify(r[end].f)); if (f) r[end] = f; }
  const seenR = new Set(); rev.routes = rev.routes.filter((r) => { const k = [r.from, r.fromField, r.to, r.toField]; for (const x of seenR) if (x.every((v, j) => v === k[j])) return false; seenR.add(k); return true; });
  const ir = { type: 'Scene', f: { children: [...W.ir.f.children, ...rev.nodes.filter((n, j, a) => a.indexOf(n) === j)] }, routes: rev.routes };
  const out = X3DWriter.write(ir, { generator: 'x3d.export behaviour_reverse (glTF + KHR_interactivity -> X3D ROUTEs)', losses: W.losses });
  return { xml: out.xml, ledger: rev.ledger, losses: W.losses, version: out.version, routes: rev.routes.length };
};
</script>`,
};
const srv = http.createServer((q, r) => { const u = decodeURIComponent(q.url.split('?')[0]);
  if (files[u]) { r.writeHead(200, { 'content-type': u.endsWith('.js') ? 'text/javascript' : 'text/html' }); return r.end(files[u]); }
  if (u.startsWith('/three/')) { const f = path.join(THREE, u.slice(7)); if (fs.existsSync(f)) { r.writeHead(200, { 'content-type': 'text/javascript' }); return r.end(fs.readFileSync(f)); } }
  r.writeHead(404); r.end(); }).listen(0, '127.0.0.1');
const tmo = (p, ms, w) => Promise.race([p, new Promise((_, no) => setTimeout(() => no(new Error('timeout: ' + w)), ms))]);
(async () => {
  await new Promise((r) => srv.once('listening', r));
  const br = await chromium.launch({ executablePath: process.env.CHROME || undefined, args: ['--no-sandbox'] });
  const pg = await br.newPage(); const errs = []; pg.on('pageerror', (e) => errs.push(String(e).slice(0, 200)));
  await pg.goto('http://127.0.0.1:' + srv.address().port + '/p.html'); await pg.waitForFunction(() => window.ready && window.X3DBehaviourGltf);
  fs.mkdirSync(path.join(out, 'A'), { recursive: true });
  const res = { chromium: br.version(), three: JSON.parse(fs.readFileSync(path.join(THREE, 'package.json'))).version, scenes: {} };
  for (const f of fs.readdirSync(inDir).filter((x) => x.endsWith('.gltf')).sort()) {
    const name = path.basename(f, '.gltf'); if (only.length && !only.includes(name)) continue;
    try { const r = await tmo(pg.evaluate((j) => window.reverse(j), fs.readFileSync(path.join(inDir, f), 'utf8')), 30000, 'reverse');
      fs.writeFileSync(path.join(out, 'A', name + '.x3d'), r.xml); delete r.xml; res.scenes[name] = r;
      process.stdout.write(`${name}: graph nodes / channels mapped ${r.ledger.filter((l) => l.mapped).length}, not ${r.ledger.filter((l) => !l.mapped).length}, ROUTEs ${r.routes}\n`);
    } catch (e) { res.scenes[name] = { error: String(e).slice(0, 300) }; process.stdout.write(name + ' ERROR ' + String(e).slice(0, 160) + '\n'); }
    fs.writeFileSync(path.join(out, 'reverse.json'), JSON.stringify(res, null, 1));
  }
  res.pageErrors = errs.slice(0, 10); fs.writeFileSync(path.join(out, 'reverse.json'), JSON.stringify(res, null, 1)); await br.close(); srv.close();
})().catch((e) => { console.error(e); process.exit(1); });
