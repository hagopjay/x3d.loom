// node --test tools/behaviour.test.js : the behaviour bridge without a browser. A reader-shaped world (nodes, routes, children)
// goes to glTF + KHR_interactivity and back; the canonical behaviour must come back equal, and the ledger must name what was not mapped.
const test = require('node:test'), assert = require('node:assert'), B = require('../src/behaviour-gltf.js');
function world() {
  const mover = { type: 'Transform', def: 'Mover', f: { translation: [0, 0, 0], rotation: [0, 0, 1, 0], center: [0, 0, 0], scaleOrientation: [0, 0, 1, 0], children: [] } };
  const touch = { type: 'TouchSensor', def: 'Press', f: {} }, btn = { type: 'Transform', def: 'Button', f: { center: [0, 0, 0], children: [touch] } };
  const clock = { type: 'TimeSensor', def: 'Clock', f: { cycleInterval: 2, loop: false, enabled: true } }, loop = { type: 'TimeSensor', def: 'Spin', f: { cycleInterval: 3, loop: true, enabled: true } };
  const pos = { type: 'PositionInterpolator', def: 'P', f: { key: [0, 0.3, 1], keyValue: [0, 0, 0, 1, 2, 0, 3, 0, 0] } };
  const ori = { type: 'OrientationInterpolator', def: 'O', f: { key: [0, 0.5, 1], keyValue: [[0, 1, 0, 0], [0, 1, 0, 3.0], [0, 1, 0, 6.0]] } };
  const sca = { type: 'ScalarInterpolator', def: 'S', f: { key: [0, 1], keyValue: [0, 1] } }, mat = { type: 'Material', def: 'M', f: {} };
  const r = (from, fromField, to, toField) => ({ from, fromField, to, toField });
  return { children: [mover, btn, clock, loop, pos, ori, sca, mat], nodes: [mover, btn, touch, clock, loop, pos, ori, sca, mat],
    routes: [r(touch, 'touchTime', clock, 'startTime'), r(clock, 'fraction_changed', pos, 'set_fraction'), r(pos, 'value_changed', mover, 'translation'),
      r(loop, 'fraction_changed', ori, 'set_fraction'), r(ori, 'value_changed', mover, 'rotation'), r(loop, 'fraction_changed', sca, 'set_fraction'), r(sca, 'value_changed', mat, 'transparency')] };
}
function gltf() { return { asset: { version: '2.0' }, scene: 0, scenes: [{ nodes: [0, 1] }], nodes: [{ name: 'Mover' }, { name: 'Button' }], buffers: [] }; }
const read = (g) => (i) => { const a = g.accessors[i], v = g.bufferViews[a.bufferView], bin = Buffer.from(g.buffers[v.buffer].uri.split(',')[1], 'base64'); return new Float32Array(bin.buffer.slice(bin.byteOffset + v.byteOffset, bin.byteOffset + v.byteOffset + a.count * { SCALAR: 1, VEC3: 3, VEC4: 4 }[a.type] * 4)); };
test('click clock and load loop map to onSelect and onStart, and come back equal', () => {
  const w = world(), nameOf = (n) => n.def, m = B.fromWorld(w), g = gltf(); B.toGltf(g, m, nameOf);
  const gr = g.extensions.KHR_interactivity.graphs[0], ops = gr.declarations.map((d) => d.op);
  assert.deepStrictEqual(ops.sort(), ['animation/start', 'event/onSelect', 'event/onStart', 'math/Inf'].sort());
  assert.ok(g.extensionsUsed.includes('KHR_node_selectability'));
  for (const [i, n] of gr.nodes.entries()) { for (const v of Object.values(n.values || {})) if (v.node !== undefined) assert.ok(v.node < i, 'a value source comes before its user'); for (const f of Object.values(n.flows || {})) assert.ok(f.node > i, 'a flow goes forward'); }
  assert.deepStrictEqual(B.sameCanon(B.canon(m, nameOf), B.canon(B.fromGltf(g, read(g)), nameOf)), []);
});
test('rotations stay on one hemisphere, so slerp takes the shorter arc between keys', () => {
  const w = world(), m = B.fromWorld(w), g = gltf(); B.toGltf(g, m, (n) => n.def);
  const a = g.animations.find((x) => x.channels[0].target.path === 'rotation'), q = read(g)(a.samplers[0].output);
  for (let i = 4; i < q.length; i += 4) assert.ok(q[i] * q[i - 4] + q[i + 1] * q[i - 3] + q[i + 2] * q[i - 2] + q[i + 3] * q[i - 1] >= 0);
});
test('a ROUTE outside the exact tier is in the ledger with a reason, never dropped', () => {
  const m = B.fromWorld(world()), miss = m.ledger.filter((l) => !l.mapped);
  assert.ok(miss.some((l) => /S\.value_changed -> M\.transparency/.test(l.route) || /Spin\.fraction_changed -> S\.set_fraction/.test(l.route)));
  assert.strictEqual(m.ledger.filter((l) => l.mapped).length, 5);
});
test('a non-looping clock with no start is reported, not exported', () => {
  const w = world(); w.routes.shift(); const m = B.fromWorld(w);
  assert.ok(m.ledger.some((l) => /never runs/.test(l.why || '')));
  assert.strictEqual(m.clocks.length, 1);
});

