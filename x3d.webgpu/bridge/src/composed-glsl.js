/* ComposedShader in GLSL, run as written on a WebGL2 engine (Shaders component, X3D 19775-1 Annex: OpenGL shading language binding).
   The body draws a ComposedShader only through a hand-written WGSL port, found by the hash of its sources (WGSL_BY_HASH): any other ComposedShader was drawn with its Material and a note.
   X3D shaders are written in GLSL, so on Babylon's WebGL2 engine the file's own ShaderParts can run unchanged. Nothing in the user's source is rewritten; the bridge feeds what the
   X3D binding names:
     attributes  x3d_Vertex, x3d_Normal, x3d_TexCoord0 (and x3d_TexCoord), x3d_Color: extra vertex buffers that copy position, normal, uv and color (a vec4 attribute fed 3 floats gets w = 1,
                 as OpenGL does it, so vec3 and vec4 declarations both work)
     matrices    x3d_ModelViewMatrix, x3d_ProjectionMatrix, x3d_ModelViewProjectionMatrix, x3d_NormalMatrix (mat3, the inverse transpose of the model-view), x3d_ModelMatrix,
                 x3d_ViewMatrix, x3d_CameraSpaceMatrix (the inverse of the view), set for each mesh when it binds
     material    x3d_Material.{ambientIntensity, diffuseColor, specularColor, emissiveColor, shininess, transparency} from the Appearance's Material
     lights      x3d_NumLights and x3d_LightSource[i].{type, color, intensity, ambientIntensity, location, direction, attenuation, radius, beamWidth, cutOffAngle}, in eye space,
                 from the scene's Babylon lights (type 1 directional, 2 point, 3 spot, the X_ITE numbering)
     fields      every field the ComposedShader declares, by the GLSL type the source declares it with: float, int, bool, vec2/3/4, mat3/4, arrays of them, and sampler2D for an SFNode texture
   The program is compiled by Babylon (which turns GLSL ES 1.0 into 3.0 on WebGL2). A program that does not compile or link draws the shape with its Material, with the compiler's message in a note.
   WebGPU keeps the old behaviour (ports only): Babylon's WebGPU engine takes WGSL. */
{
  const ATTR = { x3d_Vertex: ['position', 3], x3d_Normal: ['normal', 3], x3d_TexCoord0: ['uv', 2], x3d_TexCoord: ['uv', 2], x3d_Color: ['color', 4] };
  const MAT = ['ambientIntensity', 'diffuseColor', 'specularColor', 'emissiveColor', 'shininess', 'transparency'];
  const LIGHT = ['type', 'color', 'intensity', 'ambientIntensity', 'location', 'direction', 'attenuation', 'radius', 'beamWidth', 'cutOffAngle'];
  const MAXL = 8;
  const isGL = (body) => !!(body.engine && !body.engine.isWebGPU && !(BABYLON.WebGPUEngine && body.engine instanceof BABYLON.WebGPUEngine));
  const strip = (src) => src.replace(/\/\*[\s\S]*?\*\//g, ' ').replace(/\/\/[^\n]*/g, ' ');
  /* the uniforms a source declares: name -> { type, array } (struct members are listed by the caller) */
  const uniforms = (src) => {
    const out = new Map(), re = /\buniform\s+(?:(?:lowp|mediump|highp)\s+)?(\w+)\s+(\w+)\s*(?:\[\s*(\w+)\s*\])?\s*;/g;
    for (let m; (m = re.exec(strip(src)));) out.set(m[2], { type: m[1], array: m[3] ? (parseInt(m[3], 10) || MAXL) : 0 });
    return out;
  };
  const attributes = (src) => { const out = new Set(), re = /\b(?:attribute|in)\s+(?:(?:lowp|mediump|highp)\s+)?\w+\s+(x3d_\w+)\s*;/g; for (let m; (m = re.exec(strip(src)));) if (ATTR[m[1]]) out.add(m[1]); return out; };
  const withPrecision = (fs) => {
    if (/\bprecision\s+(lowp|mediump|highp)\s+float\s*;/.test(strip(fs))) return fs;
    const v = /^\s*#version[^\n]*\n/.exec(fs);
    return v ? v[0] + 'precision highp float;\n' + fs.slice(v[0].length) : 'precision highp float;\n' + fs;
  };
  /* the binding's struct types and constants, for a source that uses them without declaring them (X_ITE declares them for the author) */
  const HEAD = {
    x3d_MaterialParameters: 'struct x3d_MaterialParameters { float ambientIntensity; vec3 diffuseColor; vec3 specularColor; vec3 emissiveColor; float shininess; float transparency; };',
    x3d_LightSourceParameters: 'struct x3d_LightSourceParameters { mediump int type; vec3 color; float intensity; float ambientIntensity; vec3 location; vec3 direction; vec3 attenuation; float radius; float beamWidth; float cutOffAngle; };',
  };
  const DEFS = { x3d_MaxLights: MAXL, x3d_DirectionalLight: 1, x3d_PointLight: 2, x3d_SpotLight: 3 };
  const withHead = (src) => {
    const code = strip(src), add = [];
    for (const [k, v] of Object.entries(DEFS)) if (new RegExp('\\b' + k + '\\b').test(code) && !new RegExp('#define\\s+' + k + '\\b').test(code)) add.push(`#define ${k} ${v}`);
    for (const [k, v] of Object.entries(HEAD)) if (new RegExp('\\b' + k + '\\b').test(code) && !new RegExp('struct\\s+' + k + '\\b').test(code)) add.push(v);
    if (!add.length) return src;
    const v = /^\s*#version[^\n]*\n/.exec(src);
    // after the version line and the precision statements, so the struct gets the default precision
    const head = v ? v[0] : '', rest = v ? src.slice(v[0].length) : src, pm = /^(\s*precision[^;]*;\s*)*/.exec(rest)[0];
    return head + pm + add.join('\n') + '\n' + rest.slice(pm.length);
  };
  const sources = (cs) => {
    const src = { VERTEX: '', FRAGMENT: '' };
    for (const part of cs.f.parts || []) if (part.type === 'ShaderPart') src[String(part.f.type || 'VERTEX').toUpperCase()] = shaderSource(part);
    return src;
  };

  const _mf = Body.prototype.materialsFor;
  Body.prototype.materialsFor = function (shape, g, app) {
    const cs = app && (app.f.shaders || []).find((s) => s.type === 'ComposedShader');
    if (cs && isGL(this) && g.type !== 'Text' && !(typeof WGSL_BY_HASH !== 'undefined' && WGSL_BY_HASH[this.shaderKey(cs)]) && /^(GLSL)?$/i.test(String(cs.f.language || 'GLSL'))) {
      const src = sources(cs);
      if (src.VERTEX && src.FRAGMENT) return [{ kind: 'glsl', cs, mat: app.f.material, src, deps: [cs, app.f.material].filter(Boolean) }];
    }
    return _mf.call(this, shape, g, app);
  };

  const _mm = Body.prototype.makeMaterial;
  Body.prototype.makeMaterial = function (shape, g, spec, mesh) {
    if (spec.kind !== 'glsl') return _mm.call(this, shape, g, spec, mesh);
    return BR.glsl.material(this, shape, g, spec, mesh);
  };

  const _rs = Body.prototype.refreshShader;
  Body.prototype.refreshShader = function (m, cs) { if (m && m._x3dGlsl) return BR.glsl.fields(this, m, cs); return _rs.call(this, m, cs); };

  BR.glsl = {
    material(body, shape, g, spec, mesh) {
      const { cs, src } = spec, vs = withHead(src.VERTEX), fs = withHead(withPrecision(src.FRAGMENT));
      const U = new Map([...uniforms(vs), ...uniforms(fs)]), A = new Set([...attributes(vs)]);
      // the extra vertex buffers (the geometry is shared by the shapes that use it; the copies are harmless to the others)
      if (mesh && mesh.getVerticesData) for (const a of A) {
        const [kind, size] = ATTR[a];
        if (mesh.isVerticesDataPresent(a)) continue;
        if (mesh.isVerticesDataPresent(kind)) mesh.setVerticesData(a, mesh.getVerticesData(kind), false, size);
        else if (kind === 'color') mesh.setVerticesData(a, new Float32Array(mesh.getTotalVertices() * 4).fill(1), false, 4);   // no Color node: white, as X_ITE feeds it
      }
      const names = [];
      for (const [n, u] of U) {
        if (u.type === 'x3d_MaterialParameters') for (const k of MAT) names.push(n + '.' + k);
        else if (u.type === 'x3d_LightSourceParameters') for (let i = 0; i < (u.array || MAXL); i++) for (const k of LIGHT) names.push(`${n}[${i}].${k}`);
        else names.push(n);
      }
      if (U.has('x3d_NumLights') && !names.includes('x3d_NumLights')) names.push('x3d_NumLights');
      const samplers = [...U].filter(([, u]) => /^sampler/.test(u.type)).map(([n]) => n);
      const m = new BABYLON.ShaderMaterial('glsl-' + (cs.def || cs.id), body.scene, { vertexSource: vs, fragmentSource: fs },
        { attributes: [...A], uniforms: names.filter((n) => !samplers.includes(n)), samplers, shaderLanguage: BABYLON.ShaderLanguage.GLSL, needAlphaBlending: false });
      m._x3dGlsl = { U, cs, mat: spec.mat };
      // the body's rule (makeMaterial, phong): data geometry is wound counter-clockwise, Babylon's own Box, Sphere and Cylinder the other way in this right-handed scene
      let gd = null; try { gd = body.geometryData(g); } catch (e) { /* a primitive has no vertex data */ }
      m.backFaceCulling = g.f.solid === true;
      m.sideOrientation = gd && gd.pos ? BABYLON.Material.CounterClockWiseSideOrientation : BABYLON.Material.ClockWiseSideOrientation;
      const tr = spec.mat && spec.mat.f && spec.mat.f.transparency > 0;
      if (tr) { m.needAlphaBlending = () => true; m.alphaMode = BABYLON.Engine.ALPHA_COMBINE; }
      m.onError = (effect, errors) => {
        body.note('ComposedShader ' + (cs.def || '') + ' did not compile on WebGL2, drawn with its Material: ' + String(errors || '').split('\n').filter(Boolean).slice(0, 3).join(' | ').slice(0, 300));
        if (mesh && !mesh.isDisposed()) {
          const fb = _mm.call(body, shape, g, spec.mat && spec.mat.type === 'Material' ? { kind: 'phong', mat: spec.mat, deps: [spec.mat] } : { kind: 'unlit', tex: null, deps: [] }, mesh);
          mesh.material = fb;
        }
      };
      m.onBindObservable.add((mm) => BR.glsl.bind(body, m, mm));
      BR.glsl.fields(body, m, cs);
      return m;
    },
    /* the field values, by the type the GLSL source declares (a field the source does not use is skipped) */
    fields(body, m, cs) {
      const { U } = m._x3dGlsl;
      for (const [name, def] of Object.entries(cs.fdefs || {})) {
        if (['language', 'parts', 'activate', 'isSelected', 'isValid', 'metadata'].includes(name)) continue;
        const u = U.get(name); if (!u) continue;
        const v = cs.f[name], t = u.type;
        try {
          if (/^sampler/.test(t)) { const tx = v && body.tex(v); if (tx) m.setTexture(name, tx); continue; }
          const flat = Array.isArray(v) ? v.flat(Infinity).map(Number) : [typeof v === 'boolean' ? (v ? 1 : 0) : Number(v)];
          if (u.array) { if (t === 'int' || t === 'bool') m.setInts ? m.setInts(name, flat.map((x) => x | 0)) : m.setFloats(name, flat); else m.setFloats(name, flat); continue; }
          if (t === 'float') m.setFloat(name, flat[0]);
          else if (t === 'int' || t === 'bool') m.setInt(name, flat[0] | 0);
          else if (t === 'vec2') m.setVector2(name, new BABYLON.Vector2(flat[0], flat[1]));
          else if (t === 'vec3') m.setVector3(name, new BABYLON.Vector3(flat[0], flat[1], flat[2]));
          else if (t === 'vec4') m.setVector4(name, new BABYLON.Vector4(flat[0], flat[1], flat[2], flat[3] ?? 1));
          else if (t === 'mat3') m.setMatrix3x3(name, Float32Array.from(flat.slice(0, 9)));
          else if (t === 'mat4') m.setMatrix(name, BABYLON.Matrix.FromArray(flat.slice(0, 16)));
        } catch (e) { /* a value the program cannot take */ }
        void def;
      }
    },
    /* the X3D binding's built-in values for one mesh as it is drawn */
    bind(body, m, mesh) {
      const e = m.getEffect(); if (!e || !mesh) return;
      const { U, mat } = m._x3dGlsl, sc = body.scene, cam = sc.activeCamera; if (!cam) return;
      const W = mesh.getWorldMatrix(), V = sc.getViewMatrix(), P = sc.getProjectionMatrix(), MV = W.multiply(V);
      const has = (n) => U.has(n);
      if (has('x3d_ModelViewMatrix')) e.setMatrix('x3d_ModelViewMatrix', MV);
      if (has('x3d_ProjectionMatrix')) e.setMatrix('x3d_ProjectionMatrix', P);
      if (has('x3d_ModelViewProjectionMatrix')) e.setMatrix('x3d_ModelViewProjectionMatrix', MV.multiply(P));
      if (has('x3d_ModelMatrix')) e.setMatrix('x3d_ModelMatrix', W);
      if (has('x3d_ViewMatrix')) e.setMatrix('x3d_ViewMatrix', V);
      if (has('x3d_CameraSpaceMatrix')) e.setMatrix('x3d_CameraSpaceMatrix', BABYLON.Matrix.Invert(V));
      if (has('x3d_NormalMatrix')) {
        const N = BABYLON.Matrix.Invert(MV).transpose(), a = N.m;
        // GLSL reads a mat3 column by column; Babylon's array is the row-vector form, which is that order already
        e.setMatrix3x3('x3d_NormalMatrix', new Float32Array([a[0], a[1], a[2], a[4], a[5], a[6], a[8], a[9], a[10]]));
      }
      for (const [n, u] of U) {
        if (u.type === 'x3d_MaterialParameters') {
          const f = mat && mat.f ? mat.f : { ambientIntensity: 0.2, diffuseColor: [0.8, 0.8, 0.8], specularColor: [0, 0, 0], emissiveColor: [0, 0, 0], shininess: 0.2, transparency: 0 };
          e.setFloat(n + '.ambientIntensity', f.ambientIntensity ?? 0.2);
          for (const k of ['diffuseColor', 'specularColor', 'emissiveColor']) { const c = f[k] || [0, 0, 0]; e.setFloat3(n + '.' + k, c[0], c[1], c[2]); }
          e.setFloat(n + '.shininess', f.shininess ?? 0.2); e.setFloat(n + '.transparency', f.transparency ?? 0);
        } else if (u.type === 'x3d_LightSourceParameters') {
          const lights = sc.lights.filter((l) => l.isEnabled() && l.intensity > 0 && (l instanceof BABYLON.DirectionalLight || l instanceof BABYLON.PointLight || l instanceof BABYLON.SpotLight || l instanceof BABYLON.HemisphericLight)).slice(0, u.array || MAXL);
          lights.forEach((l, i) => {
            const k = `${n}[${i}].`, d = l.diffuse || new BABYLON.Color3(1, 1, 1);
            const type = l instanceof BABYLON.SpotLight ? 3 : l instanceof BABYLON.PointLight ? 2 : 1;
            e.setInt(k + 'type', type); e.setFloat3(k + 'color', d.r, d.g, d.b); e.setFloat(k + 'intensity', l.intensity); e.setFloat(k + 'ambientIntensity', 0);
            const dir = l instanceof BABYLON.HemisphericLight ? l.direction.scale(-1) : l.direction || new BABYLON.Vector3(0, 0, -1);
            const dv = BABYLON.Vector3.TransformNormal(dir, V).normalize(), pv = BABYLON.Vector3.TransformCoordinates(l.getAbsolutePosition ? l.getAbsolutePosition() : l.position || BABYLON.Vector3.Zero(), V);
            e.setFloat3(k + 'direction', dv.x, dv.y, dv.z); e.setFloat3(k + 'location', pv.x, pv.y, pv.z);
            e.setFloat3(k + 'attenuation', 1, 0, 0); e.setFloat(k + 'radius', l.range > 0 && isFinite(l.range) ? l.range : 1e9);
            e.setFloat(k + 'beamWidth', l.angle ? l.angle / 2 : Math.PI / 4); e.setFloat(k + 'cutOffAngle', l.angle ? l.angle / 2 : Math.PI / 2);
          });
          if (U.has('x3d_NumLights')) e.setInt('x3d_NumLights', lights.length);
        }
      }
      if (U.has('x3d_NumLights') && ![...U.values()].some((u) => u.type === 'x3d_LightSourceParameters')) e.setInt('x3d_NumLights', 0);
    },
  };
}
