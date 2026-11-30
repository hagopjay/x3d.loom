// Draw RUNDIR/<kind>/*.x3d in X_ITE 16.6.0 at 128x128 into RUNDIR/xite/<kind>/*.png (the render oracle's rig), for runs that have no browser of their own (Blender).
// usage: CHROME=... node tools/xite_render.js RUNDIR A walked ; then merges { xite } into RUNDIR/roundtrip.json
const fs = require('fs'), path = require('path'), http = require('http');
const HERE = path.resolve(__dirname, '..'), BRIDGE = path.join(HERE, '..', 'x3d.threejs', 'bridge'), { chromium } = require(path.join(BRIDGE, 'node_modules', 'playwright'));
const XITE = path.join(BRIDGE, 'node_modules', 'x_ite', 'dist'), [run, ...kinds] = process.argv.slice(2), W = 128, H = 128;
const page = `<!doctype html><meta charset=utf-8><link rel=stylesheet href="/x_ite/x_ite.css"><body style="margin:0"><x3d-canvas id=c style="width:${W}px;height:${H}px;display:block" notifications=false timings=false></x3d-canvas><script src="/x_ite/x_ite.min.js"></script>
<script>window.load = async (xml, base) => { const b = X3D.getBrowser('#c'); try { b.setBrowserOption('Notifications', false); b.setBrowserOption('Timings', false); } catch (e) {} const sc = await b.createX3DFromString(xml); await b.replaceWorld(sc); for (let i = 0; i < 6; i++) await new Promise((r) => requestAnimationFrame(r)); };
window.info = () => ({ name: X3D.getBrowser('#c').name, version: X3D.getBrowser('#c').version });</script>`;
const mime = { '.js': 'text/javascript', '.css': 'text/css', '.png': 'image/png', '.jpg': 'image/jpeg', '.html': 'text/html' };
const dirs = kinds.map((k) => path.resolve(run, k)).concat([path.resolve(HERE, '..', 'x3d.render-oracle', 'scenes-260')]);
const srv = http.createServer((q, r) => { const u = decodeURIComponent(q.url.split('?')[0]);
  if (u === '/p.html') { r.writeHead(200, { 'content-type': 'text/html' }); return r.end(page); }
  if (u.startsWith('/x_ite/')) { const f = path.join(XITE, u.slice(7)); if (fs.existsSync(f)) { r.writeHead(200, { 'content-type': mime[path.extname(f)] || 'application/octet-stream' }); return r.end(fs.readFileSync(f)); } }
  for (const d of dirs) { const f = path.join(d, path.basename(u)); if (fs.existsSync(f) && fs.statSync(f).isFile()) { r.writeHead(200, { 'content-type': mime[path.extname(f)] || 'application/octet-stream' }); return r.end(fs.readFileSync(f)); } }   // a file the scene names, by its name
  r.writeHead(404); r.end(); }).listen(0, '127.0.0.1');
const tmo = (p, ms) => Promise.race([p, new Promise((_, no) => setTimeout(() => no(new Error('timeout')), ms))]);
(async () => {
  await new Promise((r) => srv.once('listening', r));
  const br = await chromium.launch({ executablePath: process.env.CHROME || undefined, args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--no-sandbox'] });
  let pg = await br.newPage({ viewport: { width: W, height: H } }); const base = 'http://127.0.0.1:' + srv.address().port;
  const open = async () => { await pg.goto(base + '/p.html'); await pg.waitForFunction(() => window.X3D && X3D.getBrowser('#c')); };
  await open(); const info = await pg.evaluate(() => window.info());
  for (const k of kinds) { fs.mkdirSync(path.join(run, 'xite', k), { recursive: true });
    for (const f of fs.readdirSync(path.join(run, k)).filter((x) => x.endsWith('.x3d'))) {
      try { await tmo(pg.evaluate((x) => window.load(x), fs.readFileSync(path.join(run, k, f), 'utf8')), 20000); await pg.waitForTimeout(150);
        fs.writeFileSync(path.join(run, 'xite', k, f.replace(/\.x3d$/, '.png')), await pg.screenshot({ clip: { x: 0, y: 0, width: W, height: H }, type: 'png' })); }
      catch (e) { process.stdout.write(k + '/' + f + ' ' + String(e).slice(0, 80) + '\n'); await pg.close(); pg = await br.newPage({ viewport: { width: W, height: H } }); await open(); } } }
  const rt = JSON.parse(fs.readFileSync(path.join(run, 'roundtrip.json'), 'utf8')); rt.xite = info; rt.chromium = br.version(); fs.writeFileSync(path.join(run, 'roundtrip.json'), JSON.stringify(rt, null, 1));
  await br.close(); srv.close();
})().catch((e) => { console.error(e); process.exit(1); });