// ---- pointer tier (KHR_animation_pointer, KHR_node_visibility) ----
function pworld() {
  const mat = { type: 'Material', def: 'Paint', f: { diffuseColor: [1, 0, 0], emissiveColor: [0, 0, 0], transparency: 0 } };
  const app = { type: 'Appearance', f: { material: mat } }, shape = { type: 'Shape', def: 'Ball', f: { appearance: app, visible: true } };
  const a = { type: 'Shape', def: 'A', f: { visible: true } }, b = { type: 'Shape', def: 'Bee', f: { visible: true } }, c = { type: 'Shape', def: 'C', f: { visible: true } };
  const sw = { type: 'Switch', def: 'Sw', f: { whichChoice: 0, children: [a, b, c] } }, blink = { type: 'Transform', def: 'Blink', f: { visible: true, children: [] } };
  const clock = { type: 'TimeSensor', def: 'Clock', f: { cycleInterval: 4, loop: true, enabled: true } };
  const col = { type: 'ColorInterpolator', def: 'Col', f: { key: [0, 0.5, 1], keyValue: [[1, 0, 0], [0.9, 0, 1], [1, 0, 0]] } };   // red -> violet across hue 0: the shorter HSV arc wraps
  const tr = { type: 'ScalarInterpolator', def: 'Tr', f: { key: [0.25, 0.75], keyValue: [0, 0.6] } };
  const seq = { type: 'IntegerSequencer', def: 'Seq', f: { key: [0, 0.3, 0.6], keyValue: [0, 1, 2] } }, bs = { type: 'BooleanSequencer', def: 'Bs', f: { key: [0, 0.5], keyValue: [true, false] } };
  const r = (from, fromField, to, toField) => ({ from, fromField, to, toField });
  return { children: [shape, sw, blink, clock, col, tr, seq, bs], nodes: [shape, app, mat, sw, a, b, c, blink, clock, col, tr, seq, bs],
    routes: [r(clock, 'fraction_changed', col, 'set_fraction'), r(col, 'value_changed', mat, 'set_diffuseColor'), r(clock, 'fraction_changed', tr, 'set_fraction'), r(tr, 'value_changed', mat, 'set_transparency'),
      r(clock, 'fraction_changed', seq, 'set_fraction'), r(seq, 'value_changed', sw, 'set_whichChoice'), r(clock, 'fraction_changed', bs, 'set_fraction'), r(bs, 'value_changed', blink, 'set_visible')] };
}
function pgltf() { return { asset: { version: '2.0' }, scene: 0, scenes: [{ nodes: [0, 1, 5] }], buffers: [],
  nodes: [{ name: 'Ball', mesh: 0 }, { name: 'Sw', children: [2, 3, 4] }, { name: 'A', mesh: 1 }, { name: 'Bee', mesh: 1 }, { name: 'C', mesh: 1 }, { name: 'Blink' }],
  meshes: [{ primitives: [{ material: 0 }] }, { primitives: [{ material: 1 }] }], materials: [{ pbrMetallicRoughness: { baseColorFactor: [1, 0, 0, 1] } }, { pbrMetallicRoughness: { baseColorFactor: [0.8, 0.8, 0.8, 1] } }] }; }
