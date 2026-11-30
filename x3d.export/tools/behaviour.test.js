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
