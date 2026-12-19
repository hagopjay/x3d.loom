// node run-tests.js [--no-xite] [--webgl2] [--babylon babylon.js] NODE...  -> prints one JSON line {env, results:{NODE:{ok, ours, xite, msg, gaps}}}
// Every node has fixtures/NODE.x3d and fixtures/NODE.test.json. The same spec runs in two engines through the SAI both expose:
//   ours  = the reader + SAI shim of x3d.webgpu (headless: no Babylon for mode "events"; mode "scene" adds the Babylon body on SwiftShader WebGPU)
//   xite  = X_ITE ($XITE_DIR, default /tmp/bb/xite/package/dist), the oracle, WebGL2 on SwiftShader
// Spec: {node, mode, steps:[{set:[def,field,value,type?]}, {expect:[def,field,value]}, {event:[def,field,value]}, {noevent:[def,field]}], gaps:[...], xite:false to skip}
// Values: numbers, booleans, strings, arrays; "$time" matches any epoch-scale time. Floats compare at 1e-5.
const fs = require('fs'), path = require('path'), http = require('http');
const BR = path.resolve(__dirname, '..'), SRC = path.resolve(BR, '..', 'demo', 'src');
const args = process.argv.slice(2); const noXite = args.includes('--no-xite');
// --webgl2: the scene tests run the Babylon body on its WebGL2 backend (src/webgl2.js translates the body's WGSL to GLSL), the lane x3d.babylonjs needs
const webgl2 = args.includes('--webgl2');
const bi = args.indexOf('--babylon'); const babylon = bi >= 0 ? args.splice(bi, 2)[1] : (process.env.BABYLON_JS || '/tmp/bb/t/package/babylon.js');
const si = args.indexOf('--shots'); const shotsDir = si >= 0 ? args.splice(si, 2)[1] : process.env.BRIDGE_SHOTS || null;
const names = args.filter((a) => !a.startsWith('--'));
const XITE_DIR = process.env.XITE_DIR || '/tmp/bb/xite/package/dist';

const bundle = require('./bundle.js');
const AUDIO_JS = fs.readFileSync(path.join(__dirname, 'audio-probe.js'), 'utf8');     // Web Audio signal probes (tap / sig / fsig), see the header of that file

// --shots DIR (or BRIDGE_SHOTS) keeps every named shot of a scene test as NODE.name.ours.png / .xite.png and a side by side NODE.name.png (ours | X_ITE).
// A spec's "compare": {name: {iou, mad, fg}} turns the two pictures of a named shot into numbers and fails the node when they miss the bounds:
//   fg    mask of pixels that differ from the picture's own corner pixel by more than 24 in some channel (silhouette of what is drawn), iou = |A and B| / |A or B| of the two masks
//   mad   mean absolute difference of R, G, B over the whole picture (0..255);  fgMean  mean colour of the pixels in both masks, per engine
//   dilate d widens both masks by d pixels before iou (thin lines differ by a pixel or two between engines); cover = share of each engine's drawn pixels within d px of the other's; bbox = bounding box of the mask, bounds in px
//   count [lo, hi]: ours / X_ITE drawn-pixel ratio must lie in the range (random scenes: particles)
//   region [x, y, w, h] restricts every number to a box
//   tone (spec key, not in compare): the body's tone map for the run, 'none' to compare lighting without the neutral tone curve (default 'neutral'; X_ITE 16.6.0 draws with none)
const METRICS = async ([a, b, opt]) => {
  const dec = async (u) => { const im = new Image(); im.src = u; await im.decode(); const c = document.createElement('canvas'); c.width = im.width; c.height = im.height; const g = c.getContext('2d'); g.drawImage(im, 0, 0); return g.getImageData(0, 0, im.width, im.height); };
  const A = await dec(a), B = await dec(b); if (A.width !== B.width || A.height !== B.height) return { error: 'size ' + A.width + 'x' + A.height + ' vs ' + B.width + 'x' + B.height };
  const W = A.width, H = A.height, rg = (opt && opt.region) || [0, 0, W, H], thr = (opt && opt.thr) || 24;
  const bgOf = (I) => { const p = (opt && opt.bg) || [0, 0]; const k = (p[1] * W + p[0]) * 4; return [I.data[k], I.data[k + 1], I.data[k + 2]]; };
  const bA = bgOf(A), bB = bgOf(B), dil = (opt && opt.dilate) || 0, mkA = new Uint8Array(W * H), mkB = new Uint8Array(W * H); let sad = 0, sse = 0, n = 0, na = 0, nb = 0; const mA = [0, 0, 0], mB = [0, 0, 0];
  const box = (m) => { const o = new Uint8Array(W * H); for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) if (m[y * W + x]) for (let dy = -dil; dy <= dil; dy++) for (let dx = -dil; dx <= dil; dx++) { const yy = y + dy, xx = x + dx; if (yy >= 0 && yy < H && xx >= 0 && xx < W) o[yy * W + xx] = 1; } return o; };
  const bb = (m) => { let x0 = W, y0 = H, x1 = -1, y1 = -1; for (let y = rg[1]; y < rg[1] + rg[3]; y++) for (let x = rg[0]; x < rg[0] + rg[2]; x++) if (m[y * W + x]) { if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; } return x1 < 0 ? null : [x0, y0, x1, y1]; };
  for (let y = rg[1]; y < rg[1] + rg[3]; y++) for (let x = rg[0]; x < rg[0] + rg[2]; x++) {
    const k = (y * W + x) * 4; let fa = false, fb = false;
    for (let c = 0; c < 3; c++) { const d = A.data[k + c] - B.data[k + c]; sad += Math.abs(d); sse += d * d; if (Math.abs(A.data[k + c] - bA[c]) > thr) fa = true; if (Math.abs(B.data[k + c] - bB[c]) > thr) fb = true; }
    n++; if (fa) { na++; mkA[y * W + x] = 1; for (let c = 0; c < 3; c++) mA[c] += A.data[k + c]; } if (fb) { nb++; mkB[y * W + x] = 1; for (let c = 0; c < 3; c++) mB[c] += B.data[k + c]; }
  }
  const dA = dil ? box(mkA) : mkA, dB = dil ? box(mkB) : mkB; let inter = 0, uni = 0, hitA = 0, hitB = 0;      // iou on the (dilated) masks; cover = share of each engine's drawn pixels that lie within dilate px of the other's
  for (let i = 0; i < W * H; i++) { if (dA[i] && dB[i]) inter++; if (dA[i] || dB[i]) uni++; if (mkA[i] && dB[i]) hitA++; if (mkB[i] && dA[i]) hitB++; }
  const r1 = (v) => Math.round(v * 100) / 100, mse = sse / (3 * n);
  return { iou: uni ? r1(inter / uni) : 1, coverOurs: na ? r1(hitA / na) : 1, coverXite: nb ? r1(hitB / nb) : 1, bboxOurs: bb(mkA), bboxXite: bb(mkB), nOurs: na, nXite: nb, fgFracOurs: r1(na / n), fgFracXite: r1(nb / n), mad: r1(sad / (3 * n)), psnr: mse ? r1(10 * Math.log10(255 * 255 / mse)) : 99, fgMeanOurs: mA.map((v) => Math.round(na ? v / na : 0)), fgMeanXite: mB.map((v) => Math.round(nb ? v / nb : 0)), bgOurs: bA, bgXite: bB };
};
const SIDE = async ([a, b]) => { const dec = async (u) => { const im = new Image(); im.src = u; await im.decode(); return im; }; const A = await dec(a), B = await dec(b); const c = document.createElement('canvas'); c.width = A.width + B.width + 4; c.height = Math.max(A.height, B.height); const g = c.getContext('2d'); g.fillStyle = '#f0f'; g.fillRect(0, 0, c.width, c.height); g.drawImage(A, 0, 0); g.drawImage(B, A.width + 4, 0); return c.toDataURL('image/png'); };