test('pointer tier: colour + transparency become one baseColorFactor channel, Switch and visible become STEP visibility, and come back equal', () => {
  const w = pworld(), nameOf = (n) => n.def, m = B.fromWorld(w), g = pgltf(), res = B.toGltf(g, m, nameOf);
  assert.deepStrictEqual(res.demoted, []); assert.strictEqual(m.ledger.filter((l) => l.mapped).length, 8);
  const an = g.animations[0], ptrs = an.channels.map((c) => c.target.extensions.KHR_animation_pointer.pointer).sort();
  assert.deepStrictEqual(ptrs, ['/materials/0/pbrMetallicRoughness/baseColorFactor', '/nodes/2/extensions/KHR_node_visibility/visible', '/nodes/3/extensions/KHR_node_visibility/visible', '/nodes/4/extensions/KHR_node_visibility/visible', '/nodes/5/extensions/KHR_node_visibility/visible']);
  for (const c of an.channels) { const s = an.samplers[c.sampler], vis = /visible$/.test(c.target.extensions.KHR_animation_pointer.pointer); assert.strictEqual(s.interpolation, vis ? 'STEP' : 'LINEAR'); assert.strictEqual(g.accessors[s.output].componentType, vis ? 5121 : 5126); }
  assert.ok(['KHR_animation_pointer', 'KHR_node_visibility', 'KHR_interactivity'].every((e) => g.extensionsUsed.includes(e)));
  assert.strictEqual(g.materials[0].alphaMode, 'BLEND'); assert.strictEqual(g.materials[0].name, 'Paint');
  const R = B.accessorReader(g); assert.deepStrictEqual(B.sameCanon(B.canon(m, nameOf), B.canon(B.fromGltf(g, R), nameOf)), []);
});
test('pointer tier: the colour path is X_ITE\'s HSV path (the shorter hue arc, through magenta, not through green), within the reported chord error', () => {
  const sc = B.sampleColor([0, 1], [[1, 0, 0], [0.9, 0, 1]]), mid = sc.V[sc.F.indexOf(0.5)];
  assert.ok(mid[1] < 1e-9 && mid[0] > 0.9 && mid[2] > 0.4, 'midway is magenta-ish ' + mid);   // an RGB lerp would give (0.95, 0, 0.5); HSV keeps v = max
  assert.ok(sc.err < 0.01, 'chord error ' + sc.err);
  const back = B.setHSV(...B.getHSV([0.2, 0.4, 0.6])); back.forEach((x, k) => assert.ok(Math.abs(x - [0.2, 0.4, 0.6][k]) < 1e-12));
});
test('pointer tier: a glTF material that does not hold the X3D value is not animated; its ROUTEs go back to the ledger', () => {
  const w = pworld(), g = pgltf(); g.materials[0].pbrMetallicRoughness.baseColorFactor = [1, 1, 1, 1];   // e.g. vertex colours: the exporter wrote white
  const res = B.toGltf(g, B.fromWorld(w), (n) => n.def);
  assert.ok(res.demoted.some((d) => /Col\.value_changed -> Paint\.set_diffuseColor/.test(d.route) && /would jump/.test(d.why)));
  assert.ok(!g.animations[0].channels.some((c) => /materials/.test(c.target.extensions.KHR_animation_pointer.pointer)));
});
test('a clock started by a ROUTE outside the exact tier is not exported, and none of its ROUTEs is counted as mapped (FM 627)', () => {
  const w = world(), trig = { type: 'TimeTrigger', def: 'TT', f: {} }; w.nodes.push(trig); w.children.push(trig);
  w.routes[0] = { from: trig, fromField: 'triggerTime', to: w.routes[0].to, toField: 'startTime' };   // Clock now starts from a TimeTrigger
  const m = B.fromWorld(w);
  assert.strictEqual(m.clocks.length, 1, 'only the load loop is exported');
  for (const r of ['Clock.fraction_changed -> P.set_fraction', 'P.value_changed -> Mover.translation']) assert.ok(m.ledger.some((l) => l.route === r && !l.mapped && /outside the exact tier/.test(l.why)), r);
  assert.ok(!m.ledger.some((l) => l.mapped && /^(Clock|P)\./.test(l.route)));
});

// ---- keys outside [0, 1]: a TimeSensor's fraction never reaches them; the glTF clip must stay [0, cycleInterval] ----
const near = (got, want, what) => { assert.strictEqual(got.length, want.length, what + ' length ' + got.length); want.forEach((x, i) => assert.ok(Math.abs(got[i] - x) < 1e-6, what + '[' + i + '] ' + got[i] + ' != ' + x)); };
const track = (g, anim, find) => { const a = g.animations[anim], c = a.channels.find(find), s = a.samplers[c.sampler], R = B.accessorReader(g), t = Array.from(R(s.input)), v = Array.from(R(s.output)), w = v.length / t.length;
  return { t, first: v.slice(0, w), last: v.slice(-w), v }; };
