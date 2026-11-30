// node --test tools/interactivity.test.js : src/interactivity.js on small hand-written graphs (the full score needs the public
// sample assets: tools/interactivity_conformance.js). Each case is a spec rule that a wrong runtime would break.
const test = require('node:test'), assert = require('node:assert'), X = require('../src/interactivity.js');
const host = () => { let t = 0; const m = {}; return { now: () => t, advance: (d) => { t += d; }, get: (p, s) => (p in m ? { t: s, v: m[p] } : undefined), set: (p, v) => { m[p] = v.v; return true; }, log() {}, m }; };
const graph = (nodes, extra = {}) => ({ extensions: { KHR_interactivity: { graphs: [Object.assign({ types: [{ signature: 'int' }, { signature: 'float' }, { signature: 'bool' }, { signature: 'float4x4' }], nodes }, extra)] } } });
test('for loop: body runs endIndex - startIndex times, index stays readable, int arithmetic wraps', () => {
  const ops = ['event/onStart', 'flow/for', 'variable/get', 'math/add', 'variable/set'];
  const g = graph([{ declaration: 0, flows: { out: { node: 1 } } }, { declaration: 1, values: { startIndex: { type: 0, value: [2] }, endIndex: { type: 0, value: [7] } }, flows: { loopBody: { node: 4 } } },
    { declaration: 2, configuration: { variable: { value: [0] } } }, { declaration: 3, values: { a: { node: 2, socket: 'value' }, b: { node: 1, socket: 'index' } } },
    { declaration: 4, configuration: { variables: { value: [0] } }, values: { 0: { node: 3, socket: 'value' } } }], { declarations: ops.map((op) => ({ op })), variables: [{ type: 0, value: [2147483640] }] });
  const rt = X.Runtime(g, host()); rt.start();
  assert.strictEqual(rt.variable(0).v, (2147483640 + 2 + 3 + 4 + 5 + 6) | 0);   // wraps past 2^31 - 1
});
test('a float variable without an initial value is NaN (type default), and flow/sequence runs its outputs in id order', () => {
  const ops = ['event/onStart', 'flow/sequence', 'variable/set'];
  const set = (v) => ({ declaration: 2, configuration: { variables: { value: [1] } }, values: { 1: { type: 1, value: [v] } } });
  const g = graph([{ declaration: 0, flows: { out: { node: 1 } } }, { declaration: 1, flows: { b: { node: 3 }, a: { node: 2 }, '10': { node: 4 } } }, set(1), set(2), set(3)], { declarations: ops.map((op) => ({ op })), variables: [{ type: 1 }, { type: 1 }] });
  const rt = X.Runtime(g, host()); assert.ok(Number.isNaN(rt.variable(0).v)); rt.start();
  assert.strictEqual(rt.variable(1).v, 2);   // '10' < 'a' < 'b' in UTF-16 order, so the last one written is b -> 2
});
test('matrices are column-major (spec): matCompose puts the translation in elements 12..14', () => {
  const ops = ['event/onStart', 'variable/set', 'math/matCompose'];
  const g = graph([{ declaration: 0, flows: { out: { node: 1 } } }, { declaration: 1, configuration: { variables: { value: [0] } }, values: { 0: { node: 2, socket: 'value' } } },
    { declaration: 2, values: { translation: { type: 4, value: [1, 2, 3] }, rotation: { type: 5, value: [0, 0, 0, 1] }, scale: { type: 4, value: [1, 1, 1] } } }], { declarations: ops.map((op) => ({ op })), variables: [{ type: 3 }] });
  g.extensions.KHR_interactivity.graphs[0].types.push({ signature: 'float3' }, { signature: 'float4' });
  const rt = X.Runtime(g, host()); rt.start(); assert.deepStrictEqual(rt.variable(0).v.slice(12, 15), [1, 2, 3]);
});
test('setDelay fires done after its duration on the host clock, and an input wired to a missing socket rejects the graph', () => {
  const ops = ['event/onStart', 'flow/setDelay', 'pointer/set'];
  const g = graph([{ declaration: 0, flows: { out: { node: 1 } } }, { declaration: 1, values: { duration: { type: 1, value: [0.5] } }, flows: { done: { node: 2 } } },
    { declaration: 2, configuration: { pointer: { value: ['/nodes/0/translation'] }, type: { value: [1] } }, values: { value: { type: 1, value: [7] } } }], { declarations: ops.map((op) => ({ op })) });
  const h = host(), rt = X.Runtime(g, h); rt.start();
  for (let i = 0; i < 29; i++) { h.advance(1 / 60); rt.tick(); } assert.ok(!('/nodes/0/translation' in h.m));
  for (let i = 0; i < 2; i++) { h.advance(1 / 60); rt.tick(); } assert.strictEqual(h.m['/nodes/0/translation'], 7);
  const bad = graph([{ declaration: 0, flows: { out: { node: 1 } } }, { declaration: 1, configuration: { variables: { value: [0] } }, values: { 0: { node: 2, socket: 'isValid' } } }, { declaration: 2, values: { a: { type: 3, value: new Array(16).fill(0) } } }],
    { declarations: [{ op: 'event/onStart' }, { op: 'variable/set' }, { op: 'math/matDecompose' }], variables: [{ type: 2 }] });
  assert.throws(() => X.Runtime(bad, host()).start(), /invalid graph/);
});