// A local-only run is useful, but a missing reference engine must never look like a comparison pass.
// xiteDisagrees documents an assertion disagreement; it cannot excuse an engine that threw or did not run.
function verdict(r, spec, skipXite, pageErrors = []) {
  r.comparison = spec.xite === false ? 'not-applicable' : skipXite ? 'skipped' :
    r.xiteOk === undefined ? 'unavailable' : r.xiteOk ? 'passed' : 'failed';
  const required = spec.xite !== false && !skipXite;
  const disagreement = r.xiteOk === false && !r.xiteError && typeof spec.xiteDisagrees === 'string' && spec.xiteDisagrees.trim();
  r.ok = r.oursOk === true && (!required || r.xiteOk === true || !!disagreement) && !pageErrors.length;
  r.msg = pageErrors.length ? 'page errors during the test' : required && r.xiteOk === undefined ? 'X_ITE required but unavailable; set XITE_DIR or explicitly use --no-xite' :
    r.xiteError ? 'X_ITE could not execute the test' : disagreement ? 'X_ITE differs (' + spec.xiteDisagrees + ')' :
    r.xiteOk === false && r.oursOk ? 'X_ITE disagrees with the spec: check the spec' : '';
  if (pageErrors.length) r.pageErrors = pageErrors.slice();
  return r;
}

