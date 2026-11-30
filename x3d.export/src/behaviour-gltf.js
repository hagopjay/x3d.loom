/* x3d.export behaviour bridge: X3D ROUTE graphs <-> glTF animations + KHR_interactivity (ratified 28 Aug 2026),
   with KHR_node_selectability for clicks. The exact tier of cases/khr-interactivity-map.json:
     TimeSensor -> one glTF animation per clock, started by animation/start
       loop TRUE, enabled, no ROUTE into startTime      -> event/onStart, endTime +Inf
       TouchSensor.touchTime -> TimeSensor.startTime      -> event/onSelect(nodeIndex = the TouchSensor's group), endTime = maxTime, or +Inf when looping
     PositionInterpolator -> Transform.translation | scale    channel translation | scale, LINEAR, input = key x cycleInterval
     OrientationInterpolator -> Transform.rotation           channel rotation, LINEAR (slerp), quaternions kept on one hemisphere (shorter arc)
   A step (a doubled key) becomes two sampler times 1 ms apart, since glTF inputs must strictly increase (separateKeys).
   Every track covers exactly the cycle: keys outside [0, 1] are never reached by a TimeSensor's fraction, so they are cut and the value
   X3D has at the cut becomes the end key (clipKeys); keys that stop short of 0 or 1 are padded (FM 616). A glTF clip loops on its last input.
   Pointer tier (KHR_animation_pointer, KHR_node_visibility; the clock and trigger as above):
     ColorInterpolator -> Material.diffuseColor | PhysicalMaterial.baseColor | UnlitMaterial.emissiveColor
                                                       -> /materials/i/pbrMetallicRoughness/baseColorFactor (rgb), LINEAR
     ColorInterpolator -> Material | PhysicalMaterial .emissiveColor -> /materials/i/emissiveFactor, LINEAR
       X3D interpolates colour in HSV (19775-1 19.4.2; X_ITE's Color3.lerp, ported below), glTF in RGB: each key interval is
       resampled (8 to 256 steps, until every chord is within CHORD_TOL = 0.002 of the HSV path) and the largest RGB deviation of the samples' chords from the HSV path is reported per channel
     ScalarInterpolator -> *Material.transparency      -> baseColorFactor alpha = 1 - transparency (alphaMode BLEND), LINEAR;
       colour and transparency of one material on one clock become one baseColorFactor channel over the union of their times
     IntegerSequencer -> Switch.whichChoice            -> /nodes/c/extensions/KHR_node_visibility/visible for every child c, STEP
     BooleanSequencer -> X3DBoundedObject.visible      -> /nodes/n/extensions/KHR_node_visibility/visible, STEP
     A geometry colour node replaces what the material would give (19775-1 11.4.2, 11.4.3): under a Color node the base colour does not
     move (the factor stays white; transparency still does), under ColorRGBA neither does. A ROUTE no Shape can show goes to the ledger.
     a material is written only when the exported glTF material holds the X3D values (no colour-space or vertex-colour change);
     otherwise its ROUTEs go back to the ledger with the reason, and `held`, what was written, leaves those tracks out.
   Everything else in the ROUTE graph is listed in the ledger with the table's reason, never dropped silently.
   canon() gives one comparable description of the mapped behaviour from either side, so A -> glTF -> A can be checked for
   equality (the behaviour round trip's convergence). Works in the browser (reader world objects) and in Node (plain JSON). */
