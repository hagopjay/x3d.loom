// node --test tools/walk.test.js : walk-three.js reads back what the three.js bridge body encodes, with the body's own encoder
// (needs x3d.threejs/bridge/node_modules). No browser.
const test = require('node:test'), assert = require('node:assert'), path = require('path'), vm = require('vm');
const BRIDGE = path.join(__dirname, '..', '..', 'x3d.threejs', 'bridge'), THREE = require(path.join(BRIDGE, 'node_modules', 'three', 'build', 'three.cjs'));
const { walkThree } = require('../src/walk-three.js'), bundle = require(path.join(BRIDGE, 'tools', 'bundle.js'));
function body() {   // the body bundle in a bare context, as the bridge's tooling test loads it
  const ctx = vm.createContext({ window: {}, THREE, console, performance, setTimeout, clearTimeout, requestAnimationFrame: () => 0, document: {}, navigator: {}, location: { href: '' }, URL, fetch: () => {}, TextDecoder, TextEncoder });
  vm.runInContext(bundle('body'), ctx); return ctx.window.Body;
}
function walked(colours, mat) {   // two segments, drawn 4 pixels wide by the bridge, walked with its tags absent
  const Body = body(), lg = new THREE.BufferGeometry(); lg.setAttribute('position', new THREE.BufferAttribute(Float32Array.from([-1, -1, 0, 1, -1, 0, 1, -1, 0, 0, 1, 0]), 3));
  const w = Body.prototype.wideLines.call({ screenU: { res: { value: null }, ratio: { value: 1 } } }, lg, colours, 4); Body.prototype.refreshPlain.call({}, w.mat, mat, !!colours);
  const root = new THREE.Group(); root.add(new THREE.Mesh(w.geo, w.mat));
  const r = walkThree({ THREE, root, scene: new THREE.Scene(), convention: 'bridge' }), shapes = r.ir.f.children.filter((n) => n.type === 'Shape');
  assert.strictEqual(shapes.length, 1); return { shape: shapes[0], losses: r.losses };
}
const near = (got, want) => { assert.strictEqual(got.length, want.length, String(got)); want.forEach((x, i) => assert.ok(Math.abs(got[i] - x) < 1e-6, i + ': ' + got)); };
test('a wide line of the bridge is written as an IndexedLineSet with its width and emissive colour, not as flat triangles', () => {
  const { shape, losses } = walked(null, { f: { emissiveColor: [1, 1, 0], transparency: 0.25 } }), g = shape.f.geometry, a = shape.f.appearance.f;
  assert.strictEqual(g.type, 'IndexedLineSet'); near(g.f.coord.f.point, [-1, -1, 0, 1, -1, 0, 1, -1, 0, 0, 1, 0]); assert.deepStrictEqual(g.f.coordIndex, [0, 1, -1, 2, 3]);
  assert.strictEqual(a.material.type, 'UnlitMaterial'); near(a.material.f.emissiveColor, [1, 1, 0]); near([a.material.f.transparency], [0.25]); assert.strictEqual(a.lineProperties.f.linewidthScaleFactor, 4);
  assert.deepStrictEqual(losses.filter((l) => /Shader/.test(l)), []);
});
test('a wide line with a colour per vertex keeps the colours at their ends', () => {
  const { shape } = walked(Float32Array.from([1, 0, 0, 0, 1, 0, 0, 1, 0, 0, 0, 1]), { f: { emissiveColor: [1, 1, 0] } }), g = shape.f.geometry;
  assert.strictEqual(g.f.color.type, 'Color'); near(g.f.color.f.color, [1, 0, 0, 0, 1, 0, 0, 1, 0, 0, 0, 1]);
});