// ---- the runner both pages share: it only uses the SAI ---------------------------------------------------------------------------------
const RUNNER = `
${AUDIO_JS}
const plain = (v) => {
  if (v === null || v === undefined) return null;
  if (typeof v !== 'object') return v;
  if (Array.isArray(v) || (typeof v.length === 'number' && typeof v !== 'string' && !('x' in v))) return Array.from(v, plain);
  if ('angle' in v && 'x' in v) return [v.x, v.y, v.z, v.angle];
  if ('w' in v && 'x' in v) return [v.x, v.y, v.z, v.w];
  if ('z' in v && 'x' in v) return [v.x, v.y, v.z];
  if ('y' in v && 'x' in v) return [v.x, v.y];
  if ('r' in v && 'a' in v) return [v.r, v.g, v.b, v.a];
  if ('r' in v && 'g' in v) return [v.r, v.g, v.b];
  return v.getNodeName ? '[node ' + v.getNodeName() + ']' : String(v);
};
const close = (a, b) => {
  if (b === '$any') return true;
  if (b === '$time') return typeof a === 'number' && isFinite(a) && a > 1e9;
  if (typeof b === 'number' && typeof a === 'number') return Math.abs(a - b) <= 1e-5 * Math.max(1, Math.abs(b));
  if (Array.isArray(b)) { if (Array.isArray(a) && a.length !== b.length) { const fl = (x) => (Array.isArray(x) ? x.flatMap(fl) : [x]), fa = fl(a), fb = fl(b); return fa.length === fb.length && fb.every((x, i) => close(fa[i], x)); }   // a list of points and the same points flat (a double list is flat in the reader) are the same list
    return Array.isArray(a) && a.length === b.length && b.every((x, i) => close(a[i], x)); }
  return a === b;
};
const show = (v) => JSON.stringify(v);
async function runSpec(eng, spec, xml) {
  if (!Array.isArray(spec.steps) || !spec.steps.length) throw new Error('test spec requires at least one step');
  const out = { ok: true, steps: 0, fails: [], recorded: [], map: {}, shots: {} }; const X = window.X3D;
  const scene = await eng.open(xml); const nodes = {}; const events = {};
  const node = (d) => (nodes[d] ||= scene.getNamedNode(d));
  const conv = (t, v) => {
    if (!t) return v;
    switch (t) {
      case 'SFVec2f': return new X.SFVec2f(...v); case 'SFVec3f': return new X.SFVec3f(...v); case 'SFRotation': return new X.SFRotation(...v); case 'SFColor': return new X.SFColor(...v); case 'SFColorRGBA': return new X.SFColorRGBA(...v); case 'SFVec4f': return new X.SFVec4f(...v);
      case 'SFVec3d': return X.SFVec3d ? new X.SFVec3d(...v) : v; case 'SFVec2d': return X.SFVec2d ? new X.SFVec2d(...v) : v;   // a double vector must be built for X_ITE (a plain list there becomes NaN and the shape vanishes)
      case 'MFVec3f': return new X.MFVec3f(...v.map((a) => new X.SFVec3f(...a))); case 'MFVec2f': return new X.MFVec2f(...v.map((a) => new X.SFVec2f(...a)));
      case 'MFVec3d': return eng.name === 'ours' ? Float32Array.from(v.flat()) : new X.MFVec3d(...v.map((a) => new X.SFVec3d(...a)));   // the reader keeps double lists flat
      case 'MFFloat': return new X.MFFloat(...v); case 'MFBool': return eng.name === 'ours' ? v : new X.MFBool(...v); case 'MFInt32': return new X.MFInt32(...v); case 'MFString': return new X.MFString(...v);
      default: return v;
    }
  };
  // curve: the events a field raises with their time, from the moment the node's isActive went true (the follower's start), so a run on a virtual clock and one on the real clock can be laid side by side
  const curves = {};
  for (const s of spec.steps) if (s.curve) {
    const [d, f, name] = s.curve; if (curves[name]) continue; const c = (curves[name] = { t0: null, pts: [] }), tNow = () => (eng.now ? eng.now() : performance.now() / 1000);
    node(d).addFieldCallback('cA' + name, 'isActive', (v) => { if (plain(v) === true) { c.t0 = tNow(); c.pts = []; } });
    node(d).addFieldCallback('cB' + name, f, (v) => { if (c.t0 !== null) c.pts.push([tNow() - c.t0, plain(v)]); });
  }
  for (const s of spec.steps) for (const k of ["event", "noevent", "atleast", "trace"]) if (s[k]) {
    const [d, f] = s[k], key = d + '.' + f;
    if (!events[key]) { events[key] = []; node(d).addFieldCallback('w' + key, f, (v) => events[key].push(plain(v))); }
  }
  for (const [i, s] of spec.steps.entries()) {
    if (s.only && s.only !== eng.name) continue;     // a step that only one engine can take (X_ITE waits for every resource before it hands the world over)
    if (s.backend && eng.name === 'ours' && s.backend !== (window.__BACKEND || 'webgpu')) continue;     // a step our body takes on one backend only (a GLSL ComposedShader runs as written on WebGL2; WebGPU needs a WGSL port)
    out.steps++;
    const fail = (m) => { out.ok = false; out.fails.push('step ' + (i + 1) + ': ' + m); };
    try {
      if (s.set) { for (const k in events) events[k].length = 0; const [d, f, v0, t] = s.set; const v = v0 === '$now' ? performance.timeOrigin / 1000 + performance.now() / 1000 : v0; await eng.apply(() => { node(d)[f] = conv(t, v); }); }
      else if (s.settle) await eng.settle(s.settle);
      else if (s.expect) { const [d, f, v] = s.expect; const a = plain(node(d)[f]); if (!close(a, v)) fail(d + '.' + f + ' is ' + show(a) + ', expected ' + show(v)); }
      else if (s.event) { const [d, f, v] = s.event; const l = events[d + '.' + f]; if (v === '$any') out.recorded.push(l.length === 1 ? l[0] : l); if (l.length !== 1) fail(d + '.' + f + ' fired ' + l.length + ' times (' + show(l) + '), expected 1'); else if (!close(l[0], v)) fail(d + '.' + f + ' event ' + show(l[0]) + ', expected ' + show(v)); }
      else if (s.between) { const [d, f, lo, hi] = s.between; const a = plain(node(d)[f]); if (!(a > lo && a < hi)) fail(d + '.' + f + ' is ' + show(a) + ', expected between ' + lo + ' and ' + hi); }
      else if (s.near) { const [d, f, v, tol] = s.near; const a = plain(node(d)[f]); if (!(Math.abs(a - v) <= tol)) fail(d + '.' + f + ' is ' + show(a) + ', expected ' + v + ' within ' + tol); }
      else if (s.nearv) { const [d, f, v, tol] = s.nearv; const fl = (x) => (Array.isArray(x) ? x.flatMap(fl) : [x]); const a = fl(plain(node(d)[f])), vv = fl(v); if (!(a.length === vv.length && vv.every((x, i) => Math.abs(a[i] - x) <= tol))) fail(d + '.' + f + ' is ' + show(a) + ', expected ' + show(v) + ' within ' + tol); }
      else if (s.js) { const [code, v] = s.js; const got = await new Function('return (' + code + ')')(); if (v === '$any') out.recorded.push(got); if (!close(got, v)) fail('js ' + show(got) + ', expected ' + show(v)); }
      else if (s.jsn) { const [code, v] = s.jsn; const got = await new Function('node', 'plain', 'X', 'eng', 'return (' + code + ')')(node, plain, X, eng); if (v === '$any') out.recorded.push(got); if (!close(got, v)) fail('jsn ' + show(got) + ', expected ' + show(v)); }     // like js, with the test's node lookup (node('DEF')), the value converter (plain), the SAI namespace and the engine record (eng.name 'ours' | 'xite') in scope
      else if (s.jsmap) { const [code, name] = s.jsmap; out.map[name] = await new Function('node', 'plain', 'X', 'eng', 'return (' + code + ')')(node, plain, X, eng); }     // the value the code returns, stored under a name for the spec's agree list (numbers, flat or nested lists)
      else if (s.px) { const [x, y, v, tol] = s.px; const im = new Image(); im.src = eng.name === 'ours' ? await window.__bodyShot() : 'data:image/png;base64,' + await window.__pxraw(x, y); await im.decode(); const c = document.createElement('canvas'); c.width = im.width; c.height = im.height; const g = c.getContext('2d'); g.drawImage(im, 0, 0); const a = Array.from(g.getImageData(eng.name === 'ours' ? x : 0, eng.name === 'ours' ? y : 0, 1, 1).data).slice(0, 3); if (v === '$any') out.recorded.push(a); else if (!(a.every((q, i) => Math.abs(q - v[i]) <= (tol ?? 24)))) fail('px ' + x + ',' + y + ' is ' + show(a) + ', expected ' + show(v) + ' within ' + (tol ?? 24)); }
      else if (s.shot) { const pic = eng.name === 'ours' ? await window.__bodyShot() : 'data:image/png;base64,' + await window.__shotraw(); if (typeof s.shot === 'string') out.shots[s.shot] = pic; else out.recorded.push(pic); }   // a whole 320 x 240 picture; a named shot is kept for --shots and the "compare" metrics, a numbered one goes to recorded (demo pages)
      else if (s.setnode) { const [d, f, d2] = s.setnode; await eng.apply(() => { node(d)[f] = node(d2); }); }
      else if (s.setnodes) { const [d, f, ds] = s.setnodes; await eng.apply(() => { node(d)[f] = ds.map((x) => node(x)); }); }     // an MFNode input such as addChildren with the nodes of these DEFs
      else if (s.wait) await new Promise((r) => setTimeout(r, s.wait * 1000));
      else if (s.key) { await window.__key(...s.key); await eng.settle(0.1); }
      else if (s.mouse) { await window.__mouse(...s.mouse); await eng.settle(0.15); }
      else if (s.record) { const [d, f, name] = s.record; out.map[name] = plain(node(d)[f]); }
      else if (s.curve) { out.map[s.curve[2]] = { t0: curves[s.curve[2]].t0, pts: curves[s.curve[2]].pts.slice() }; }     // the sampled curve so far (agree with {curve: tol} compares the two engines at the same elapsed times)
      else if (s.trace) { const [d, f, name] = s.trace; out.map[name] = events[d + '.' + f].slice(); }     // every event the field has raised since the last set or reset, in order (compare with agree)
      else if (s.reset) { for (const k in events) events[k].length = 0; }
      else if (s.atleast) { const [d, f, n] = s.atleast; const l = events[d + '.' + f]; if (l.length < n) fail(d + '.' + f + ' fired ' + l.length + ' times, expected at least ' + n); }
      else if (s.noevent) { const [d, f] = s.noevent; const l = events[d + '.' + f]; if (l.length) fail(d + '.' + f + ' fired ' + show(l) + ', expected nothing'); }
      else if (s.tap || s.untap || s.sig || s.fsig || s.amap || s.close || s.bytemap) await window.AUD.step(eng, s, out, fail, scene);     // Web Audio signal probes
      else fail('unknown or empty test step');
    } catch (e) { fail('threw ' + String(e).slice(0, 160)); }
  }
  for (const k of Object.keys(window.AUD.taps)) await window.AUD.step(eng, { untap: k }, out, () => {}, scene);
  return out;
}
`;
const PAGE_OURS = `<!doctype html><meta charset=utf-8><body><script src="/bundle.js"></script><script>${RUNNER}
let ts = performance.timeOrigin / 1000 + performance.now() / 1000;
window.runOurs = async (spec, xml) => (window.__R && (__R.bridge.allowScripts = spec.scripts !== false), runSpec({ name: 'ours',
  open: async (x) => { const sc = await X3DSAI.B.createX3DFromString(x); return sc; },
  now: () => ts,
  apply: async (fn) => { __events.begin(ts += 0.05); fn(); __events.drain(); },
  settle: async (dt) => { const sc = X3DSAI.B.currentScene, steps = Math.max(1, Math.round((dt || 0.05) / 0.05));
    for (let i = 0; i < steps; i++) { __events.begin(ts += 0.05); for (const n of (window.__worlds || [])) for (const t of n.nodes) if (t.type === 'TimeSensor') __R.tickTimeSensor(t, ts); __events.drain(); } },
}, spec, xml));
</script>`;
const PAGE_XITE = `<!doctype html><meta charset=utf-8><link rel=stylesheet href="/x_ite/x_ite.css"><body><x3d-canvas id=c style="width:64px;height:64px"></x3d-canvas><script src="/x_ite/x_ite.min.js"></script><script>${RUNNER}
window.runXite = async (spec, xml) => { const b = X3D.getBrowser('#c'); await b.loadComponents?.(b.getProfile ? b.getProfile('Full') : undefined).catch(() => {});
  return runSpec({ name: 'xite',
    open: async (x) => { const sc = await b.createX3DFromString(x); await b.replaceWorld(sc); await b.nextFrame(); return sc; },
    apply: async (fn) => { fn(); await b.nextFrame(); await b.nextFrame(); },
    settle: async (dt) => { await new Promise((r) => setTimeout(r, (dt || 0.05) * 1000)); await b.nextFrame(); },
  }, spec, xml); };
window.xiteInfo = () => ({ name: X3D.getBrowser('#c').name, version: X3D.getBrowser('#c').version });
</script>`;