(function (G) {
  const MAP_NOTE = { TouchSensor: 'only touchTime -> TimeSensor.startTime is mapped' };
  const quat = (a) => { const [x, y, z, t] = a, n = Math.hypot(x, y, z) || 1, s = Math.sin(t / 2); return [x / n * s, y / n * s, z / n * s, Math.cos(t / 2)]; };
  const axisAngle = (q) => { let [x, y, z, w] = q; const n = Math.hypot(x, y, z, w) || 1; x /= n; y /= n; z /= n; w /= n; if (w < 0) { x = -x; y = -y; z = -z; w = -w; } const s = Math.sqrt(Math.max(0, 1 - w * w)), a = 2 * Math.acos(Math.min(1, w)); return s < 1e-9 ? [0, 0, 1, 0] : [x / s, y / s, z / s, a]; };
  /* unit quaternions along the shorter arc, as X3D's OrientationInterpolator and glTF's LINEAR rotation sampler both go */
  const slerp = (a, b, t) => { let d = a.reduce((s, x, i) => s + x * b[i], 0); if (d < 0) { b = b.map((x) => -x); d = -d; } if (d > 1 - 1e-9) return a.map((x, i) => x + (b[i] - x) * t);
    const th = Math.acos(d), s = Math.sin(th); return a.map((x, i) => (Math.sin((1 - t) * th) * x + Math.sin(t * th) * b[i]) / s); };
  const field = (f) => f.replace(/^set_/, '').replace(/_changed$/, '');
  const groups = (n, a) => { a = a || []; if (!n || typeof n !== 'object') return a; for (const [k, v] of Object.entries(n.f || {})) { if (k === 'children' && Array.isArray(v)) for (const c of v) { if (c && c.type) { a.push([n, c]); groups(c, a); } } } return a; };

  const RESAMPLE = 8, RESAMPLE_MAX = 256, CHORD_TOL = 0.002, TAU = Math.PI * 2;   // CHORD_TOL: a tenth of the judge's AGREE (0.02)
  /* X_ITE 16.6.0 Color3.getHSV / setHSV / lerp (src/standard/Math/Numbers/Color3.js), ported as written */
  function getHSV(c) { const [r, g, b] = c, mn = Math.min(r, g, b), mx = Math.max(r, g, b), d = mx - mn; let h, sat; const v = mx;
    if (mx !== 0 && d !== 0) { sat = d / mx; h = r === mx ? (g - b) / d : g === mx ? 2 + (b - r) / d : 4 + (r - g) / d; h *= Math.PI / 3; if (h < 0) h += TAU; } else { sat = h = 0; } return [h, sat, v]; }
  function setHSV(h, sat, v) { sat = Math.max(sat, 0); v = Math.max(v, 0); if (sat === 0) return [v, v, v];
    const w = (((h % TAU) + TAU) % TAU) * 180 / Math.PI / 60, i = Math.floor(w), f = w - i, p = v * (1 - sat), q = v * (1 - sat * f), t = v * (1 - sat * (1 - f));
    switch (i % 6) { case 0: return [v, t, p]; case 1: return [q, v, p]; case 2: return [p, v, t]; case 3: return [p, q, v]; case 4: return [t, p, v]; default: return [v, p, q]; } }
  function lerpHSV(a, b, t) { let [ha, sa, va] = a, [hb, sb, vb] = b; if (sa === 0) ha = hb; if (sb === 0) hb = ha; const range = Math.abs(hb - ha);
    if (range <= Math.PI) return [ha + t * (hb - ha), sa + t * (sb - sa), va + t * (vb - va)];
    const step = (TAU - range) * t; let h = ha < hb ? ha - step : ha + step; if (h < 0) h += TAU; else if (h > TAU) h -= TAU; return [h, sa + t * (sb - sa), va + t * (vb - va)]; }
  /* an X3D interpolator's value at fraction f: before the first key the first value, after the last the last (19775-1 10.2.2.5) */
  function seg(key, f) { if (f <= key[0]) return [0, 0]; const n = key.length - 1; if (f >= key[n]) return [n, 0]; let i = 0; while (i < n - 1 && f >= key[i + 1]) i++; return [i, (f - key[i]) / ((key[i + 1] - key[i]) || 1)]; }
  const colorAt = (key, hsv, f) => { const [i, u] = seg(key, f); return u === 0 || i + 1 >= hsv.length ? setHSV(...hsv[i]) : setHSV(...lerpHSV(hsv[i], hsv[i + 1], u)); };
  const linAt = (key, kv, f) => { const [i, u] = seg(key, f); return u === 0 || i + 1 >= kv.length ? kv[i].slice() : kv[i].map((x, k) => x + u * (kv[i + 1][k] - x)); };
  const stepAt = (key, kv, f) => { if (f < key[0]) return kv[0]; let i = 0; while (i < key.length - 1 && f >= key[i + 1]) i++; return kv[i]; };
  const rotAt = (key, kv, f) => { const [i, u] = seg(key, f); return u === 0 || i + 1 >= kv.length ? kv[i].slice() : axisAngle(slerp(quat(kv[i]), quat(kv[i + 1]), u)); };
  const rgbAt = (key, kv, f) => colorAt(key, kv.map(getHSV), f);
  /* the part of a track a fraction in [0, 1] can reach: keys outside are dropped, and a cut segment ends on at(key, kv, 0 | 1).
     A track already inside the cycle is returned unchanged. */
  function clipKeys(key, kv, at) {
    if (!key.some((k) => k < 0 || k > 1)) return { key, kv };
    const n = Math.min(key.length, kv.length), K = [], V = [], k0 = key.slice(0, n), v0 = kv.slice(0, n);
    if (k0[0] < 0 && !k0.includes(0)) { K.push(0); V.push(at(k0, v0, 0)); }
    k0.forEach((k, i) => { if (k >= 0 && k <= 1) { K.push(k); V.push(v0[i]); } });
    if (k0[n - 1] > 1 && !k0.includes(1)) { K.push(1); V.push(at(k0, v0, 1)); }
    return { key: K, kv: V };
  }
  /* A step is written in X3D as a doubled key, e.g. key 0 0.5 0.5 1: from fraction 0.5 on, the value is that of the LAST equal key.
     A glTF sampler's input must be strictly increasing as float32 seconds (key x cycle), so keys that land on one such time are taken apart:
       the last value stays on the key; the first moves STEP_GAP (1 ms, under a frame) before it, or half way back to the key before when
       that is closer; values between the first and the last are never seen. Where no time is left for the first value (a step at
       fraction 0, or keys closer than float32 tells apart) it is dropped. Far into a long cycle the gap grows with the float32 spacing. */
  const STEP_GAP = 0.001, sameTime = (a, b, cycle) => Math.fround(a * cycle) === Math.fround(b * cycle);
  function separateKeys(key, kv, cycle) {   // LINEAR tracks: key = non-decreasing fractions in [0, 1], kv = one value per key
    const K = [], V = [];
    for (let i = 0, j; i < key.length; i = j + 1) {
      for (j = i; j + 1 < key.length && sameTime(key[j + 1], key[i], cycle);) j++;   // keys i..j share one sampler time
      const k = key[j], prev = K[K.length - 1];
      if (j > i && K.length) { const before = Math.max(k - Math.max(STEP_GAP / cycle, k * 2 ** -22), (prev + k) / 2);
        if (!sameTime(before, prev, cycle) && !sameTime(before, k, cycle)) { K.push(before); V.push(kv[i]); } }
      K.push(k); V.push(kv[j]);
    }
    return { key: K, kv: V };
  }
  /* a STEP track (sequencers) holds each value until the next key, so of the keys on one sampler time only the last is ever seen */
  const lastPerKey = (key, kv, cycle) => { const keep = key.map((k, i) => i).filter((i) => i + 1 === key.length || !sameTime(key[i + 1], key[i], cycle)); return { key: keep.map((i) => key[i]), kv: keep.map((i) => kv[i]) }; };
  /* a ColorInterpolator as RGB samples whose chords follow X_ITE's HSV path; err = the largest chord deviation, checked at 4 points per chord */
  function sampleColor(key, kv) { const hsv = kv.map(getHSV), F = [], V = []; let err = 0;
    for (let i = 0; i < key.length; i++) { F.push(key[i]); V.push(setHSV(...hsv[i]));   // each key keeps its own value: of two equal keys the first ends the old colour, the second starts the new
      if (i + 1 < key.length && key[i + 1] > key[i]) { const same = kv[i].every((x, k) => Math.abs(x - kv[i + 1][k]) < 1e-9); if (same) continue;
        const P = (u) => setHSV(...lerpHSV(hsv[i], hsv[i + 1], u)), chordErr = (n) => { let e = 0; for (let s = 0; s < n; s++) for (let q = 1; q <= 4; q++) { const u0 = s / n, u1 = (s + 1) / n, a = P(u0), b = P(u1), t = P(u0 + (u1 - u0) * q / 5); e = Math.max(e, ...t.map((x, k) => Math.abs(a[k] + (b[k] - a[k]) * q / 5 - x))); } return e; };
        let n = RESAMPLE; while (n < RESAMPLE_MAX && chordErr(n) > CHORD_TOL) n *= 2;   // as few samples as keep every chord within CHORD_TOL of the HSV path
        for (let s = 1; s < n; s++) { const f = key[i] + (key[i + 1] - key[i]) * s / n; F.push(f); V.push(P(s / n)); } } }
    for (let j = 0; j + 1 < F.length; j++) for (let q = 1; q <= 4; q++) { const f = F[j] + (F[j + 1] - F[j]) * q / 5; if (F[j + 1] <= F[j]) continue; const lin = V[j].map((x, k) => x + (V[j + 1][k] - x) * q / 5), tru = colorAt(key, hsv, f); err = Math.max(err, ...lin.map((x, k) => Math.abs(x - tru[k]))); }
    return { F, V, err }; }
  const colourOf = (shape) => { const g = shape.f.geometry, c = g && g.f && g.f.color; return c ? c.type : null; };   // 'Color' | 'ColorRGBA' | null
  const takes = (prop, shape) => { const c = colourOf(shape); return prop === 'emissive' || !c || (prop === 'alpha' && c !== 'ColorRGBA'); };   // does a change of this material value show on this Shape?
  /* is v within tol (largest component difference) of a point on the segment a..b? Each component bounds the segment parameter u to an interval; they must meet inside [0, 1] */
  function onSegment(a, b, v, tol) { let lo = 0, hi = 1; for (let k = 0; k < a.length; k++) { const d = b[k] - a[k], e = v[k] - a[k]; if (Math.abs(d) < 1e-12) { if (Math.abs(e) > tol) return false; continue; }
    lo = Math.max(lo, (d > 0 ? e - tol : e + tol) / d); hi = Math.min(hi, (d > 0 ? e + tol : e - tol) / d); } return lo <= hi; }
  const MATS = ['Material', 'PhysicalMaterial', 'UnlitMaterial'];
  const BASE = { Material: 'diffuseColor', PhysicalMaterial: 'baseColor', UnlitMaterial: 'emissiveColor' };
  const BOUNDED = ['Transform', 'Group', 'Shape', 'Switch', 'Anchor', 'Billboard', 'Collision', 'LOD', 'StaticGroup', 'CADAssembly', 'CADPart', 'CADLayer', 'CADFace', 'GeoTransform', 'GeoLocation', 'HAnimHumanoid', 'HAnimJoint', 'HAnimSegment', 'HAnimSite', 'ParticleSystem'];

  /* the mapped behaviour of a reader world: clocks with trigger, loop, cycleInterval and channels; the ledger of every ROUTE */
  function fromWorld(world) {
    const routes = world.routes || [], ledger = [], used = new Set(), parent = new Map();
    for (const top of world.children) { parent.set(top, null); for (const [p, c] of groups(top)) parent.set(c, p); }
    const rid = (r) => (r.from.def || r.from.type) + '.' + r.fromField + ' -> ' + (r.to.def || r.to.type) + '.' + r.toField;
    const clocks = [];
    const USED = used;
    for (const ts of world.nodes.filter((n) => n.type === 'TimeSensor')) {
      const f = ts.f, c = f.cycleInterval > 0 ? f.cycleInterval : 1, chans = [], all = USED, mark = new Set();   // a clock's ROUTEs count as mapped only if the clock is exported (FM 627)
      { const used = mark;
      for (const r of routes.filter((r) => r.from === ts && field(r.fromField) === 'fraction')) {
        const I = r.to;
        if (!['PositionInterpolator', 'OrientationInterpolator'].includes(I.type)) continue;
        for (const r2 of routes.filter((x) => x.from === I && field(x.fromField) === 'value')) {
          const T = r2.to, fld = field(r2.toField);
          const ok = T.type === 'Transform' && (I.type === 'OrientationInterpolator' ? fld === 'rotation' : fld === 'translation' || fld === 'scale');
          if (!ok) { ledger.push({ route: rid(r2), mapped: false, why: I.type + ' into ' + T.type + '.' + fld + ': no glTF node property' }); continue; }
          if (fld === 'rotation' && T.f.center && T.f.center.some((v) => v !== 0)) { ledger.push({ route: rid(r2), mapped: false, why: 'Transform.center is not zero: a glTF node rotates about its origin' }); continue; }
          if (T.f.scaleOrientation && T.f.scaleOrientation[3]) { ledger.push({ route: rid(r2), mapped: false, why: 'Transform.scaleOrientation has no glTF form' }); continue; }
          const turn = I.type === 'OrientationInterpolator';
          let { key, kv } = clipKeys(flat(I.f.key), chunk(flat(I.f.keyValue), turn ? 4 : 3), turn ? rotAt : linAt);
          if (key.length && key[0] > 0) { key = [0, ...key]; kv = [kv[0], ...kv]; }   // pad to the whole cycle: X3D holds the first and last values outside the keys, and the
          if (key.length && key[key.length - 1] < 1) { key = [...key, 1]; kv = [...kv, kv[kv.length - 1]]; }   // glTF loop period (the last input) becomes cycleInterval (FM 616)
          ({ key, kv } = separateKeys(key, kv, c));
          chans.push({ target: T, field: fld, key, keyValue: kv, kind: I.type });
          used.add(r); used.add(r2);
        }
      }
      var ptr = pointerTracks(ts, c, routes, world, rid, ledger, used, parent); }
      const used = all, dropped = (why) => { for (const r of mark) if (!ledger.some((l) => l.route === rid(r))) ledger.push({ route: rid(r), mapped: false, why }); };
      if (!chans.length && !ptr.length) continue;
      const starts = routes.filter((r) => r.to === ts && field(r.toField) === 'startTime');
      let trigger = null;
      for (const r of starts) {
        if (r.from.type === 'TouchSensor' && field(r.fromField) === 'touchTime') { const g = parent.get(r.from); if (g) { trigger = { kind: 'select', node: g }; mark.add(r); } else ledger.push({ route: rid(r), mapped: false, why: 'TouchSensor at the root has no group to select' }); }
        else ledger.push({ route: rid(r), mapped: false, why: r.from.type + '.' + r.fromField + ' into startTime: not in the exact tier' });
      }
      if (!trigger && !starts.length) { if (f.loop && f.enabled !== false) trigger = { kind: 'load' }; else { ledger.push({ route: ts.def || 'TimeSensor', mapped: false, why: 'a non-looping clock with no ROUTE into startTime never runs (19775-1 8.4.1)' }); dropped('its clock ' + (ts.def || 'TimeSensor') + ' never runs (no start)'); continue; } }
      if (!trigger) { dropped('its clock ' + (ts.def || 'TimeSensor') + ' is started by a ROUTE outside the exact tier'); continue; }
      for (const r of mark) used.add(r);
      if (routes.some((r) => r.to === ts && ['stopTime', 'enabled', 'loop', 'cycleInterval'].includes(field(r.toField)))) ledger.push({ route: (ts.def || 'TimeSensor') + ' stopTime/enabled/loop', mapped: false, why: 'ROUTEs that stop or change a clock are not in the exact tier' });
      clocks.push({ ts, trigger, loop: !!f.loop, cycleInterval: c, chans, ptr });
    }
    for (const r of routes) if (!used.has(r) && !ledger.some((l) => l.route === rid(r))) ledger.push({ route: rid(r), mapped: false, why: 'not in the exact tier (' + r.from.type + ' -> ' + r.to.type + '); see cases/khr-interactivity-map.json' + (MAP_NOTE[r.from.type] ? ': ' + MAP_NOTE[r.from.type] : '') });
    for (const r of routes) if (used.has(r)) ledger.push({ route: rid(r), mapped: true });
    return { clocks, ledger };
  }
  /* pointer-tier tracks of one clock: { kind: 'mat', mat, shapes, prop, F (fractions), V, fields, routes, err } | { kind: 'vis', node, src, F, V, routes } */
  function pointerTracks(ts, c, routes, world, rid, ledger, used, parent) {
    const chain = (n) => { const o = []; for (let x = n; x; x = parent && parent.get(x)) o.push(x); return o; };   // a Shape, then its ancestors: the first with a glTF node holds its mesh
    const out = [], matIn = new Map(), shapesOf = (M) => world.nodes.filter((n) => n.type === 'Shape' && n.f.appearance && n.f.appearance.f && n.f.appearance.f.material === M);
    for (const r of routes.filter((r) => r.from === ts && field(r.fromField) === 'fraction')) {
      const I = r.to; if (!['ColorInterpolator', 'ScalarInterpolator', 'IntegerSequencer', 'BooleanSequencer'].includes(I.type)) continue;
      const keys = flat(I.f.key), values = I.type === 'ColorInterpolator' ? chunk(flat(I.f.keyValue), 3) : flat(I.f.keyValue).map((x) => [typeof x === 'boolean' ? +x : x]);
      if (!keys.length || values.length < keys.length) { ledger.push({ route: rid(r), mapped: false, why: I.type + ' with fewer keyValues than keys or no keys' }); continue; }
      const cut = clipKeys(keys, values, I.type === 'ColorInterpolator' ? rgbAt : I.type === 'ScalarInterpolator' ? linAt : stepAt);
      const { key, kv: raw } = /Sequencer$/.test(I.type) ? lastPerKey(cut.key, cut.kv, c) : cut;   // interpolator tracks are taken apart below, after any resampling
      for (const r2 of routes.filter((x) => x.from === I && field(x.fromField) === 'value')) {
        const T = r2.to, fld = field(r2.toField), ids = [rid(r), rid(r2)];
        if (I.type === 'ColorInterpolator' || I.type === 'ScalarInterpolator') {
          const prop = !MATS.includes(T.type) ? null : I.type === 'ScalarInterpolator' ? (fld === 'transparency' ? 'alpha' : null) : fld === BASE[T.type] ? 'base' : fld === 'emissiveColor' && T.type !== 'UnlitMaterial' ? 'emissive' : null;
          if (!prop) { ledger.push({ route: rid(r2), mapped: false, why: I.type + ' into ' + T.type + '.' + fld + ': no glTF material property in the pointer tier' }); continue; }
          const shapes = shapesOf(T); if (!shapes.length) { ledger.push({ route: rid(r2), mapped: false, why: 'the ' + T.type + ' is on no Shape' }); continue; }
          if (!shapes.some((s) => takes(prop, s))) { ledger.push({ route: rid(r2), mapped: false, why: 'a ' + [...new Set(shapes.map(colourOf))].join(' / ') + ' node replaces ' + fld + ' on every Shape that wears this ' + T.type + ' (19775-1 11.4.2, 11.4.3): X3D shows no change' }); continue; }
          const m = matIn.get(T) || { mat: T, shapes, base: null, alpha: null, emissive: null, routes: { base: [], alpha: [], emissive: [] } }; matIn.set(T, m);
          if (m[prop]) { ledger.push({ route: rid(r2), mapped: false, why: 'a second ROUTE into ' + T.type + '.' + fld + ' from one clock' }); continue; }
          const sc = prop === 'alpha' ? { F: key, V: raw.map((v) => [1 - v[0]]), err: 0 } : sampleColor(key, raw), apart = separateKeys(sc.F, sc.V, c);   // before two tracks are merged on their times
          m[prop] = { F: apart.key.slice(), V: apart.kv, err: sc.err };
          m.routes[prop].push(...ids); used.add(r); used.add(r2);
        } else if (I.type === 'IntegerSequencer' && T.type === 'Switch' && fld === 'whichChoice') {
          const kids = (T.f.children || []).filter(Boolean);
          kids.forEach((k, i) => { if (k.type === 'Viewpoint' || k.type === 'OrthoViewpoint') return; out.push({ kind: 'vis', node: k, src: { node: T, field: 'whichChoice', eq: i, childVisible: k.f.visible !== false }, F: key.slice(), V: raw.map((v) => [+(v[0] === i && k.f.visible !== false)]), routes: ids }); });
          used.add(r); used.add(r2);
        } else if (I.type === 'BooleanSequencer' && fld === 'visible' && BOUNDED.includes(T.type)) {
          out.push({ kind: 'vis', node: T, src: { node: T, field: 'visible' }, F: key.slice(), V: raw.map((v) => [+!!v[0]]), routes: ids }); used.add(r); used.add(r2);
        } else ledger.push({ route: rid(r2), mapped: false, why: I.type + ' into ' + T.type + '.' + fld + ': not in the pointer tier' });
      }
    }
    for (const m of matIn.values()) {   // baseColorFactor = rgb from the base colour track (or the static value) + alpha from the transparency track (or static)
      const M = m.mat, sb = flat(M.f[BASE[M.type]] || [0.8, 0.8, 0.8]).slice(0, 3), sa = 1 - (M.f.transparency || 0);
      // one baseColorFactor track per way the Shapes take the material: plain ones follow colour and transparency; under a Color node the
      for (const vertexColours of [false, true]) {   // factor stays white and only transparency moves; under ColorRGBA nothing does
        const shapes = m.shapes.filter((s) => colourOf(s) === (vertexColours ? 'Color' : null)), base = vertexColours ? null : m.base;
        if (!shapes.length || !(base || m.alpha)) continue;
        const F = [...new Set([...(base ? base.F : []), ...(m.alpha ? m.alpha.F : [])])].sort((a, b) => a - b).filter((f, i, all) => i + 1 === all.length || !sameTime(all[i + 1], f, c)), rgb = vertexColours ? [1, 1, 1] : sb;
        const V = F.map((f) => [...(base ? linAt(base.F, base.V, f) : rgb), m.alpha ? linAt(m.alpha.F, m.alpha.V, f)[0] : sa]);
        out.push({ kind: 'mat', mat: M, shapes, chains: shapes.map(chain), prop: 'baseColorFactor', vertexColours, fields: [base ? BASE[M.type] : null, m.alpha ? 'transparency' : null].filter(Boolean), F, V, err: base ? base.err : 0, routes: [...(base ? m.routes.base : []), ...m.routes.alpha] }); }
      if (m.emissive) out.push({ kind: 'mat', mat: M, shapes: m.shapes, chains: m.shapes.map(chain), prop: 'emissiveFactor', fields: ['emissiveColor'], F: m.emissive.F.slice(), V: m.emissive.V, err: m.emissive.err, routes: m.routes.emissive });
    }
    for (const t of out) { if (t.F[0] > 0) { t.F.unshift(0); t.V.unshift(t.V[0].slice()); } if (t.F[t.F.length - 1] < 1) { t.F.push(1); t.V.push(t.V[t.V.length - 1].slice()); } }   // the whole cycle (FM 617)
    return out;
  }
  function flat(v, o = []) { if (v == null) return o; if (typeof v === 'number' || typeof v === 'boolean') { o.push(v); return o; } if (ArrayBuffer.isView(v) || Array.isArray(v)) { for (const x of v) flat(x, o); } return o; }
  function chunk(a, n) { const o = []; for (let i = 0; i + n <= a.length; i += n) o.push(a.slice(i, i + n)); return o; }
  const ck_lastKeyShort = (I) => { const k = flat(I.f.key); return k.length && k[k.length - 1] < 1 - 1e-9; };

  /* write the mapped behaviour into a glTF JSON whose nodes are named (nameOf(x3dNode) -> glTF node name) */
  function toGltf(gltf, mapped, nameOf) {
    const idx = new Map(gltf.nodes.map((n, i) => [n.name, i])), anims = gltf.animations || (gltf.animations = []);
    const bytes = [], views = [], acc = (arr, type, minmax, u8) => {   // one accessor over a new bufferView: float32, or unsigned byte for bool (KHR_animation_pointer)
      while (bytes.length % 4) bytes.push(0);
      const off = bytes.length; const td = u8 ? Uint8Array.from(arr) : new Float32Array(arr); for (const b of new Uint8Array(td.buffer)) bytes.push(b);
      views.push({ byteOffset: off, byteLength: td.byteLength });
      const a = { bufferView: -views.length, componentType: u8 ? 5121 : 5126, count: arr.length / ({ SCALAR: 1, VEC3: 3, VEC4: 4 })[type], type };
      if (minmax) { a.min = [Math.min(...arr)]; a.max = [Math.max(...arr)]; }
      return (gltf.accessors || (gltf.accessors = [])).push(a) - 1;
    };
    const lost = [], demoted = [], dropped = new Set(), graphNodes = [], decl = [], used = new Set(), types = [{ signature: 'float' }, { signature: 'ref' }, { signature: 'int' }, { signature: 'float3' }];
    const D = (op, ext) => { const k = decl.findIndex((d) => d.op === op); if (k >= 0) return k; const d = { op }; if (ext === 'sel') Object.assign(d, { extension: 'KHR_node_selectability', outputValueSockets: { selectedNode: { type: 1 }, controllerIndex: { type: 2 }, selectionPoint: { type: 3 }, selectionRayOrigin: { type: 3 }, event: { type: 1 } } }); return decl.push(d) - 1; };
    for (const ck of mapped.clocks) {
      const channels = [], samplers = [];
      for (const ch of ck.chans) {
        const ni = idx.get(nameOf(ch.target)); if (ni === undefined) { lost.push('no glTF node named ' + nameOf(ch.target)); continue; }
        const input = ch.key.map((k) => k * ck.cycleInterval); let out;
        if (ch.field === 'rotation') { let prev = null; out = []; for (const v of ch.keyValue) { let q = quat(v); if (prev && prev[0] * q[0] + prev[1] * q[1] + prev[2] * q[2] + prev[3] * q[3] < 0) q = q.map((x) => -x); out.push(...q); prev = q; } }
        else out = ch.keyValue.flat();
        samplers.push({ input: acc(input, 'SCALAR', true), output: acc(out, ch.field === 'rotation' ? 'VEC4' : 'VEC3'), interpolation: 'LINEAR' });
        channels.push({ sampler: samplers.length - 1, target: { node: ni, path: ch.field } });
      }
      for (const t of ck.ptr || []) {
        const input = t.F.map((k) => k * ck.cycleInterval), why = (w) => { dropped.add(t); demoted.push(...t.routes.map((route) => ({ route, why: w }))); };
        if (t.kind === 'vis') {
          const ni = idx.get(nameOf(t.node)); if (ni === undefined) { why('no glTF node for ' + nameOf(t.node)); continue; }
          const n = gltf.nodes[ni]; n.extensions = n.extensions || {}; n.extensions.KHR_node_visibility = n.extensions.KHR_node_visibility || { visible: true }; used.add('KHR_node_visibility');
          samplers.push({ input: acc(input, 'SCALAR', true), output: acc(t.V.map((v) => v[0] ? 1 : 0), 'SCALAR', false, true), interpolation: 'STEP' });
          channels.push({ sampler: samplers.length - 1, target: { path: 'pointer', extensions: { KHR_animation_pointer: { pointer: '/nodes/' + ni + '/extensions/KHR_node_visibility/visible' } } } });
          continue;
        }
        const mats = new Set(); for (const ch of (t.chains || t.shapes.map((x) => [x]))) { const hit = ch.find((x) => idx.get(nameOf(x)) !== undefined), ni = hit && idx.get(nameOf(hit)); if (ni === undefined) continue; const walk = (i) => { const n = gltf.nodes[i]; if (n.mesh !== undefined) for (const p of gltf.meshes[n.mesh].primitives) if (p.material !== undefined) mats.add(p.material); for (const c of n.children || []) walk(c); }; walk(ni); }
        if (!mats.size) { why('no glTF material for the Shapes of ' + nameOf(t.mat)); continue; }
        const w = t.prop === 'baseColorFactor' ? 4 : 3, stat = (m) => t.prop === 'baseColorFactor' ? ((m.pbrMetallicRoughness || {}).baseColorFactor || [1, 1, 1, 1]) : (m.emissiveFactor || [0, 0, 0]);
        const M = t.mat, x3d = t.prop === 'baseColorFactor' ? [...(t.vertexColours ? [1, 1, 1] : flat(M.f[BASE[M.type]] || [0.8, 0.8, 0.8]).slice(0, 3)), 1 - (M.f.transparency || 0)] : flat(M.f.emissiveColor || [0, 0, 0]).slice(0, 3);
        // the exported value must be the X3D value or a value on the track: a running loop is exported mid-cycle (FM 625), but vertex
        // colours (white), a texture tint or a colour-space change lie off the track and would make the animation jump at its first frame
        const tol = 2e-3 + (t.err || 0), onTrack = (v) => x3d.every((x, k) => Math.abs(v[k] - x) <= 2e-3) || t.V.some((a, j) => onSegment(a, t.V[j + 1] || a, v, tol));
        const bad = [...mats].filter((mi) => !onTrack(stat(gltf.materials[mi])));
        if (bad.length) { why('the exported glTF material holds ' + JSON.stringify(stat(gltf.materials[bad[0]]).map((v) => +v.toFixed(4))) + ', not the X3D ' + JSON.stringify(x3d.map((v) => +v.toFixed(4))) + ' and that value is not on the X3D track (vertex colours, a texture or a colour-space change): an animation would jump'); continue; }
        for (const mi of mats) { const m = gltf.materials[mi]; m.name = nameOf(M);
          if (t.prop === 'baseColorFactor') { m.pbrMetallicRoughness = m.pbrMetallicRoughness || {}; if (!m.pbrMetallicRoughness.baseColorFactor) m.pbrMetallicRoughness.baseColorFactor = x3d.slice(); if (t.V.some((v) => v[3] < 1)) m.alphaMode = 'BLEND'; }
          samplers.push({ input: acc(input, 'SCALAR', true), output: acc(t.V.flat(), w === 4 ? 'VEC4' : 'VEC3'), interpolation: 'LINEAR' });
          channels.push({ sampler: samplers.length - 1, target: { path: 'pointer', extensions: { KHR_animation_pointer: { pointer: '/materials/' + mi + '/' + (t.prop === 'baseColorFactor' ? 'pbrMetallicRoughness/baseColorFactor' : 'emissiveFactor') } } } }); }
        used.add('KHR_animation_pointer');
      }
      if (channels.some((c) => c.target.path === 'pointer')) used.add('KHR_animation_pointer');
      if (!channels.length) continue;
      const ai = anims.push({ name: (ck.ts.def || 'TimeSensor') + '', channels, samplers }) - 1;
      let ev;
      if (ck.trigger.kind === 'load') ev = graphNodes.push({ declaration: D('event/onStart') }) - 1;
      else { const gi = idx.get(nameOf(ck.trigger.node)); if (gi === undefined) { lost.push('no glTF node for the TouchSensor group ' + nameOf(ck.trigger.node)); anims.pop(); continue; } ev = graphNodes.push({ declaration: D('event/onSelect', 'sel'), configuration: { nodeIndex: { value: [gi] } } }) - 1; }
      const end = ck.loop ? { node: graphNodes.push({ declaration: D('math/Inf') }) - 1, socket: 'value' } : { value: [ck.cycleInterval * Math.max(...ck.chans.map((c) => c.key[c.key.length - 1]), ...(ck.ptr || []).map((t) => t.F[t.F.length - 1]))], type: 0 };
      const st = graphNodes.push({ declaration: D('animation/start'), values: { animation: { value: ['/animations/' + ai], type: 1 }, startTime: { value: [0], type: 0 }, endTime: end, speed: { value: [1], type: 0 } } }) - 1;
      graphNodes[ev].flows = { out: { node: st, socket: 'in' } };
    }
    if (bytes.length) {   // the animation data as one more buffer (data URI), so the geometry buffers are untouched
      const b = gltf.buffers.push({ byteLength: bytes.length, uri: 'data:application/octet-stream;base64,' + b64(bytes) }) - 1;
      const base = (gltf.bufferViews || (gltf.bufferViews = [])).length; for (const v of views) gltf.bufferViews.push(Object.assign({ buffer: b }, v));
      for (const a of gltf.accessors) if (a.bufferView < 0) a.bufferView = base + (-a.bufferView - 1);
    }
    if (graphNodes.length) {
      gltf.extensions = gltf.extensions || {}; gltf.extensions.KHR_interactivity = { graphs: [{ types, declarations: decl, nodes: graphNodes }], graph: 0 };
      gltf.extensionsUsed = [...new Set([...(gltf.extensionsUsed || []), 'KHR_interactivity', ...(decl.some((d) => d.extension) ? ['KHR_node_selectability'] : [])])];
    }
    if (used.size) gltf.extensionsUsed = [...new Set([...(gltf.extensionsUsed || []), ...used])];
    // the mapped behaviour that is in the file: a demoted track is the ledger's business, not a convergence difference
    const held = { ledger: mapped.ledger, clocks: mapped.clocks.map((ck) => ({ ...ck, ptr: (ck.ptr || []).filter((t) => !dropped.has(t)) })).filter((ck) => ck.chans.length || ck.ptr.length) };
    return { gltf, lost, demoted, held };
  }
  function b64(bytes) { let s = ''; for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode.apply(null, bytes.slice(i, i + 0x8000)); return typeof btoa !== 'undefined' ? btoa(s) : Buffer.from(bytes).toString('base64'); }

  /* read the mapped behaviour back out of a glTF JSON (the inverse of toGltf), as the same canonical form */
  function fromGltf(gltf, readAccessor) {
    const g = ((gltf.extensions || {}).KHR_interactivity || {}).graphs; if (!g) return { clocks: [] };
    const gr = g[(gltf.extensions.KHR_interactivity.graph) || 0], decl = gr.declarations, clocks = [];
    for (const n of gr.nodes) {
      if (decl[n.declaration].op !== 'animation/start') continue;
      const ai = +String(n.values.animation.value[0]).split('/').pop(), anim = gltf.animations[ai];
      const evIdx = gr.nodes.findIndex((e) => e.flows && e.flows.out && gr.nodes[e.flows.out.node] === n), ev = gr.nodes[evIdx], op = decl[ev.declaration].op;
      const endSrc = n.values.endTime, loop = endSrc.node !== undefined ? decl[gr.nodes[endSrc.node].declaration].op === 'math/Inf' : false;
      const trigger = op === 'event/onStart' ? { kind: 'load' } : { kind: 'select', node: gltf.nodes[ev.configuration.nodeIndex.value[0]].name };
      const chans = [], ptr = [];
      for (const ch of anim.channels) { const s = anim.samplers[ch.sampler], t = Array.from(readAccessor(s.input)), v = readAccessor(s.output), oa = gltf.accessors[s.output], w = ({ SCALAR: 1, VEC3: 3, VEC4: 4 })[oa.type];
        const vals = []; for (let i = 0; i < v.length; i += w) vals.push(Array.from(v.slice(i, i + w)));
        if (ch.target.path !== 'pointer') { chans.push({ target: gltf.nodes[ch.target.node].name, field: ch.target.path, time: t, value: vals }); continue; }
        const ptrs = ch.target.extensions.KHR_animation_pointer.pointer, m = ptrs.match(/^\/(nodes|materials)\/(\d+)\/(.*)$/);
        if (!m) { ptr.push({ target: '?', field: ptrs, time: t, value: vals }); continue; }
        const obj = gltf[m[1]][+m[2]], prop = m[3] === 'extensions/KHR_node_visibility/visible' ? 'visible' : m[3].split('/').pop();
        ptr.push({ target: (m[1] === 'nodes' ? 'node:' : 'material:') + obj.name, field: prop, time: t, value: prop === 'visible' ? vals.map((x) => [x[0] ? 1 : 0]) : vals, interpolation: s.interpolation }); }
      clocks.push({ trigger, loop, chans, ptr, end: loop ? null : endSrc.value[0] });
    }
    return { clocks };
  }
  /* one comparable form from either side: per clock, trigger + loop + per channel (target, field, times in seconds, values; rotations as unit quaternions with w >= 0 on the first key) */
  function canon(side, nameOf) {
    const cl = side.clocks.map((ck) => ({
      trigger: ck.trigger.kind === 'load' ? 'load' : 'select:' + (typeof ck.trigger.node === 'string' ? ck.trigger.node : nameOf(ck.trigger.node)), loop: ck.loop,
      chans: ck.chans.map((ch) => {
        const time = ch.time || ch.key.map((k) => k * ck.cycleInterval);
        let value = ch.value || (ch.field === 'rotation' ? ch.keyValue.map(quat) : ch.keyValue);
        if (ch.field === 'rotation') { let prev = null; value = value.map((q) => { if (prev && prev.reduce((s, x, i) => s + x * q[i], 0) < 0) q = q.map((x) => -x); prev = q; return q; }); if (value[0][3] < 0) value = value.map((q) => q.map((x) => -x)); }
        return { target: typeof ch.target === 'string' ? ch.target : nameOf(ch.target), field: ch.field, time, value };
      }).sort((a, b) => (a.target + a.field).localeCompare(b.target + b.field)),
      ptr: dedupe((ck.ptr || []).map((t) => t.time ? { target: t.target, field: t.field, time: t.time, value: t.value, interpolation: t.interpolation }
        : { target: t.kind === 'vis' ? 'node:' + nameOf(t.node) : 'material:' + nameOf(t.mat), field: t.kind === 'vis' ? 'visible' : t.prop, time: t.F.map((k) => k * ck.cycleInterval), value: t.V.map((v) => v.slice()), interpolation: t.kind === 'vis' ? 'STEP' : 'LINEAR' })),
    })).sort((a, b) => (a.trigger + a.chans.map((c) => c.target).join()).localeCompare(b.trigger + b.chans.map((c) => c.target).join()));
    return cl;
  }
  /* one glTF material per Shape can carry the same X3D Material twice: identical tracks count once */
  function dedupe(ts) { const seen = new Set(); return ts.filter((t) => { const k = JSON.stringify([t.target, t.field, t.time.map((x) => +x.toFixed(5)), t.value.map((v) => v.map((x) => +x.toFixed(5)))]); if (seen.has(k)) return false; seen.add(k); return true; }).sort((a, b) => (a.target + a.field).localeCompare(b.target + b.field)); }
  /* read any accessor of a glTF whose buffers are data URIs (float32 / unsigned byte / unsigned short) */
  function accessorReader(gltf) { const dec = (u) => typeof Buffer !== 'undefined' ? new Uint8Array(Buffer.from(u.split(',')[1], 'base64')) : Uint8Array.from(atob(u.split(',')[1]), (c) => c.charCodeAt(0)); const cache = new Map();
    return (i) => { const a = gltf.accessors[i], v = gltf.bufferViews[a.bufferView]; if (!cache.has(v.buffer)) cache.set(v.buffer, dec(gltf.buffers[v.buffer].uri)); const b = cache.get(v.buffer), n = a.count * ({ SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4 })[a.type];
      const T = { 5126: Float32Array, 5121: Uint8Array, 5123: Uint16Array, 5125: Uint32Array }[a.componentType], off = (v.byteOffset || 0) + (a.byteOffset || 0); return new T(b.slice(off, off + n * T.BYTES_PER_ELEMENT).buffer); }; }
  function sameCanon(a, b, tol = 1e-5) {
    const diffs = [], num = (x, y, w) => { if (Math.abs(x - y) > tol * Math.max(1, Math.abs(x))) diffs.push(w + ': ' + x + ' vs ' + y); };
    if (a.length !== b.length) return ['clock count ' + a.length + ' vs ' + b.length];
    a.forEach((x, i) => { const y = b[i]; if (x.trigger !== y.trigger) diffs.push('clock ' + i + ' trigger ' + x.trigger + ' vs ' + y.trigger); if (x.loop !== y.loop) diffs.push('clock ' + i + ' loop');
      if (x.chans.length !== y.chans.length) { diffs.push('clock ' + i + ' channels ' + x.chans.length + ' vs ' + y.chans.length); return; }
      x.chans.forEach((c, j) => { const d = y.chans[j], w = 'clock ' + i + ' ' + c.target + '.' + c.field; if (c.target !== d.target || c.field !== d.field) { diffs.push(w + ' target'); return; }
        if (c.time.length !== d.time.length) { diffs.push(w + ' key count'); return; } c.time.forEach((t, k) => num(t, d.time[k], w + ' time ' + k)); c.value.forEach((v, k) => v.forEach((e, m) => num(e, d.value[k][m], w + ' value ' + k))); });
      const xp = x.ptr || [], yp = y.ptr || []; if (xp.length !== yp.length) { diffs.push('clock ' + i + ' pointer tracks ' + xp.length + ' vs ' + yp.length); return; }
      xp.forEach((c, j) => { const d = yp[j], w = 'clock ' + i + ' ' + c.target + '.' + c.field; if (c.target !== d.target || c.field !== d.field || c.interpolation !== d.interpolation) { diffs.push(w + ' target/interpolation ' + d.target + '.' + d.field); return; }
        if (c.time.length !== d.time.length && c.interpolation === 'LINEAR' && /^material:/.test(c.target)) {   // a colour track resampled in one direction (HSV <-> RGB): equal as functions,
          const at = (tr, t) => { const T = tr.time, i = Math.max(0, Math.min(T.length - 2, T.findIndex((x) => x > t) - 1)); if (t <= T[0]) return tr.value[0]; if (t >= T[T.length - 1]) return tr.value[T.length - 1]; const u = (t - T[i]) / ((T[i + 1] - T[i]) || 1); return tr.value[i].map((x, k) => x + (tr.value[i + 1][k] - x) * u); };
          let e = 0; for (const t of [...c.time, ...d.time]) { const a = at(c, t), b = at(d, t); e = Math.max(e, ...a.map((x, k) => Math.abs(x - b[k]))); }   // checked at every key of both (2 x CHORD_TOL)
          if (e > 2 * CHORD_TOL) diffs.push(w + ' resampled track differs by ' + e.toFixed(4)); return; }
        if (c.time.length !== d.time.length) { diffs.push(w + ' key count'); return; } c.time.forEach((t, k) => num(t, d.time[k], w + ' time ' + k)); c.value.forEach((v, k) => v.forEach((e, m) => num(e, d.value[k][m], w + ' value ' + k))); }); });
    return diffs;
  }

  /* ---------------------------------------------------------------- the reverse direction: glTF KHR_interactivity -> X3D ROUTEs
     The exact subset of a behaviour graph, read back as X3D event nodes (writer IR), and a ledger line for every graph node,
     animation or channel it cannot express:
       event/onStart -> animation/start (startTime 0, endTime +Inf)    -> TimeSensor loop TRUE (epoch phase, as forward)
       event/onSelect(nodeIndex n) -> animation/start (startTime 0, endTime = clip end | +Inf)
                                                                     -> TouchSensor inside node n, touchTime -> TimeSensor.startTime
       speed s > 0                                                    -> cycleInterval = clip length / s
       channel translation | scale (LINEAR | STEP)                    -> PositionInterpolator (STEP: a doubled key per step)
       channel rotation (LINEAR | STEP)                               -> OrientationInterpolator (axis-angle, keys kept on one hemisphere)
       pointer baseColorFactor (LINEAR)                               -> ColorInterpolator into the base colour (RGB chords resampled until
                                                                        X3D's HSV path stays within CHORD_TOL) + ScalarInterpolator into
                                                                        transparency = 1 - alpha when alpha moves
       pointer emissiveFactor (LINEAR)                                -> ColorInterpolator into emissiveColor
       pointer KHR_node_visibility/visible (STEP)                     -> BooleanSequencer into visible (X3D 4.0)
     hooks.node(i) -> the IR node written for glTF node i (a Group becomes a Transform when a TRS channel targets it);
     hooks.materials(i) -> the IR materials written for glTF material i. */
  function toX3D(gltf, readAccessor, hooks) {
    const ledger = [], nodes = [], routes = [], X = (type, def, f) => ({ type, def, f });
    const ix = (gltf.extensions || {}).KHR_interactivity, gr = ix && ix.graphs && ix.graphs[ix.graph || 0];
    const anims = gltf.animations || [];
    if (!gr) { if (anims.length) ledger.push({ what: 'animations', mapped: false, why: 'no KHR_interactivity graph: nothing starts the ' + anims.length + ' animation(s) (glTF leaves autoplay to the viewer)' }); return { nodes, routes, ledger }; }
    const decl = gr.declarations, op = (n) => decl[n.declaration].op, started = new Set(), usedGraph = new Set();
    const lit = (v) => v && v.value !== undefined && v.node === undefined ? v.value[0] : undefined;
    const inv = (k) => gr.nodes.findIndex((e) => e.flows && Object.values(e.flows).some((f) => f.node === k));
    const resampleRGB = (t, V) => {   // glTF chords in RGB -> keys whose X3D HSV interpolation stays within CHORD_TOL of each chord
      const F = [t[0]], O = [V[0]];
      for (let j = 0; j + 1 < t.length; j++) { const a = V[j], b = V[j + 1], L = (u) => a.map((x, k) => x + (b[k] - x) * u);
        const devi = (n) => { let e = 0; for (let s = 0; s < n; s++) { const h0 = getHSV(L(s / n)), h1 = getHSV(L((s + 1) / n)); for (let q = 1; q <= 4; q++) { const u = q / 5, x = setHSV(...lerpHSV(h0, h1, u)), y = L((s + u) / n); e = Math.max(e, ...x.map((c, k) => Math.abs(c - y[k]))); } } return e; };
        let n = 1; while (n < RESAMPLE_MAX && devi(n) > CHORD_TOL) n *= 2;
        for (let s = 1; s <= n; s++) { F.push(t[j] + (t[j + 1] - t[j]) * s / n); O.push(L(s / n)); } }
      return { F, O };
    };
    gr.nodes.forEach((n, k) => {
      if (op(n) !== 'animation/start') return;
      const e = inv(k), ev = e >= 0 ? gr.nodes[e] : null, eop = ev && op(ev), v = n.values || {};
      const ai = +String(lit(v.animation) ?? '').split('/').pop(), anim = anims[ai];
      const why = (w) => ledger.push({ what: 'graph node ' + k + ' (animation/start of /animations/' + ai + ')', mapped: false, why: w });
      if (!anim) return why('the animation socket is not a literal /animations/i');
      if (!ev || !['event/onStart', 'event/onSelect'].includes(eop)) return why('started by ' + (eop || 'nothing') + ': not in the exact tier (compile tier, not built)');
      const st = lit(v.startTime), sp = lit(v.speed), endSrc = v.endTime, loop = !!(endSrc && endSrc.node !== undefined && op(gr.nodes[endSrc.node]) === 'math/Inf');
      let L = 0; for (const sm of anim.samplers) { const t = readAccessor(sm.input); L = Math.max(L, t[t.length - 1]); }
      const end = loop ? Infinity : lit(endSrc);
      if (st !== 0 || !(sp > 0) || !(loop || Math.abs(end - L) < 1e-6)) return why('startTime ' + st + ', endTime ' + (endSrc && endSrc.node !== undefined ? op(gr.nodes[endSrc.node]) : end) + ', speed ' + sp + ': only the whole clip (0 .. clip end or +Inf) at a positive literal speed is exact');
      if (eop === 'event/onStart' && !loop) return why('event/onStart with a finite clip: X3D has no load-time event that can set startTime (compile tier: a Script or a LoadSensor chain)');
      if (!(L > 0)) return why('a clip of length 0');
      const name = (anim.name || 'Clock' + ai).replace(/[^A-Za-z0-9_]/g, '_'), ts = X('TimeSensor', name + '_clock', { cycleInterval: L / sp, loop, startTime: eop === 'event/onSelect' ? 1e30 : 0 });   // a select clock waits for its click
      let any = false; const add = (I, field, target, toField) => { nodes.push(I); routes.push({ from: ts, fromField: 'fraction_changed', to: I, toField: 'set_fraction' }, { from: I, fromField: 'value_changed', to: target, toField }); any = true; };
      anim.channels.forEach((ch, c) => {
        const sm = anim.samplers[ch.sampler], t = Array.from(readAccessor(sm.input)), raw = readAccessor(sm.output), oa = gltf.accessors[sm.output], w = ({ SCALAR: 1, VEC3: 3, VEC4: 4 })[oa.type], V = []; for (let i = 0; i < raw.length; i += w) V.push(Array.from(raw.slice(i, i + w)));
        const cwhy = (x) => ledger.push({ what: '/animations/' + ai + '/channels/' + c, mapped: false, why: x });
        if (sm.interpolation === 'CUBICSPLINE') return cwhy('CUBICSPLINE: not in the exact tier (resampling would be the baked tier)');
        const step = sm.interpolation === 'STEP', keys = (vals) => { if (!step) return { key: t.map((x) => x / L), kv: vals }; const K = [], KV = []; t.forEach((x, i) => { if (i) { K.push(x / L); KV.push(vals[i - 1]); } K.push(x / L); KV.push(vals[i]); }); return { key: K, kv: KV }; };
        if (ch.target.path !== 'pointer') {
          const T = hooks.node(ch.target.node); if (!T) return cwhy('no X3D node written for glTF node ' + ch.target.node);
          if (ch.target.path === 'weights') return cwhy('morph weights: no X3D node (CoordinateInterpolator of resolved positions would be the baked tier)');
          if (T.type === 'Group') { T.type = 'Transform'; Object.assign(T.f, { translation: [0, 0, 0], rotation: [0, 0, 1, 0], scale: [1, 1, 1] }); }
          if (T.type !== 'Transform') return cwhy('the X3D node for glTF node ' + ch.target.node + ' is a ' + T.type + ', not a Transform');
          if (ch.target.path === 'rotation') { let prev = null; const aa = V.map((q) => { if (prev && prev[0] * q[0] + prev[1] * q[1] + prev[2] * q[2] + prev[3] * q[3] < 0) q = q.map((x) => -x); prev = q; return axisAngle(q); }); const { key, kv } = keys(aa);
            add(X('OrientationInterpolator', null, { key, keyValue: kv }), 'rotation', T, 'rotation'); }
          else { const { key, kv } = keys(V); add(X('PositionInterpolator', null, { key, keyValue: kv }), ch.target.path, T, ch.target.path); }
          return;
        }
        const ptr = ((ch.target.extensions || {}).KHR_animation_pointer || {}).pointer || '', m = ptr.match(/^\/(nodes|materials)\/(\d+)\/(.*)$/);
        if (!m) return cwhy('pointer ' + ptr + ': not in the pointer tier');
        if (m[1] === 'nodes' && m[3] === 'extensions/KHR_node_visibility/visible') {
          const T = hooks.node(+m[2]); if (!T) return cwhy('no X3D node written for glTF node ' + m[2]);
          if (!('visible' in (T.f || {})) && !['Transform', 'Group', 'Shape', 'Switch'].includes(T.type)) return cwhy(T.type + ' has no visible field');
          const tt = t.map((x) => x / L); add(X('BooleanSequencer', null, { key: tt, keyValue: V.map((x) => !!x[0]) }), 'visible', T, 'visible'); return;
        }
        if (m[1] === 'materials' && (m[3] === 'pbrMetallicRoughness/baseColorFactor' || m[3] === 'emissiveFactor')) {
          if (step) return cwhy('STEP on a colour: not in the pointer tier');
          const Ms = hooks.materials(+m[2]); if (!Ms.length) return cwhy('no X3D material written for glTF material ' + m[2]);
          const base = m[3] !== 'emissiveFactor', rgb = V.map((x) => x.slice(0, 3)), rs = resampleRGB(t, rgb);
          for (const M of Ms) {
            const fld = base ? BASE[M.type] : M.type === 'UnlitMaterial' ? null : 'emissiveColor'; if (!fld) { cwhy('emissiveFactor on an UnlitMaterial'); continue; }
            const moves = (vals) => vals.some((x) => x.some((y, k) => Math.abs(y - vals[0][k]) > 1e-9));
            if (moves(rgb) || !base) add(X('ColorInterpolator', null, { key: rs.F.map((x) => x / L), keyValue: rs.O }), fld, M, fld);
            if (base && moves(V.map((x) => [x[3]]))) add(X('ScalarInterpolator', null, { key: t.map((x) => x / L), keyValue: V.map((x) => 1 - x[3]) }), 'transparency', M, 'transparency');
          }
          return;
        }
        return cwhy('pointer ' + ptr + ': not in the pointer tier');
      });
      if (!any) return why('none of its channels is expressible');
      nodes.push(ts); started.add(ai); usedGraph.add(k);
      if (eop === 'event/onSelect') { const ni = ev.configuration && ev.configuration.nodeIndex && ev.configuration.nodeIndex.value[0], G = hooks.node(ni);
        if (!G || !G.f || !Array.isArray(G.f.children)) { why('onSelect on glTF node ' + ni + ', which has no X3D grouping node'); nodes.pop(); return; }
        const touch = X('TouchSensor', name + '_touch', { description: 'select ' + (gltf.nodes[ni].name || ni) }); G.f.children.push(touch); routes.push({ from: touch, fromField: 'touchTime', to: ts, toField: 'startTime' }); usedGraph.add(e); }
      else usedGraph.add(e);
      if (loop) usedGraph.add(endSrc.node);
      ledger.push({ what: 'graph node ' + k + ' (' + eop + ' -> animation/start of /animations/' + ai + ')', mapped: true });
    });
    gr.nodes.forEach((n, k) => { if (!usedGraph.has(k) && !ledger.some((l) => l.what.startsWith('graph node ' + k + ' '))) ledger.push({ what: 'graph node ' + k + ' (' + op(n) + ')', mapped: false, why: 'not in the exact tier (compile tier, not built)' }); });
    anims.forEach((a, i) => { if (!started.has(i) && !ledger.some((l) => l.what.includes('/animations/' + i + ')'))) ledger.push({ what: '/animations/' + i, mapped: false, why: 'no graph node starts it' }); });
    return { nodes, routes, ledger };
  }
  const API = { toX3D, fromWorld, toGltf, fromGltf, canon, sameCanon, quat, accessorReader, getHSV, setHSV, lerpHSV, sampleColor };
  if (typeof module !== 'undefined' && module.exports) module.exports = API; else G.X3DBehaviourGltf = API;
})(typeof window !== 'undefined' ? window : globalThis);
