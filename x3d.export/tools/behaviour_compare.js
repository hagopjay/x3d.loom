// Compare the mapped behaviour of two behaviour_roundtrip.js runs scene by scene (canonical form, src/behaviour-gltf.js sameCanon).
// Used for X3D -> Blender (x3d-blender-io, behaviour graph on) -> X3D: does the exact tier survive Blender unchanged?
// usage: node tools/behaviour_compare.js RUN_A RUN_B [OUT.json]
const fs = require('fs'), path = require('path'), B = require('../src/behaviour-gltf.js');
const [a, b, out] = process.argv.slice(2), A = JSON.parse(fs.readFileSync(path.join(a, 'behaviour.json'))).scenes, Bb = JSON.parse(fs.readFileSync(path.join(b, 'behaviour.json'))).scenes, res = {};
for (const [n, s] of Object.entries(Bb)) { if (!A[n] || !A[n].canon) continue; const d = B.sameCanon(A[n].canon, s.canon || [], 1e-4); res[n] = { equal: d.length === 0, diffs: d.slice(0, 5) }; console.log(n.padEnd(24), d.length ? 'DIFFERS ' + d.slice(0, 3).join('; ') : 'equal'); }
if (out) fs.writeFileSync(out, JSON.stringify(res, null, 1));
