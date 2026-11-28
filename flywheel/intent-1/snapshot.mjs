// Control for intent 1: a golden picture instead of stated intent. Loads every scene the way play.mjs does, waits,
// and saves one screenshot, so that score_snapshot.py can ask how many faults a plain picture of the twin catches.
//
//   node flywheel/intent-1/snapshot.mjs <x_ite dist> <sets dir> <out dir> [--wait 3.0] [--tag a]
import { createRequire } from 'node:module';
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';

const { chromium } = createRequire(import.meta.url)('playwright');
const args = process.argv.slice(2);
const opt = (n, d) => { const i = args.indexOf(n); return i < 0 ? d : args[i + 1]; };
const [xite, sets, outDir] = args.filter((a, i) => !a.startsWith('--') && !args[i - 1]?.startsWith('--')).map((p) => path.resolve(p));
const wait = +opt('--wait', '3.0'), tag = opt('--tag', '1');
const W = 640, H = 480;
const PAGE = `<!doctype html><meta charset="utf-8"><style>html,body{margin:0}</style><script src="/kit/x_ite.min.js"></script><x3d-canvas style="display:block;width:${W}px;height:${H}px"></x3d-canvas>`;
const TYPES = { '.js': 'text/javascript', '.x3d': 'model/x3d+xml', '.css': 'text/css', '.html': 'text/html', '.png': 'image/png', '.jpg': 'image/jpeg', '.json': 'application/json', '.wasm': 'application/wasm', '.wav': 'audio/wav' };
const server = http.createServer((req, res) => {
  const u = decodeURIComponent(req.url.split('?')[0]);
  if (u === '/page.html') { res.writeHead(200, { 'content-type': 'text/html' }); return res.end(PAGE); }
  const root = u.startsWith('/kit/') ? xite : u.startsWith('/sets/') ? sets : null;
  const file = root && path.join(root, u.replace(/^\/(kit|sets)\//, ''));
  if (!file || !file.startsWith(root) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { 'content-type': TYPES[path.extname(file)] || 'application/octet-stream' });
  fs.createReadStream(file).pipe(res);
});
await new Promise((r) => server.listen(0, '127.0.0.1', r));
const base = `http://127.0.0.1:${server.address().port}`;
fs.mkdirSync(outDir, { recursive: true });
const browser = await chromium.launch();
for (const folder of fs.readdirSync(sets).filter((d) => /^set-[a-z]$/.test(d)).sort()) {
  for (const name of fs.readdirSync(path.join(sets, folder)).filter((f) => /^(fault|twin|decoy)-\d+\.x3d$/.test(f)).sort()) {
    const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
    try {
      await page.goto(`${base}/page.html`);
      await page.waitForFunction(() => window.X3D && X3D.getBrowser());
      await page.evaluate((u) => X3D.getBrowser().loadURL(new X3D.MFString(u)), `${base}/sets/${folder}/${name}`);
      await page.waitForTimeout(wait * 1000);
      await page.screenshot({ path: path.join(outDir, `${folder.slice(4)}-${name.replace('.x3d', '')}-${tag}.png`), clip: { x: 0, y: 0, width: W, height: H } });
    } catch (e) { console.error(folder, name, String(e).slice(0, 200)); }
    await page.close();
  }
}
await browser.close();
server.close();
console.log('done', outDir);
