// node --test tools/writer.test.js : the writer against cases/writer-cases.json
const test = require('node:test'), assert = require('node:assert'), W = require('../src/writer.js'), C = require('../cases/writer-cases.json');
test('f32 shortest float32 text (W2, W3)', () => { for (const [x, s] of C.f32) assert.strictEqual(W.f32(x), s, String(x)); });
test('f64 shortest float64 text', () => { for (const [x, s] of C.f64) assert.strictEqual(W.f64(x), s, String(x)); });
test('legal xs:ID', () => { for (const [x, s] of C.legalId) assert.strictEqual(W.legalId(x), s); });
test('write cases', () => {
  for (const c of C.write) {
    let kids = c.in;
    if (kids === 'SHARED') { const box = { type: 'Box', def: 'Box_2', f: { size: [1, 2, 3] } }; kids = [{ type: 'Shape', def: 'Shape_1', f: { geometry: box } }, { type: 'Shape', f: { geometry: box } }]; }
    const { xml } = W.write(kids);
    for (const h of c.has) assert.ok(xml.includes(h), c.rule + ': missing ' + h + '\n' + xml);
  }
});