const byPath = (path) => (c) => c.target.path === path, byPointer = (re) => (c) => re.test(((c.target.extensions || {}).KHR_animation_pointer || {}).pointer || '');
test('keys past 1: the segment is cut at fraction 1, taking the value X3D reaches there, and the clip is one cycle long', () => {
  const w = world(), P = w.nodes.find((n) => n.def === 'P'); P.f = { key: [0, 0.5, 1.5], keyValue: [-3, 0, 0, 0, 1, 0, 3, 0, 0] };
  const nameOf = (n) => n.def, m = B.fromWorld(w), g = gltf(); B.toGltf(g, m, nameOf);
  const i = g.animations.findIndex((a) => a.channels.some(byPath('translation'))), p = track(g, i, byPath('translation'));
  near(p.t, [0, 1, 2], 'time'); near(p.last, [1.5, 0.5, 0], 'value at fraction 1');
  const start = g.extensions.KHR_interactivity.graphs[0].nodes.find((n) => n.values && n.values.animation && n.values.animation.value[0] === '/animations/' + i);
  near(start.values.endTime.value, [2], 'a once-only clock ends at cycleInterval');
  assert.deepStrictEqual(B.sameCanon(B.canon(m, nameOf), B.canon(B.fromGltf(g, B.accessorReader(g)), nameOf)), []);
});
test('keys below 0: no negative sampler time; a rotation cut at both ends takes the slerp value there', () => {
  const w = world(), O = w.nodes.find((n) => n.def === 'O'); O.f = { key: [-0.5, 1.5], keyValue: [[0, 0, 1, 0], [0, 0, 1, 2]] };
  const g = gltf(); B.toGltf(g, B.fromWorld(w), (n) => n.def);
  const r = track(g, g.animations.findIndex((a) => a.channels.some(byPath('rotation'))), byPath('rotation'));
  near(r.t, [0, 3], 'time'); near(r.first, [0, 0, Math.sin(0.25), Math.cos(0.25)], 'at fraction 0'); near(r.last, [0, 0, Math.sin(0.75), Math.cos(0.75)], 'at fraction 1');
});
test('keys all past 1: the first value holds for the whole cycle', () => {
  const w = world(), P = w.nodes.find((n) => n.def === 'P'); P.f = { key: [1.5, 2], keyValue: [4, 5, 6, 7, 8, 9] };
  const g = gltf(); B.toGltf(g, B.fromWorld(w), (n) => n.def);
  const p = track(g, g.animations.findIndex((a) => a.channels.some(byPath('translation'))), byPath('translation'));
  near(p.t, [0, 2], 'time'); near(p.v, [4, 5, 6, 4, 5, 6], 'values');
});
test('pointer tier, keys outside the cycle: colour is cut on the HSV path, transparency linearly, a sequencer holds the last key reached', () => {
  const w = pworld(), at = (d) => w.nodes.find((n) => n.def === d);
  at('Col').f = { key: [0, 2], keyValue: [[1, 0, 0], [0, 0, 1]] };   // red -> blue goes through magenta: half way at fraction 1
  at('Tr').f = { key: [-1, 1], keyValue: [0, 0.8] };
  at('Seq').f = { key: [-0.2, 0.3, 1.4], keyValue: [1, 2, 0] };
  at('Bs').f = { key: [0.5, 1.5], keyValue: [false, true] };
  const nameOf = (n) => n.def, m = B.fromWorld(w), g = pgltf(); g.materials[0].pbrMetallicRoughness.baseColorFactor = [1, 0, 0, 0.6];
  assert.deepStrictEqual(B.toGltf(g, m, nameOf).demoted, []);
  const c = track(g, 0, byPointer(/materials\/0\/.*baseColorFactor/)); near([c.t[0], c.t[c.t.length - 1]], [0, 4], 'colour time'); near(c.first, [1, 0, 0, 0.6], 'colour at 0'); near(c.last, [1, 0, 1, 0.2], 'colour at 1');
  const third = track(g, 0, byPointer(/nodes\/4\//)); near(third.t, [0, 1.2, 4], 'sequencer time'); near(third.v, [0, 1, 1], 'child 2 from 0.3 to the end: the choice at 1.4 is never reached');
  const blink = track(g, 0, byPointer(/nodes\/5\//)); near(blink.t, [0, 2, 4], 'boolean time'); near(blink.v, [0, 0, 0], 'the true at 1.5 is never reached');
  for (const s of g.animations[0].samplers) { const t = B.accessorReader(g)(s.input); assert.ok(t[0] === 0 && Math.abs(t[t.length - 1] - 4) < 1e-6, 'sampler spans ' + t[0] + '..' + t[t.length - 1]); }
});

// ---- guards: capture time, Color nodes, demotions ----
function oneTrack(held, shown, extra = {}) {   // a looping transparency ramp on one Shape; held = the reader's value now, shown = the engine material's
  const mat = { type: 'Material', def: 'M', f: Object.assign({ diffuseColor: [0.8, 0.8, 0.8], transparency: held }, extra) }, shape = { type: 'Shape', def: 'S', f: { appearance: { f: { material: mat } } } };
  const clock = { type: 'TimeSensor', def: 'T', f: { cycleInterval: 2, loop: true } }, ramp = { type: 'ScalarInterpolator', def: 'I', f: { key: [0, 1], keyValue: [0, 1] } };
  const w = { children: [shape, clock, ramp], nodes: [shape, mat, clock, ramp], routes: [{ from: clock, fromField: 'fraction_changed', to: ramp, toField: 'set_fraction' }, { from: ramp, fromField: 'value_changed', to: mat, toField: 'transparency' }] };
  const g = { nodes: [{ name: 'S', mesh: 0 }], meshes: [{ primitives: [{ material: 0 }] }], materials: [{ pbrMetallicRoughness: { baseColorFactor: [0.8, 0.8, 0.8, shown] } }], buffers: [] };
  return { w, g };
}
test('a running loop is mapped whenever the exported value is anywhere on the track, not only near 50 points of a segment', () => {
  for (const shown of [0.8755, 0.86999, 0.5101, 0.0099, 0]) { const { w, g } = oneTrack(0.1365, shown); assert.deepStrictEqual(B.toGltf(g, B.fromWorld(w), (n) => n.def).demoted, [], 'alpha ' + shown); }
  const { w, g } = oneTrack(0.1365, 1); g.materials[0].pbrMetallicRoughness.baseColorFactor = [0.7, 0.8, 0.8, 0.5];   // off the track in one component
  assert.strictEqual(B.toGltf(g, B.fromWorld(w), (n) => n.def).demoted.length, 2);
});
// a colour and a transparency ROUTE into one material, worn by a Shape per entry of kinds: null (no colour node), 'Color', 'ColorRGBA'
function vworld(kinds, type = 'Material') {
  const base = { Material: 'diffuseColor', UnlitMaterial: 'emissiveColor' }[type];
  const mat = { type, def: 'M', f: { [base]: [1, 1, 1], transparency: 0 } };
  const shapes = kinds.map((k, i) => ({ type: 'Shape', def: 'S' + i, f: { appearance: { f: { material: mat } }, geometry: { type: 'IndexedFaceSet', f: { color: k ? { type: k, f: {} } : null } } } }));
  const clock = { type: 'TimeSensor', def: 'T', f: { cycleInterval: 2, loop: true } }, col = { type: 'ColorInterpolator', def: 'C', f: { key: [0, 1], keyValue: [[1, 1, 1], [0, 1, 0]] } }, tr = { type: 'ScalarInterpolator', def: 'F', f: { key: [0, 1], keyValue: [0, 0.5] } };
  const r = (from, fromField, to, toField) => ({ from, fromField, to, toField });
  const w = { children: [...shapes, clock, col, tr], nodes: [...shapes, mat, clock, col, tr], routes: [r(clock, 'fraction_changed', col, 'set_fraction'), r(col, 'value_changed', mat, 'set_' + base), r(clock, 'fraction_changed', tr, 'set_fraction'), r(tr, 'value_changed', mat, 'set_transparency')] };
  const g = { asset: { version: '2.0' }, scene: 0, scenes: [{ nodes: kinds.map((k, i) => i) }], buffers: [], nodes: kinds.map((k, i) => ({ name: 'S' + i, mesh: i })), meshes: kinds.map((k, i) => ({ primitives: [{ material: i }] })), materials: kinds.map(() => ({ pbrMetallicRoughness: { baseColorFactor: [1, 1, 1, 1] } })) };
  return { w, g };
}
const baseTrack = (g, i) => { const a = (g.animations || [])[0]; if (!a) return null; const c = a.channels.find((x) => x.target.extensions.KHR_animation_pointer.pointer === '/materials/' + i + '/pbrMetallicRoughness/baseColorFactor'); if (!c) return null;
  const v = Array.from(B.accessorReader(g)(a.samplers[c.sampler].output)); return { first: v.slice(0, 4), last: v.slice(-4), rgbMoves: v.some((x, k) => k % 4 !== 3 && Math.abs(x - v[k % 4]) > 1e-6) }; };
const roundTrips = (m, g) => B.sameCanon(B.canon(m, (n) => n.def), B.canon(B.fromGltf(g, B.accessorReader(g)), (n) => n.def));
test('a Color node replaces the base colour (19775-1 11.4.2): the colour ROUTE goes to the ledger, transparency still fades the white factor', () => {
  for (const type of ['Material', 'UnlitMaterial']) {
    const { w, g } = vworld(['Color'], type), m = B.fromWorld(w), res = B.toGltf(g, m, (n) => n.def);
    assert.ok(m.ledger.some((l) => !l.mapped && /^C\./.test(l.route) && /Color node replaces/.test(l.why)), type + ' ledger ' + JSON.stringify(m.ledger));
    assert.ok(!m.ledger.some((l) => l.mapped && /^C\./.test(l.route)));
    const t = baseTrack(g, 0); assert.ok(t && !t.rgbMoves, type); near(t.first, [1, 1, 1, 1], 'at 0'); near(t.last, [1, 1, 1, 0.5], 'at 1');
    assert.deepStrictEqual(res.demoted, []); assert.deepStrictEqual(roundTrips(res.held || m, g), []);
  }
});
test('one Material on a plain Shape and on a Shape with a Color node: the colour moves on the plain one only', () => {
  const { w, g } = vworld([null, 'Color']), m = B.fromWorld(w), res = B.toGltf(g, m, (n) => n.def);
  assert.deepStrictEqual(res.demoted, []); assert.strictEqual(m.ledger.filter((l) => l.mapped).length, 4);
  assert.ok(baseTrack(g, 0).rgbMoves); assert.ok(!baseTrack(g, 1).rgbMoves); near(baseTrack(g, 1).last, [1, 1, 1, 0.5], 'coloured at 1');
  assert.deepStrictEqual(roundTrips(res.held || m, g), []);
});
test('ColorRGBA replaces transparency too: neither ROUTE changes anything, both are in the ledger', () => {
  const { w, g } = vworld(['ColorRGBA']), m = B.fromWorld(w); B.toGltf(g, m, (n) => n.def);
  assert.strictEqual(baseTrack(g, 0), null);
  for (const d of ['C', 'F']) assert.ok(m.ledger.some((l) => !l.mapped && l.route.startsWith(d + '.') && /ColorRGBA/.test(l.why)), d);
});
test('after a demotion the held behaviour is what the glTF holds: convergence is exact and the dead clock is not listed', () => {
  const { w, g } = oneTrack(0.1365, 1); g.materials[0].pbrMetallicRoughness.baseColorFactor = [0.1, 0.2, 0.3, 1];
  const m = B.fromWorld(w), res = B.toGltf(g, m, (n) => n.def);
  assert.strictEqual(res.demoted.length, 2); assert.ok(res.held, 'toGltf returns what it wrote'); assert.strictEqual(res.held.clocks.length, 0); assert.deepStrictEqual(roundTrips(res.held, g), []);
});
test('a demotion on one material keeps the other tracks of its clock', () => {
  const w = pworld(), g = pgltf(); g.materials[0].pbrMetallicRoughness.baseColorFactor = [0.1, 0.2, 0.3, 1];
  const m = B.fromWorld(w), res = B.toGltf(g, m, (n) => n.def);
  assert.ok(res.demoted.length); assert.strictEqual(res.held.clocks.length, 1); assert.strictEqual(res.held.clocks[0].ptr.length, 4); assert.deepStrictEqual(roundTrips(res.held, g), []);
});

// ---- a step written as a doubled key: glTF needs strictly increasing sampler times ----
// X3D's value at fraction f, written independently of the converter: of equal keys the last one counts
const x3dAt = (key, kv, f) => { const n = key.length - 1; if (f <= key[0]) return kv[0]; if (f >= key[n]) return kv[n]; let i = 0; while (key[i + 1] <= f) i++; return kv[i].map((x, k) => x + (kv[i + 1][k] - x) * (f - key[i]) / (key[i + 1] - key[i])); };
// the track must increase strictly, span the cycle, and equal X3D everywhere except within 10 ms of a step
function holdsSteps(t, v, cycle, key, kv, steps, what) {
  for (let i = 1; i < t.length; i++) assert.ok(t[i] > t[i - 1], what + ': time ' + i + ' does not increase: ' + t[i - 1] + ', ' + t[i]);
  assert.ok(t[0] === 0 && Math.abs(t[t.length - 1] - cycle) < 1e-6 * cycle, what + ' spans ' + t[0] + '..' + t[t.length - 1]);
  const w = v.length / t.length, at = (x) => { let i = 0; while (i < t.length - 2 && x > t[i + 1]) i++; const u = Math.min(1, Math.max(0, (x - t[i]) / (t[i + 1] - t[i]))); return Array.from({ length: w }, (_, k) => v[i * w + k] + (v[(i + 1) * w + k] - v[i * w + k]) * u); };
  const probes = [...Array(401).keys()].map((n) => n / 400 * cycle).concat(steps.flatMap((s) => [-0.5, -0.011, 0.011, 0.5].map((d) => s * cycle + d)));
  for (const x of probes) { if (x < 0 || x > cycle || steps.some((s) => Math.abs(x - s * cycle) < 0.01)) continue; const want = x3dAt(key, kv, x / cycle);
    at(x).forEach((got, k) => assert.ok(Math.abs(got - want[k]) < 0.02, what + ' at ' + x.toFixed(3) + ' s: ' + got + ', X3D ' + want[k])); }
}
function stepTrack(key, kv, cycle) {   // one looping PositionInterpolator through the converter
  const w = world(), P = w.nodes.find((n) => n.def === 'P'), T = w.nodes.find((n) => n.def === 'Clock'); P.f = { key, keyValue: kv.flat() }; T.f.cycleInterval = cycle; T.f.loop = true;
  const g = gltf(); B.toGltf(g, B.fromWorld(w), (n) => n.def);
  return track(g, g.animations.findIndex((a) => a.channels.some(byPath('translation'))), byPath('translation'));
}
const xs = (...x) => x.map((a) => [a, 0, 0]);
for (const cycle of [2, 3600]) test('a step between two ramps keeps its jump on a ' + cycle + ' s cycle', () => {
  const key = [0, 0.5, 0.5, 1], kv = xs(0, 0.2, 0.8, 1), p = stepTrack(key, kv, cycle); holdsSteps(p.t, p.v, cycle, key, kv, [0.5], 'step');
});
test('a step at three equal keys shows the first and the last value, never the middle one', () => {
  const key = [0, 0.5, 0.5, 0.5, 1], kv = xs(0, 0.2, 9, 0.8, 1), p = stepTrack(key, kv, 4); holdsSteps(p.t, p.v, 4, key, kv, [0.5], 'triple'); assert.ok(!p.v.includes(9));
});
test('a step doubled at 0, at 1, or just after another key still increases strictly', () => {
  for (const [key, kv, steps] of [[[0, 0, 1], xs(9, 0.2, 1), [0]], [[0, 1, 1], xs(0, 1, 9), [1]], [[0, 0.4999999, 0.5, 0.5, 1], xs(0, 0.2, 0.2, 0.8, 1), [0.5]]]) {
    const p = stepTrack(key, kv, 3600); holdsSteps(p.t, p.v, 3600, key, kv, steps, 'edge ' + key); }
});
test('a step in colour and in transparency survives resampling and the merge into one baseColorFactor track', () => {
  const w = pworld(), at = (d) => w.nodes.find((n) => n.def === d);
  at('Col').f = { key: [0, 0.5, 0.5, 1], keyValue: [[1, 0, 0], [1, 0, 0], [0, 0, 1], [0, 0, 1]] }; at('Tr').f = { key: [0, 0.25, 0.25, 1], keyValue: [0, 0, 0.6, 0.6] };
  const g = pgltf(); B.toGltf(g, B.fromWorld(w), (n) => n.def); const c = track(g, 0, byPointer(/materials\/0\/.*baseColorFactor/));
  holdsSteps(c.t, c.v, 4, [0, 0.25, 0.25, 0.5, 0.5, 1], [[1, 0, 0, 1], [1, 0, 0, 1], [1, 0, 0, 0.4], [1, 0, 0, 0.4], [0, 0, 1, 0.4], [0, 0, 1, 0.4]], [0.25, 0.5], 'colour');
});
test('a step in a sequencer keeps only the last value of equal keys', () => {
  const w = pworld(); w.nodes.find((n) => n.def === 'Seq').f = { key: [0, 0.5, 0.5], keyValue: [0, 1, 2] };
  const g = pgltf(); B.toGltf(g, B.fromWorld(w), (n) => n.def); const bee = track(g, 0, byPointer(/nodes\/3\//));
  near(bee.t, [0, 2, 4], 'time'); near(bee.v, [0, 0, 0], 'child 1 is never shown');
});
test('two tracks of one material whose times differ by less than float32 can tell are merged into one strictly increasing track', () => {
  const w = pworld(), at = (d) => w.nodes.find((n) => n.def === d), close = 0.5 - 0.001 / 4 + 1e-11;   // next to the time the colour step's first value moves to
  at('Col').f = { key: [0, 0.5, 0.5, 1], keyValue: [[1, 0, 0], [1, 0, 0], [0, 0, 1], [0, 0, 1]] }; at('Tr').f = { key: [0, close, 1], keyValue: [0, 0.3, 0.6] };
  at('Seq').f = { key: [0, 0.5, 0.5 + 1e-11], keyValue: [0, 1, 2] };
  const g = pgltf(); B.toGltf(g, B.fromWorld(w), (n) => n.def);
  for (const smp of g.animations[0].samplers) { const t = B.accessorReader(g)(smp.input); for (let i = 1; i < t.length; i++) assert.ok(t[i] > t[i - 1], 'time ' + i + ': ' + t[i - 1] + ', ' + t[i]); }
});
test('a step read from glTF (STEP sampler) comes back through X3D as a strictly increasing track with the same jumps', () => {
  const g = gltf(); B.toGltf(g, B.fromWorld(world()), (n) => n.def);
  const a = g.animations.findIndex((x) => x.channels.some(byPath('rotation'))), smp = g.animations[a].samplers[g.animations[a].channels.find(byPath('rotation')).sampler]; smp.interpolation = 'STEP';
  const { ir, mats, roots } = irFromGltf(g), rev = B.toX3D(g, B.accessorReader(g), { node: (i) => ir[i], materials: (i) => (mats[i] ? [mats[i]] : []) });
  const back = gltf(); B.toGltf(back, B.fromWorld(worldOf(roots, rev.nodes, rev.routes)), (n) => n.def);
  const r = track(back, back.animations.findIndex((x) => x.channels.some(byPath('rotation'))), byPath('rotation'));
  for (let i = 1; i < r.t.length; i++) assert.ok(r.t[i] > r.t[i - 1], 'time ' + i + ': ' + r.t[i - 1] + ', ' + r.t[i]);
});

// ---- reverse: glTF KHR_interactivity -> X3D ROUTEs; the composite X3D -> glTF -> X3D -> glTF must keep the canonical behaviour ----
function irFromGltf(g) {   // what the walker would write: a node per glTF node (DEF = its name), Shapes with Materials named after the glTF material
  const mats = (g.materials || []).map((m) => ({ type: 'Material', def: m.name || null, f: { diffuseColor: ((m.pbrMetallicRoughness || {}).baseColorFactor || [1, 1, 1, 1]).slice(0, 3), emissiveColor: (m.emissiveFactor || [0, 0, 0]).slice(), transparency: 1 - ((m.pbrMetallicRoughness || {}).baseColorFactor || [1, 1, 1, 1])[3] } }));
  const ir = g.nodes.map((n) => ({ type: 'Group', def: n.name, f: { visible: !(n.extensions && n.extensions.KHR_node_visibility && n.extensions.KHR_node_visibility.visible === false), children: [] } }));
  g.nodes.forEach((n, i) => { for (const c of n.children || []) ir[i].f.children.push(ir[c]); if (n.mesh !== undefined) for (const p of g.meshes[n.mesh].primitives) ir[i].f.children.push({ type: 'Shape', f: { appearance: { type: 'Appearance', f: { material: mats[p.material] } } } }); });
  const roots = g.scenes[0].nodes.map((i) => ir[i]);
  return { ir, mats, roots };
}
function worldOf(roots, extra, routes) {
  const nodes = [], seen = new Set(), walk = (n) => { if (!n || typeof n !== 'object' || !n.type || seen.has(n)) return; seen.add(n); nodes.push(n); for (const v of Object.values(n.f || {})) { if (Array.isArray(v)) v.forEach(walk); else walk(v); } };
  [...roots, ...extra].forEach(walk); return { children: [...roots, ...extra], nodes, routes };
}
test('reverse: the forward glTF read back into X3D ROUTEs maps forward to the same behaviour (convergence of X3D -> glTF -> X3D -> glTF)', () => {
  for (const [w, g] of [[world(), gltf()], [pworld(), pgltf()]]) {
    const nameOf = (n) => n.def, m = B.fromWorld(w); B.toGltf(g, m, nameOf); const R = B.accessorReader(g), canon0 = B.canon(B.fromGltf(g, R), nameOf);
    const { ir, mats, roots } = irFromGltf(g), rev = B.toX3D(g, R, { node: (i) => ir[i], materials: (i) => (mats[i] ? [mats[i]] : []) });
    assert.ok(rev.ledger.filter((l) => l.mapped).length >= 1); assert.deepStrictEqual(rev.ledger.filter((l) => !l.mapped), []);
    const w2 = worldOf(roots, rev.nodes, rev.routes), m2 = B.fromWorld(w2), g2 = { asset: { version: '2.0' }, scene: 0, scenes: g.scenes, nodes: g.nodes.map((n) => ({ name: n.name, mesh: n.mesh, children: n.children })), meshes: g.meshes, materials: (g.materials || []).map((x) => JSON.parse(JSON.stringify(x))), buffers: [] };
    const res2 = B.toGltf(g2, m2, nameOf); assert.deepStrictEqual(res2.demoted, []);
    const canon2 = B.canon(B.fromGltf(g2, B.accessorReader(g2)), nameOf);
    const strip = (cs) => cs.map((c) => ({ ...c, trigger: c.trigger.replace(/^select:.*/, 'select') }));   // the click group is the TouchSensor's parent: the same node by construction
    assert.deepStrictEqual(B.sameCanon(strip(canon0), strip(canon2), 2e-3), []);
  }
});
