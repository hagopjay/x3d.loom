// The WGSL -> GLSL translator of the WebGL2 backend (src/webgl2.js), in Node: no browser, no Babylon.
// tools/wgsl-corpus/ holds every distinct WGSL program the body wrote for the scene fixtures (the volume programs the render styles
// generate, and the body's own unlit, ribbon, point quad, hatch and vol3d shaders), captured from a run of all fixtures. The browser side
// (each translation compiled by WebGL2 on SwiftShader, and the scene fixtures run with --webgl2) is in run-tests.js.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const ctx = { console };
ctx.globalThis = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(path.join(__dirname, '..', 'src', 'webgl2.js'), 'utf8'), ctx);
const T = ctx.X3DWgslToGlsl;
const tr = (src, stage = 'fragment') => T.translate(src, stage);
const FRAG = (body, decl = '') => `uniform a: vec3f;\nuniform s: f32;\nvarying vL: vec3f;\n${decl}\n@fragment\nfn main(input: FragmentInputs) -> FragmentOutputs {\n${body}\n  fragmentOutputs.color = vec4f(1.0);\n}`;

test('every program in the corpus translates', () => {
  const dir = path.join(__dirname, 'wgsl-corpus');
  const files = fs.readdirSync(dir).filter((f) => f.endsWith('.wgsl'));
  assert.ok(files.length >= 40, 'corpus present');
  for (const f of files) {
    const stage = f.includes('.vertex.') ? 'vertex' : 'fragment';
    const g = tr(fs.readFileSync(path.join(dir, f), 'utf8'), stage);
    assert.match(g, /void main\(void\) \{/, f);
    assert.doesNotMatch(g, /\buniforms\.|fragmentInputs|fragmentOutputs|vertexInputs|vertexOutputs|\bvec[234]f\b|\bf32\b|textureSampleLevel|\blet\b/, f);
    if (stage === 'fragment') assert.match(g, /gl_FragColor/, f); else assert.match(g, /gl_Position/, f);
  }
});

test('let gets its type from the expression; abstract integers become floats where GLSL needs them', () => {
  const g = tr(FRAG('  let x = uniforms.s * 2;\n  let v = uniforms.a * 3 + vec3f(1);\n  var k = 0;\n  k = k + 1;'));
  assert.match(g, /float x = \(s \* 2\.0\);/);
  assert.match(g, /vec3 v = \(\(a \* 3\.0\) \+ vec3\(1\.0\)\);/);
  assert.match(g, /int k = 0;/);
});

test('vector comparisons and select become lessThan and mix; a scalar select a ternary', () => {
  const g = tr(FRAG('  let m = select(uniforms.a, vec3f(1e-9), abs(uniforms.a) < vec3f(1e-9));\n  let t = select(0.0, 1.0, uniforms.s > 0.5);\n  if (any(m > vec3f(2.0))) { discard; }'));
  assert.match(g, /mix\(a, vec3\(1e-9\), lessThan\(abs\(a\), vec3\(1e-9\)\)\)/);
  assert.match(g, /\(\(\(s > 0\.5\)\) \? \(1\.0\) : \(0\.0\)\)/);
  assert.match(g, /any\(greaterThan\(m, vec3\(2\.0\)\)\)/);
});

test('float % keeps WGSL truncation (GLSL mod floors)', () => {
  const g = tr(FRAG('  let r = uniforms.s % 2.0;'));
  assert.match(g, /\(s - 2\.0 \* trunc\(s \/ 2\.0\)\)/);
});

test('switch cases end in break (WGSL never falls through); loop becomes for (;;)', () => {
  const g = tr(FRAG('  var c = 0.0;\n  let k = i32(uniforms.s) % 3;\n  switch (k) {\n    case 0: { c = 1.0; }\n    case 1, 2: { c = 2.0; }\n    default: {}\n  }\n  loop { if (c > 3.0) { break; } c = c + 1.0; }'));
  assert.match(g, /case 0: \{\n\s+c = 1\.0;\n\s+\}\n\s+break;/);
  assert.match(g, /case 1: case 2: \{/);
  assert.match(g, /default: \{\n\s+\}\n\s+break;/);
  assert.match(g, /for \(;;\) \{/);
});

test('a local named like a uniform gets a suffix (WGSL reaches uniforms through uniforms.x, GLSL would shadow them)', () => {
  const g = tr(FRAG('  let a = uniforms.a * 0.5;\n  let b = a + uniforms.a;'));
  assert.match(g, /vec3 a_l = \(a \* 0\.5\);/);
  assert.match(g, /vec3 b = \(a_l \+ a\);/);
});

test('textures: samplers vanish, textureSampleLevel becomes textureLod, textureDimensions textureSize', () => {
  const g = tr(FRAG('  let o = vec3f(1.0) / vec3f(textureDimensions(vol, 0));\n  let c = textureSampleLevel(vol, volSampler, o, 0.0);', 'var volSampler: sampler;\nvar vol: texture_3d<f32>;'));
  assert.match(g, /uniform highp sampler3D vol;/);
  assert.doesNotMatch(g, /volSampler/);
  assert.match(g, /vec3\(textureSize\(vol, 0\)\)/);
  assert.match(g, /vec4 c = textureLod\(vol, o, 0\.0\);/);
});

test('functions get prototypes, so a call may come before the definition as in WGSL', () => {
  const g = tr(FRAG('  let x = later(uniforms.s);', 'fn later(v: f32) -> f32 { return v * 2.0; }'));
  assert.match(g, /float later\(float v\);\n/);
});

test('what it does not know it refuses (the caller then draws flat)', () => {
  assert.throws(() => tr('struct S { a: f32 };\n' + FRAG('')), /unsupported/);
  assert.throws(() => tr(FRAG('  loop { continuing { } }')), /continuing/);
  assert.throws(() => tr(FRAG('  let p = &x;')), /pointer/);
  assert.throws(() => tr(FRAG('', 'var<private> q: f32;')), /address space/);
});