const PAGE_OURS_SCENE = `<!doctype html><meta charset=utf-8><body style="margin:0;background:#000"><canvas id=c width=320 height=240 style="width:320px;height:240px;display:block"></canvas><script src="/babylon.js"></script><script src="/bundle-body.js"></script><script>${RUNNER}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
window.sceneReady = (async () => { const body = new Body(document.getElementById('c'), { backend: window.__BACKEND || 'webgpu', onNote: (m) => (window.__notes = window.__notes || []).push(m) }); await body.init(); X3DSAI.setBody(body); window.__body = body; })();
window.__bodyShot = async () => {
  const b = window.__body, sc = b.scene, cams = sc.activeCameras && sc.activeCameras.length > 1 ? sc.activeCameras.slice() : null;
  const shot = (cam) => BABYLON.Tools.CreateScreenshotUsingRenderTargetAsync(b.engine, cam, { width: 320, height: 240 });
  if (!cams) return shot(sc.activeCamera);
  /* several layer cameras: Babylon draws them one over the other on the canvas; a render target holds one camera, so each is shot alone (later layers on a clear background) and the pictures are stacked in order */
  const cv = document.createElement('canvas'); cv.width = 320; cv.height = 240; const g = cv.getContext('2d'), keep = sc.clearColor.clone(), keepA = sc.activeCameras;
  try {
    for (let i = 0; i < cams.length; i++) {
      sc.clearColor.a = i ? 0 : keep.a; sc.activeCameras = [cams[i]];
      const im = new Image(); im.src = await shot(cams[i]); await im.decode(); g.drawImage(im, 0, 0);
    }
  } finally { sc.clearColor.copyFrom(keep); sc.activeCameras = keepA; }
  return cv.toDataURL('image/png');
};
window.runScene = async (spec, xml) => { await window.sceneReady; if (window.__R) __R.bridge.allowScripts = spec.scripts !== false; window.__body.setTone(spec.tone || 'neutral'); return runSpec({ name: 'ours',
  open: async (x) => { const sc = await X3DSAI.B.createX3DFromString(x); await X3DSAI.B.replaceWorld(sc); await X3DSAI.B.nextFrame(); await X3DSAI.B.nextFrame(); return sc; },
  apply: async (fn) => { fn(); await X3DSAI.B.nextFrame(); await X3DSAI.B.nextFrame(); },
  settle: async (dt) => { await sleep((dt || 0.05) * 1000); await X3DSAI.B.nextFrame(); },
  audioCtx: () => __bridge.audio.ctx(),
  audioNode: (def, kind) => { const n = __worlds[__worlds.length - 1].nodes.find((q) => q.def === def); const a = n && n._au; return a && (kind === 'in' ? a.in : kind === 'proc' ? a.proc : a.out); },
}, spec, xml); };
</script>`;
const PAGE_XITE_SCENE = `<!doctype html><meta charset=utf-8><link rel=stylesheet href="/x_ite/x_ite.css"><body style="margin:0"><x3d-canvas id=c style="width:320px;height:240px;display:block"></x3d-canvas><script src="/x_ite/x_ite.min.js"></script><script>${RUNNER}
window.runScene = async (spec, xml) => { const b = X3D.getBrowser('#c'); try { b.setBrowserOption('Notifications', false); b.setBrowserOption('Timings', false); } catch (e) { /* the Loading done toast of X_ITE was drawn into the picture of every fixture that loads an image */ } await b.loadComponents?.(b.getProfile ? b.getProfile('Full') : undefined).catch(() => {});     // the external components (Layout needs Text's classes) are loaded up front, as in the event runner
  return runSpec({ name: 'xite',
    open: async (x) => { const sc = await b.createX3DFromString(x); await b.replaceWorld(sc); await b.nextFrame(); await b.nextFrame(); return sc; },
    apply: async (fn) => { fn(); await b.nextFrame(); await b.nextFrame(); },
    settle: async (dt) => { await new Promise((r) => setTimeout(r, (dt || 0.05) * 1000)); await b.nextFrame(); },
    audioCtx: () => b.getAudioContext(),
    audioNode: (def, kind, sc) => { const n = sc.getNamedNode(def).getValue(); return kind === 'in' ? n.getAudioDestination() : kind === 'proc' ? (n.getSoundProcessor ? n.getSoundProcessor() : null) : (n.getSoundDestination ? n.getSoundDestination() : n.getAudioSource()); },
  }, spec, xml); };
window.xiteInfo = () => ({ name: X3D.getBrowser('#c').name, version: X3D.getBrowser('#c').version });
</script>`;
const MICFIX = () => {
  // the browser's capture processing (noise suppression, gain control) eats a steady test tone within seconds (0.44 -> 0.04 rms in 3 s); the rig switches it off for both engines so the microphone level can be compared
  if (navigator.mediaDevices && navigator.mediaDevices.getUserMedia) { const g = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices); navigator.mediaDevices.getUserMedia = (c) => g(c && c.audio ? { ...c, audio: Object.assign({}, c.audio === true ? {} : c.audio, { echoCancellation: false, noiseSuppression: false, autoGainControl: false }) } : c); }
};
const STUB = () => {   // as the earlier port harnesses do: headless WebGPU draws into an offscreen texture, frames paced at 300 ms
  window.requestAnimationFrame = (cb) => setTimeout(() => cb(performance.now()), 300);
  const o = HTMLCanvasElement.prototype.getContext;
  HTMLCanvasElement.prototype.getContext = function (t, op) { if (t !== 'webgpu') return o.call(this, t, op); const canvas = this;
    const ctx = { _t: null, _d: null, _f: 'bgra8unorm', canvas, configure(c) { this._d = c.device; this._f = c.format; }, unconfigure() {},
      getCurrentTexture() { const w = canvas.width, h = canvas.height; if (!this._t || this._t.width !== w || this._t.height !== h) { this._t = this._d.createTexture({ size: [w, h], format: this._f, usage: GPUTextureUsage.RENDER_ATTACHMENT | GPUTextureUsage.COPY_SRC | GPUTextureUsage.TEXTURE_BINDING }); } return this._t; } };
    return ctx; };
};

