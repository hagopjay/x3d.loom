import test from 'node:test';
import assert from 'node:assert/strict';
import { keyOf, refineDistance, sensorFor } from '../src/x3d-cesium.js';

test('refine distance: 1 m of error, 60 degrees, 16 px', () => {
  const fovy = (w, h) => 2 * Math.atan(Math.tan(Math.PI / 6) * h / w);           // CesiumJS gives 60 degrees to the longer side
  for (const [w, h, want] of [[1280, 720, 69.28], [1920, 1080, 103.92], [3840, 2160, 207.85]]) assert.ok(Math.abs(refineDistance(1, h, fovy(w, h)) - want) < 0.01);
});
test('the nearest sensor above a part wins, and a name is not a prefix', () => {
  const s = [{ def: 'all', path: '' }, { def: 'a', path: 'Site/B1' }, { def: 'door', path: 'Site/B1/Door' }];
  assert.equal(sensorFor(s, 'Site/B1/Door/Leaf').def, 'door');
  assert.equal(sensorFor(s, 'Site/B1/Wall').def, 'a');
  assert.equal(sensorFor(s, 'Site/B10/Wall').def, 'all');
  assert.equal(sensorFor(s.slice(1), 'Site/B10/Wall'), null);
});
test('a key keeps occurrences apart', () => assert.notEqual(keyOf('a/b', 0), keyOf('a/b', 1)));