// A deterministic microphone for the headless browser: --use-fake-device-for-media-stream with a 1 kHz sine at amplitude 0.5 (16 bit mono, 48 kHz, 2 s, looped) as the fake capture file.
function fakeMic() {
  const sr = 48000, n = sr * 2, b = Buffer.alloc(44 + n * 2);
  b.write('RIFF', 0); b.writeUInt32LE(36 + n * 2, 4); b.write('WAVEfmt ', 8); b.writeUInt32LE(16, 16); b.writeUInt16LE(1, 20); b.writeUInt16LE(1, 22); b.writeUInt32LE(sr, 24); b.writeUInt32LE(sr * 2, 28); b.writeUInt16LE(2, 32); b.writeUInt16LE(16, 34); b.write('data', 36); b.writeUInt32LE(n * 2, 40);
  for (let i = 0; i < n; i++) b.writeInt16LE(Math.round(0.5 * 32767 * Math.sin(2 * Math.PI * 1000 * i / sr)), 44 + i * 2);
  const f = path.join(require('os').tmpdir(), 'bridge-fake-mic-1khz.wav'); fs.writeFileSync(f, b); return f;
}

function serve(files) {
  const mime = { '.js': 'text/javascript', '.css': 'text/css', '.html': 'text/html', '.json': 'application/json', '.wasm': 'application/wasm', '.png': 'image/png', '.svg': 'image/svg+xml', '.woff2': 'font/woff2' };
  return new Promise((res) => { const s = http.createServer((q, r) => {
    const u = decodeURIComponent(q.url.split('?')[0]);
    if (u === '/clip.webm') { r.setHeader('content-type', 'video/webm'); r.setHeader('cache-control', 'no-store'); return fs.createReadStream(path.join(BR, 'fixtures', 'assets', 'clip.webm')).pipe(r); }
    if (u === '/px.png' || u === '/slow.png') { const png = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==', 'base64'); r.setHeader('content-type', 'image/png'); r.setHeader('cache-control', 'no-store'); return u === '/px.png' ? r.end(png) : setTimeout(() => r.end(png), 2500); }
    if (files[u] !== undefined) { r.setHeader('content-type', mime[path.extname(u)] || 'text/html'); return r.end(files[u]); }
    if (u.startsWith('/x_ite/')) { const f = path.join(XITE_DIR, u.slice(7)); if (fs.existsSync(f) && fs.statSync(f).isFile()) { r.setHeader('content-type', mime[path.extname(f)] || 'application/octet-stream'); return fs.createReadStream(f).pipe(r); } }
    r.statusCode = 404; r.end('no');
  }).listen(0, () => res(s)); });
}

async function main() {
  if (!names.length) throw new Error('name at least one fixture to test');
  const { chromium } = require('playwright');
  // Event-only tests need neither the Babylon distribution nor a GPU body.
  const files = { '/bundle.js': bundle('reader'), '/bundle-body.js': bundle('body'), '/ours.html': PAGE_OURS, '/xite.html': PAGE_XITE, '/ours-scene.html': PAGE_OURS_SCENE, '/xite-scene.html': PAGE_XITE_SCENE };
  const server = await serve(files), base = 'http://localhost:' + server.address().port;
  let b;
  try {
  b = await chromium.launch({ executablePath: process.env.CHROMIUM_EXECUTABLE || undefined, args: ['--autoplay-policy=no-user-gesture-required', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream', '--use-file-for-fake-audio-capture=' + fakeMic(), '--enable-unsafe-webgpu', '--no-sandbox', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--use-webgpu-adapter=swiftshader'] });
  const env = { chromium: b.version(), ours: 'x3d.webgpu reader + SAI shim, headless, bundle sha ' + require('crypto').createHash('sha256').update(files['/bundle.js']).digest('hex').slice(0, 12) };
  const results = {};
  const newPage = async () => { const pg = await b.newPage(); await pg.addInitScript(MICFIX); return pg; };
  const po = await newPage(), errs = []; po.on('pageerror', (e) => errs.push(e.message.slice(0, 200)));
  await po.goto(base + '/ours.html');
  let px = null;
  if (!noXite && fs.existsSync(path.join(XITE_DIR, 'x_ite.min.js'))) { px = await newPage(); px.on('pageerror', (e) => errs.push('xite: ' + e.message.slice(0, 160))); await px.goto(base + '/xite.html'); await px.waitForFunction(() => window.X3D && X3D.getBrowser('#c'), null, { timeout: 60000 }).catch(() => {}); env.xite = 'X_ITE ' + (await px.evaluate(() => window.xiteInfo && window.xiteInfo().version).catch(() => '?')) + ' (WebGL2, SwiftShader)'; }
  else env.xite = noXite ? 'skipped (--no-xite)' : 'not found at ' + XITE_DIR;
  const startupErrors = errs.slice();
  let pos = null, pxs = null, mp = null;
  const mouseFor = async (pg) => { await pg.exposeFunction('__mouse', async (k, x, y) => { if (k === 'move') await pg.mouse.move(x, y, { steps: 6 }); else if (k === 'down') { await pg.mouse.move(x, y); await pg.mouse.down(); } else if (k === 'up') { await pg.mouse.move(x, y, { steps: 6 }); await pg.mouse.up(); } }); };
  // px: the composited colour of one canvas pixel, from a 1 x 1 page screenshot decoded in the page; the same route for both engines
  const pxFor = async (pg) => { await pg.exposeFunction('__shotraw', async () => (await pg.screenshot({ clip: { x: 0, y: 0, width: 320, height: 240 }, type: 'png' })).toString('base64')); return pxFor0(pg); };
  const pxFor0 = async (pg) => pg.exposeFunction('__pxraw', async (x, y) => (await pg.screenshot({ clip: { x, y, width: 1, height: 1 }, type: 'png' })).toString('base64'));
  const keyFor = async (pg) => pg.exposeFunction('__key', async (k, a) => {
    if (k === 'focus') { await pg.evaluate(() => document.getElementById('c').focus()); if (!(await pg.evaluate(() => document.activeElement && document.activeElement.id === 'c'))) await pg.mouse.click(4, 4); }
    else if (k === 'down') await pg.keyboard.down(a); else if (k === 'up') await pg.keyboard.up(a); else if (k === 'press') await pg.keyboard.press(a); else if (k === 'type') await pg.keyboard.type(a);
  });
  async function scenePages(needX) {
    if (!files['/babylon.js']) files['/babylon.js'] = fs.readFileSync(babylon, 'utf8');
    if (!pos) { pos = await newPage(); pos.on('pageerror', (e) => errs.push('scene: ' + e.message.slice(0, 200))); if (webgl2) await pos.addInitScript(() => { window.__BACKEND = 'webgl2'; }); else await pos.addInitScript(STUB); await mouseFor(pos); await pxFor(pos); await keyFor(pos); await pos.goto(base + '/ours-scene.html'); env.babylon = await pos.evaluate(() => window.sceneReady.then(() => BABYLON.Engine.Version)); env.backend = await pos.evaluate(() => window.sceneReady.then(() => (window.__body.backendKind || 'WebGPU') + (window.__body.engine.isWebGPU ? '' : ' (WGSL translated to GLSL)'))); }
    if (needX && !pxs && fs.existsSync(path.join(XITE_DIR, 'x_ite.min.js'))) { pxs = await newPage(); pxs.on('pageerror', (e) => errs.push('xite scene: ' + e.message.slice(0, 160))); await mouseFor(pxs); await pxFor(pxs); await keyFor(pxs); await pxs.goto(base + '/xite-scene.html'); await pxs.waitForFunction(() => window.X3D && X3D.getBrowser('#c'), null, { timeout: 60000 }).catch(() => {}); }
  }
  for (const n of names) {
    const errorStart = errs.length;
    const fx = path.join(BR, 'fixtures', n + '.x3d'), ts = path.join(BR, 'fixtures', n + '.test.json');
    if (!fs.existsSync(fx) || !fs.existsSync(ts)) { results[n] = { ok: false, msg: 'missing fixture or test spec' }; continue; }
    const xml = fs.readFileSync(fx, 'utf8'), spec = JSON.parse(fs.readFileSync(ts, 'utf8'));
    if (spec.mode && !['events', 'scene'].includes(spec.mode)) throw new Error(n + ': unsupported test mode ' + spec.mode);
    const scene = spec.mode === 'scene';
    if (scene) await scenePages(!noXite && spec.xite !== false);
    const P = scene ? pos : po, PX = noXite || spec.xite === false ? null : scene ? pxs : px, fnO = scene ? 'runScene' : 'runOurs', fnX = scene ? 'runScene' : 'runXite';
    const r = { ok: false, ours: '?', xite: PX ? '?' : spec.xite === false ? 'not applicable (fixture)' : noXite ? 'skipped (--no-xite)' : 'unavailable' };
    try { const o = await P.evaluate(([f, s, x]) => window[f](s, x), [fnO, spec, xml]); r.map = o.map; r.shotsOurs = o.shots; r.ours = o.ok ? `pass ${o.steps}/${o.steps}` : 'FAIL ' + o.fails.join(' | '); r.oursOk = o.ok; if (o.recorded.length) r.recordedOurs = o.recorded; } catch (e) { r.ours = 'ERROR ' + String(e).slice(0, 200); r.oursOk = false; }
    if (PX && spec.xite !== false) { try { const o = await PX.evaluate(([f, s, x]) => window[f](s, x), [fnX, spec, xml]); r.mapX = o.map; r.shotsXite = o.shots; r.xite = o.ok ? `pass ${o.steps}/${o.steps}` : 'FAIL ' + o.fails.join(' | '); r.xiteOk = o.ok; if (o.recorded.length) r.recordedXite = o.recorded; } catch (e) { r.xite = 'ERROR ' + String(e).slice(0, 200); r.xiteOk = false; r.xiteError = true; } }
    if (o_shots(r)) { const sh = o_shots(r); r.visual = {};
      for (const name of Object.keys(sh.ours)) {
        if (shotsDir) { fs.mkdirSync(shotsDir, { recursive: true }); const wr = (suffix, u) => fs.writeFileSync(path.join(shotsDir, `${n}.${name}${suffix}.png`), Buffer.from(u.split(',')[1], 'base64')); wr('.ours', sh.ours[name]); if (sh.xite[name]) { wr('.xite', sh.xite[name]); wr('', await (mp ||= await newPage()).evaluate(SIDE, [sh.ours[name], sh.xite[name]])); } else wr('', sh.ours[name]); }
        const want = spec.compare && spec.compare[name];
        if (sh.xite[name] && (want || shotsDir)) {
          const m = await (mp ||= await newPage()).evaluate(METRICS, [sh.ours[name], sh.xite[name], want]); r.visual[name] = m;
          if (want && m.error) { r.oursOk = false; r.ours += ` | compare ${name}: ${m.error}`; }
          else if (want) { const bad = judgeVisual(m, want); if (bad.length) { r.oursOk = false; r.ours += ` | compare ${name}: ${bad.join('; ')}`; } }
        }
      }
      if (!Object.keys(r.visual).length) delete r.visual; }
    delete r.shotsOurs; delete r.shotsXite;
    if (r.map && r.mapX) for (const [name, tol, opt] of spec.agree || []) {
      if (opt && opt.curve) {   // sampled curves: every X_ITE sample (elapsed seconds, value) against ours interpolated at the same elapsed time; max absolute difference <= tol
        const A = (r.map[name] || {}).pts || [], C = (r.mapX[name] || {}).pts || [], fl = (x) => (Array.isArray(x) ? x.flatMap(fl) : [x]);
        const at = (t) => { if (!A.length || t < A[0][0] - 1e-9 || t > A[A.length - 1][0] + 1e-9) return null; let i = 0; while (i < A.length - 1 && A[i + 1][0] < t) i++; const j = Math.min(i + 1, A.length - 1), u = A[j][0] > A[i][0] ? (t - A[i][0]) / (A[j][0] - A[i][0]) : 0, a = fl(A[i][1]), b = fl(A[j][1]); if (a.length !== b.length) return u < 0.5 ? a : b; return a.map((x, k) => x + (b[k] - x) * u); };
        // the real clock jitters by a frame or two against the virtual one: each X_ITE sample takes the best match of ours within +-opt.jitter seconds (default 0.05, the virtual clock steps by 0.05); the difference is relative to the largest value on the curve (at least 1)
        // a list that changes length is compared over the shorter prefix (the frame where the length changes differs by one)
        const jit = opt.jitter ?? 0.05, scale = Math.max(1, ...C.flatMap(([, v]) => fl(v).map(Math.abs)));
        let worst = 0, n = 0; for (const [t, v] of C) { if (!at(t)) continue; const c = fl(v); let best = null; for (let dj = -jit; dj <= jit + 1e-9; dj += 0.005) { const o = at(t + dj); if (!o) continue; const m = Math.min(o.length, c.length), e = m ? Math.max(...c.slice(0, m).map((x, k) => Math.abs(o[k] - x))) : Infinity; if (best === null || e < best) best = e; } if (best === null) continue; n++; worst = Math.max(worst, best / scale); }
        if (n < (opt.min || 5) || !(worst <= tol)) { r.oursOk = false; r.ours += ` | ${name}: curve over ${n} X_ITE samples (ours ${A.length}, X_ITE ${C.length}), worst difference ${worst.toFixed(4)} (tol ${tol})`; }
        else (r.curves ||= {})[name] = { samples: n, worst: Math.round(worst * 1e4) / 1e4 };
        if (process.env.KEEP_CURVES) (r.curveData ||= {})[name] = { ours: A, xite: C }; delete r.map[name]; delete r.mapX[name]; continue;
      }   // recorded values must agree between the engines, relative tol; opt.rot [x,y,z,angle] turns X_ITE's vec3 first (a documented frame difference)
      const fl = (x) => (Array.isArray(x) ? x.flatMap(fl) : [x]), a = fl(r.map[name]);
      let c = fl(r.mapX[name]);
      if (opt && opt.rot && c.length === 3) { const [ax, ay, az, an] = opt.rot, l = Math.hypot(ax, ay, az) || 1, k = [ax / l, ay / l, az / l], co = Math.cos(an), si = Math.sin(an), d = k[0] * c[0] + k[1] * c[1] + k[2] * c[2], x = [k[1] * c[2] - k[2] * c[1], k[2] * c[0] - k[0] * c[2], k[0] * c[1] - k[1] * c[0]]; c = c.map((v, i) => v * co + x[i] * si + k[i] * d * (1 - co)); }
      if (opt && opt.sort && a.length % 3 === 0 && c.length % 3 === 0) { const rows = (x) => { const o = []; for (let i = 0; i < x.length; i += 3) o.push(x.slice(i, i + 3)); return o.sort((p, q) => p[0] - q[0] || p[1] - q[1] || p[2] - q[2]).flat(); }; a.splice(0, a.length, ...rows(a)); c = rows(c); }   // opt.sort: lists of points compare as sets (the two engines walk the triangles in their own order)
      let a2 = a;
      if (opt && opt.quat && a.length === 4 && c.length === 4) { const q = (r) => { const l = Math.hypot(r[0], r[1], r[2]) || 1, h = Math.sin(r[3] / 2), w = Math.cos(r[3] / 2), v = [r[0] / l * h, r[1] / l * h, r[2] / l * h, w]; return v[3] < 0 ? v.map((x) => -x) : v; }; a2 = q(a); c = q(c); }   // opt.quat: the same turn may be written with the axis flipped and the angle negated
      const sc = Math.max(1, ...c.map(Math.abs));
      if (!(a2.length === c.length && a2.every((v, i) => Math.abs(v - c[i]) <= tol * sc))) { r.oursOk = false; r.ours += ` | ${name}: ours ${JSON.stringify(r.map[name])} vs X_ITE ${JSON.stringify(r.mapX[name])} (tol ${tol})`; }
    }
    verdict(r, spec, noXite, startupErrors.concat(errs.slice(errorStart)));
    if (spec.gaps && spec.gaps.length) r.gaps = spec.gaps;
    if (spec.scope && spec.scope.length) r.scope = spec.scope;
    results[n] = r;
  }
  if (errs.length) env.pageErrors = errs.slice(0, 5);
  const ok = Object.values(results).every((r) => r.ok) && !errs.length;
  console.log(JSON.stringify({ ok, scope: noXite ? 'local-only' : 'reference-comparison', env, results }));
  if (!ok) process.exitCode = 1;
  } finally {
    if (b) await b.close();
    await new Promise((resolve) => server.close(resolve));
  }
}

const o_shots = (r) => (r.shotsOurs && Object.keys(r.shotsOurs).length ? { ours: r.shotsOurs, xite: r.shotsXite || {} } : null);

// the bounds of a spec's "compare" entry against the metrics of one named shot -> list of what is out of bounds (empty = within). A picture in which neither engine drew anything never passes unless it says "empty": true.
function judgeVisual(m, want) {
  const bad = [];
  if (!m.nOurs && !m.nXite && !want.empty) bad.push('nothing drawn by either engine (set "empty": true when that is the point)');
  if (want.empty && (m.nOurs || m.nXite)) bad.push(`expected an empty picture, drew ${m.nOurs} / ${m.nXite} px`);
  if (want.iou !== undefined && m.iou < want.iou) bad.push(`iou ${m.iou} < ${want.iou}`);
  if (want.cover !== undefined && Math.min(m.coverOurs, m.coverXite) < want.cover) bad.push(`cover ${m.coverOurs}/${m.coverXite} < ${want.cover}`);
  if (want.mad !== undefined && m.mad > want.mad) bad.push(`mad ${m.mad} > ${want.mad}`);
  if (want.fg !== undefined) m.fgMeanOurs.forEach((v, i) => { if (Math.abs(v - m.fgMeanXite[i]) > want.fg) bad.push(`fg mean ch${i} ${v} vs ${m.fgMeanXite[i]} (tol ${want.fg})`); });
  if (want.count !== undefined && m.nXite && (m.nOurs / m.nXite < want.count[0] || m.nOurs / m.nXite > want.count[1])) bad.push(`drawn pixels ${m.nOurs} vs ${m.nXite} outside ${want.count[0]}..${want.count[1]} x`);
  if (want.bbox !== undefined && m.bboxOurs && m.bboxXite && m.bboxOurs.some((v, i) => Math.abs(v - m.bboxXite[i]) > want.bbox)) bad.push(`bbox ${m.bboxOurs} vs ${m.bboxXite} (tol ${want.bbox})`);
  if (want.bbox !== undefined && !!m.bboxOurs !== !!m.bboxXite) bad.push('one engine drew nothing');
  return bad;
}
module.exports = { verdict, RUNNER, judgeVisual };
if (require.main === module) main().catch((e) => { console.error(e); console.log(JSON.stringify({ ok: false, error: String(e) })); process.exitCode = 1; });
