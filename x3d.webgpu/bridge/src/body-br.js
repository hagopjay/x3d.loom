/* Bridge kit, Babylon side. Concatenated after brain/body.js and body-cam.js (Body is a class in the bundle scope). A node the kit owns is built by its own spec.build;
   a node with no build is an event or data node the reader runs, and the body stays silent about it instead of noting "skipped". Types the kit does not own go to the stock build. */
{
  const _build = Body.prototype.build;
  Body.prototype.build = function (n, parent, chain) {
    const s = R.bridge.specs.get(n && n.type);
    if (s) return s.build ? s.build(this, n, parent, chain) : null;
    return _build.call(this, n, parent, chain);
  };
  const _changed = Body.prototype.changed;
  Body.prototype.changed = function (node, field) {
    const s = R.bridge.specs.get(node.type);
    if (s && s.changed) s.changed(this, node, field);
    return _changed.call(this, node, field);
  };
}

/* a pointer ray with layers: the layers that are drawn are tried from the top one down (each through its own camera and its own mask bit); a layer with pointerEvents FALSE is passed over, a layer that is
   not drawn (not in order, or visible FALSE) is never hit; the first layer that has a hit wins whatever its depth, as in X_ITE 16.6.0 (the world is layer 0) */
{
  const _pick = Body.prototype.pickMesh;
  Body.prototype.pickMesh = function (x, y) {
    const st = this._layers, cams = this.scene.activeCameras; if (!cams || !cams.length || (!st && !this._wvp)) return _pick.call(this, x, y);
    const r = this.canvas.getBoundingClientRect(), sx = this.engine.getRenderWidth() / r.width, sy = this.engine.getRenderHeight() / r.height, fx = (x - r.left) / r.width, fy = 1 - (y - r.top) / r.height;
    for (let i = cams.length - 1; i >= 0; i--) {
      const cam = cams[i], it = st && st.items.find((q) => q && q.cam === cam), vp = cam.viewport;
      if (it && it.layer.f.pointerEvents === false) continue;
      if (fx < vp.x || fx > vp.x + vp.width || fy < vp.y || fy > vp.y + vp.height) continue;          // the pointer is outside the layer's (or viewport's) rectangle
      const hit = this.scene.pick((x - r.left) * sx, (y - r.top) * sy, (m) => m.isPickable && m.isEnabled() && m.isVisible && m.metadata && m.metadata.pick && (m.layerMask & cam.layerMask) !== 0, false, cam);
      if (hit && hit.hit) return hit;
    }
    return new BABYLON.PickingInfo();
  };
}

/* pointer drag sensors: a press on a Shape starts every drag sensor (a spec with dragStart) that is a child of the Shape's nearest group that has one; the ray is expressed in that group's
   frame as it was at the press. A press that starts a drag does not orbit the camera. */
{
  const _setWorld = Body.prototype.setWorld;
  const live = {}; R.bridge.live = (k) => (live[k] ||= new Set());     // nodes of one kind in the world on screen (key sensors), emptied when the world is replaced
  Body.prototype.setWorld = function (...a) { R.bridge.body = this; for (const s of Object.values(live)) s.clear(); this.texCache.clear(); /* node ids restart in every world: a texture cached under an old id would be handed to the new world */ return _setWorld.apply(this, a); };
  const _click = Body.prototype.click;
  Body.prototype.click = function (x, y) {          // a click under an Anchor follows it, the nearest Anchor wins
    _click.call(this, x, y);
    const hit = this.pickMesh(x, y); if (!hit || !hit.hit) return;
    for (const t of this.sensorsFor(hit.pickedMesh)) if (t.node.type === 'GeoTouchSensor') this.geoHit(t, hit);
    for (const g of (hit.pickedMesh.metadata && hit.pickedMesh.metadata.chain) || []) if (g.type === 'Anchor') { if (g.f.load !== false) R.bridge.specs.get('Anchor').activate(this, g); break; }
  };
  const _init = Body.prototype.init;
  Body.prototype.init = async function (...a) { const r = await _init.apply(this, a); R.bridge.pointerInit(this); R.bridge.keyInit(this); return r; };
  /* key sensors: the canvas takes focus (tabindex), key down and up go to every enabled KeySensor and StringSensor of the world, losing focus lets go of held modifiers */
  R.bridge.keyInit = (body) => {
    const cv = body.canvas; if (cv.tabIndex < 0) cv.tabIndex = 0; cv.style.outline = 'none';
    const each = (fn, e) => { let used = false; for (const n of live.key || []) if (R.bridge.specs.get(n.type)[fn](n, e)) used = true; return used; };
    cv.addEventListener('keydown', (e) => { if (each('keydown', e)) e.preventDefault(); });
    cv.addEventListener('keyup', (e) => { if (each('keyup', e)) e.preventDefault(); });
    cv.addEventListener('blur', () => { for (const n of live.key || []) R.bridge.specs.get(n.type).release(n); });
  };
  /* hover: a drag sensor is over (isOver) while the pointer is on its shape, like a TouchSensor; only the TouchSensor reports hitPoint_changed on hover (the drag sensors have no such field) */
  Body.prototype.sensorsFor = function (mesh) {
    const chain = (mesh.metadata && mesh.metadata.chain) || [];
    for (const g of chain) {
      const ts = (g.f.children || []).filter((c) => c.f.enabled && (c.type === 'TouchSensor' || c.type === 'GeoTouchSensor' || (R.bridge.specs.get(c.type) || {}).dragStart));
      if (ts.length) return ts.map((t) => ({ node: t, group: g }));
    }
    return [];
  };
  Body.prototype.setOver = function (sens, hit) {
    const old = this.ptr.over || [], now = sens.map((s) => s.node);
    for (const n of old) if (!now.includes(n)) R.hooks.fire(n, 'isOver', false);
    for (const s of sens) {
      if (!old.includes(s.node)) R.hooks.fire(s.node, 'isOver', true);
      if (hit && s.node.type === 'TouchSensor') R.hooks.fire(s.node, 'hitPoint_changed', this.localPoint(s.group, hit.pickedPoint));
      else if (hit && s.node.type === 'GeoTouchSensor') this.geoHit(s, hit);
    }
    this.ptr.over = now;
    this.canvas.classList.toggle('is-over-sensor', now.length > 0);
  };
  /* GeoTouchSensor hit outputs, in X_ITE's order: hitTexCoord_changed, hitNormal_changed, hitPoint_changed (all in the sensor's group frame), then hitGeoCoord_changed = the geographic reading of that
     LOCAL hitPoint through the sensor's own geoSystem and GeoOrigin. X_ITE 16.6.0 does exactly that, so under a Transform or a GeoLocation it is not the true position of the hit: followed on purpose. */
  Body.prototype.geoHit = function (s, hit) {
    const rec = this.rec.get(s.group.id), M = rec && rec.tn ? rec.tn.computeWorldMatrix(true) : BABYLON.Matrix.Identity(), inv = M.clone().invert(), V = BABYLON.Vector3;
    const uv = hit.getTextureCoordinates && hit.getTextureCoordinates(), nw = hit.getNormal && hit.getNormal(true, true), n = nw && V.TransformNormal(nw, inv).normalize();
    const p = this.localPoint(s.group, hit.pickedPoint), id = s.node;
    if (uv) R.hooks.fire(id, 'hitTexCoord_changed', [uv.x, 1 - uv.y]);     // the body's meshes carry v flipped (images are not turned over)
    if (n) R.hooks.fire(id, 'hitNormal_changed', [n.x, n.y, n.z]);
    R.hooks.fire(id, 'hitPoint_changed', p);
    R.hooks.fire(id, 'hitGeoCoord_changed', Array.from(BR.geo.geoOf(id, p)));
  };
  R.bridge.pointerInit = (body) => {
    const cv = body.canvas, V = BABYLON.Vector3; let drag = null;
    const px = (e) => { const r = cv.getBoundingClientRect(); return [(e.clientX - r.left) * body.engine.getRenderWidth() / r.width, (e.clientY - r.top) * body.engine.getRenderHeight() / r.height]; };
    // the ray through render pixel (x, y), and the helpers a sensor may need, all in the frame of the sensor's group as it was at the press (M = that frame's matrix, inv its inverse)
    const frame = (inv, M) => {
      const cam = body.scene.activeCamera, rl = (x, y) => {
        const pr = body.scene.createPickingRay(x, y, BABYLON.Matrix.IdentityReadOnly, cam), o = V.TransformCoordinates(pr.origin, inv), d = V.TransformNormal(pr.direction, inv);
        return { o: [o.x, o.y, o.z], d: [d.x, d.y, d.z] };
      };
      const vp = cam.viewport.toGlobal(body.engine.getRenderWidth(), body.engine.getRenderHeight()), tm = body.scene.getTransformMatrix();
      const scr = (p) => { const s = V.Project(V.TransformCoordinates(new V(p[0], p[1], p[2]), M), BABYLON.Matrix.IdentityReadOnly, tm, vp); return [s.x, s.y]; };
      // the camera as the sensor sees it: where it is, and the unit vector that points back out of the screen (towards the viewer), both in the sensor's frame
      const eye = V.TransformCoordinates(cam.globalPosition, inv), fw = V.TransformNormal(cam.getForwardRay(1).direction, inv).normalize();
      return { ray: rl, scr, cam: { pos: [eye.x, eye.y, eye.z], back: [-fw.x, -fw.y, -fw.z] } };
    };
    /* TouchSensor (19775-1 20.4.4): isActive is TRUE from the press to the release, and touchTime goes out at the release when the pointer is still on the sensor's geometry */
    let touch = null; const touching = (e) => { const h = body.pickMesh(e.clientX, e.clientY); return h && h.hit ? body.sensorsFor(h.pickedMesh).filter((s) => s.node.type === 'TouchSensor').map((s) => ({ ...s, hit: h })) : []; };
    cv.addEventListener('pointerdown', (e) => {
      body.touchTold = false; if (e.button !== 0) return;
      touch = touching(e); for (const s of touch) { R.hooks.fire(s.node, 'hitPoint_changed', body.localPoint(s.group, s.hit.pickedPoint)); R.hooks.fire(s.node, 'isActive', true); }
    }, true);
    const letGo = (e) => {
      if (!touch) return; const here = e.type === 'pointerup' ? touching(e).map((s) => s.node) : [], now = (performance.timeOrigin + performance.now()) / 1000;
      for (const s of touch) { if (here.includes(s.node)) R.hooks.fire(s.node, 'hitPoint_changed', body.localPoint(s.group, s.hit.pickedPoint)); R.hooks.fire(s.node, 'isActive', false); if (here.includes(s.node)) R.hooks.fire(s.node, 'touchTime', now); }
      body.touchTold = touch.length > 0; touch = null;
    };
    cv.addEventListener('pointerup', letGo, true); cv.addEventListener('pointercancel', letGo, true);
    cv.addEventListener('pointerdown', (e) => {
      if (e.button !== 0) return;
      const hit = body.pickMesh(e.clientX, e.clientY); if (!hit || !hit.hit) return;
      for (const g of (hit.pickedMesh.metadata && hit.pickedMesh.metadata.chain) || []) {
        const sens = (g.f.children || []).filter((c) => { const s = R.bridge.specs.get(c.type); return s && s.dragStart && c.f.enabled !== false; });
        if (!sens.length) continue;
        const rec = body.rec.get(g.id), M = (rec && rec.tn ? rec.tn.computeWorldMatrix(true) : BABYLON.Matrix.Identity()).clone(), inv = M.clone().invert();
        const fr = frame(inv, M), pt = px(e), rl = fr.ray(pt[0], pt[1]), hp = V.TransformCoordinates(hit.pickedPoint, inv);
        drag = { sens, inv, M, fr, group: g };
        cv.setPointerCapture(e.pointerId); e.stopImmediatePropagation();
        for (const s of sens) R.bridge.drag.start(s, { o: rl.o, d: rl.d, hit: [hp.x, hp.y, hp.z], pointer: pt, ray: fr.ray, scr: fr.scr, cam: fr.cam });
        return;
      }
    }, true);
    cv.addEventListener('pointermove', (e) => { if (!drag) return; e.stopImmediatePropagation(); const pt = px(e), rl = drag.fr.ray(pt[0], pt[1]); for (const s of drag.sens) R.bridge.drag.move(s, { o: rl.o, d: rl.d, pointer: pt, ray: drag.fr.ray, scr: drag.fr.scr, cam: drag.fr.cam }); }, true);
    const up = (e) => { if (!drag) return; e.stopImmediatePropagation(); const d = drag; drag = null; for (const s of d.sens) R.bridge.drag.end(s); };
    cv.addEventListener('pointerup', up, true); cv.addEventListener('pointercancel', up, true);
  };
}

/* geometry sets: a bridge geometry node (spec.geometry) is drawn through the same path as IndexedTriangleSet. makeMesh hands the stock code a stand-in whose type is IndexedTriangleSet and
   which remembers the real node (__src); geometryData reads the vertex data from the spec instead. The data is cached by node id, keyed on the versions of the node and its coord/normal/color/texCoord. */
{
  const specOf = (g) => { const s = R.bridge.specs.get(g.__src ? g.__src.type : g.type); return s && s.geometry ? s : null; };
  const _data = Body.prototype.geometryData;
  Body.prototype.geometryData = function (g) {
    const s = specOf(g); if (!s) return _data.call(this, g);
    const f = g.f, ver = [g, f.coord, f.normal, f.color, f.texCoord, ...(s.refs || []).map((k) => f[k])].map((x) => (x ? x.version || 0 : -1)).join('.');   // spec.refs: more node fields the data is made from (NURBS controlPoint)
    const hit = this.geoCache.get(g.id); if (hit && hit.ver === ver) return hit;
    const out = Object.assign({ ver }, s.geometry(g.__src || g, this)); this.geoCache.set(g.id, out); return out;
  };
  const _make = Body.prototype.makeMesh;
  Body.prototype.makeMesh = function (shape, g, spec, pass) {
    if (!g.__src && specOf(g)) { const gp = Object.create(g, { type: { value: 'IndexedTriangleSet' }, __src: { value: g } }); return _make.call(this, shape, gp, spec, pass); }
    return _make.call(this, shape, g, spec, pass);
  };
  Body.prototype.regeo = function (x) {            // drop the cached data and Babylon geometry of one geometry node and rebuild the shapes that use it
    this.geoCache.delete(x.id);
    for (const key of [x.id + 'c', x.id + 'n']) { const c = this.geoCache.get(key); if (c) { c.geo.dispose(); this.geoCache.delete(key); } }
    for (const r of this.rec.values()) if (r.node && r.node.type === 'Shape' && r.node.f.geometry === x && r.tn) this.rebuildShapeIn(r);
  };
  const _gc = Body.prototype.geometryChanged;
  Body.prototype.geometryChanged = function (n) {
    _gc.call(this, n);
    for (const x of this.world.nodes) { const sp = specOf(x); if (sp && (x.f.color === n || x.f.coord === n || x.f.normal === n || x.f.texCoord === n || (sp.refs || []).some((k) => x.f[k] === n))) this.regeo(x); }
  };
}

/* line geometry: a bridge node with spec.lines(g) -> { coord (flat xyz, or null for the node's own coord), coordIndex } is drawn by the body's screen-width line path, the one IndexedLineSet uses.
   The stock code gets a stand-in whose type is IndexedLineSet. */
{
  const linesSpec = (g) => { const s = R.bridge.specs.get(g.type); return s && s.lines ? s : null; };
  const standIn = (g, s) => {
    const L = s.lines(g), coord = L.coord ? { id: g.id + 'p', type: 'Coordinate', version: g.version || 0, f: { point: L.coord } } : g.f.coord;
    return Object.create(g, { type: { value: 'IndexedLineSet' }, __src: { value: g }, f: { value: Object.assign({}, g.f, { coord, coordIndex: L.coordIndex }) } });
  };
  const _mats = Body.prototype.materialsFor;
  Body.prototype.materialsFor = function (shape, g, app) { const s = linesSpec(g); return _mats.call(this, shape, s ? standIn(g, s) : g, app); };
  const _make = Body.prototype.makeMesh;
  Body.prototype.makeMesh = function (shape, g, spec, pass) { const s = linesSpec(g); return _make.call(this, shape, s ? standIn(g, s) : g, spec, pass); };
  const _gc = Body.prototype.geometryChanged;
  Body.prototype.geometryChanged = function (n) {
    _gc.call(this, n);
    for (const x of this.world.nodes) { const sp = linesSpec(x); if (sp && (x.f.color === n || x.f.coord === n || (sp.refs || []).some((k) => x.f[k] === n))) this.regeo(x); }
  };
}

/* points: a bridge node with spec.points(g) -> flat xyz is drawn as screen-sized round points (camera-facing quads, R.bridge.pointSize px across, default 2) in the Material's emissive colour (unlit). WebGPU has no point size. */
{
  const pointsSpec = (g) => { const s = R.bridge.specs.get(g.type); return s && s.points ? s : null; };
  const _mats = Body.prototype.materialsFor;
  Body.prototype.materialsFor = function (shape, g, app) {
    const pp = g.type === 'PointSet' && app && app.f.pointProperties;       // a PointSet is drawn here, sized by its PointProperties when it has them (a plain PointSet was left to the base body, which skips it: nothing was drawn)
    if (!pointsSpec(g) && g.type !== 'PointSet') return _mats.call(this, shape, g, app);
    const mat = app && app.f.material; return [{ kind: 'points', mat, pp: pp || null, deps: [g, mat, pp].filter(Boolean) }];
  };
  // a PointSet drawn here bakes its points, colours and sizes into the mesh, so a change of its Coordinate, Color, PointProperties or Material builds it again
  const _gcp = Body.prototype.geometryChanged;
  Body.prototype.geometryChanged = function (n) { _gcp.call(this, n); for (const x of this.world.nodes) if (x.type === 'PointSet' && (x.f.coord === n || x.f.color === n)) this.regeo(x); };
  Body.prototype.regeoPointSets = function (n) {
    for (const x of this.world.nodes) if (x.type === 'Shape' && x.f.geometry && x.f.geometry.type === 'PointSet' && x.f.appearance && (x.f.appearance.f.pointProperties === n || x.f.appearance.f.material === n)) this.regeo(x.f.geometry);
  };
  const _chp = Body.prototype.changed;
  Body.prototype.changed = function (node, field) { _chp.call(this, node, field); if (node.type === 'Material' || node.type === 'PointProperties') this.regeoPointSets(node); };
  const _make = Body.prototype.makeMesh;
  Body.prototype.makeMesh = function (shape, g, spec, pass) {
    const s = pointsSpec(g) || (g.type === 'PointSet' && spec.kind === 'points' ? { points: (x) => { const c = x.f.coord && BR.geo.coordOf(x.f.coord); return c ? c.f.point : []; } } : null); if (!s) return _make.call(this, shape, g, spec, pass);
    const P = s.points(g), n = P.length / 3, mesh = new BABYLON.Mesh((shape.def || 'points') + '-pts', this.scene), vd = new BABYLON.VertexData();
    if (!n) return mesh;                                             // a PointSet with no coordinates draws nothing
    // a Color (or ColorRGBA) of the PointSet replaces the emissive colour, one colour per point (19775-1 12.4.2); with none the Material's emissive colour tints every point
    const cn = g.f.color, cv = cn && cn.f.color ? Array.from(cn.f.color) : null, cF = cv && cv.length && typeof cv[0] === 'object' ? cv.flat() : cv, cw = cn && cn.type === 'ColorRGBA' ? 4 : 3, hasCol = !!cF && cF.length >= n * cw, col = new Float32Array(n * 16).fill(1);
    if (hasCol) for (let i = 0; i < n; i++) for (let k = 0; k < 4; k++) col.set([cF[i * cw], cF[i * cw + 1], cF[i * cw + 2], cw === 4 ? cF[i * cw + 3] : 1], (i * 4 + k) * 4);
    // one camera-facing quad per point (WebGPU has no point size): 4 corners that share the point's position and differ in uv (+-1), sized in pixels in the vertex shader like the line ribbons
    const pos = new Float32Array(n * 12), uv = new Float32Array(n * 8), idx = new Uint32Array(n * 6);
    for (let i = 0; i < n; i++) for (let k = 0; k < 4; k++) {
      const o = i * 4 + k; pos.set([P[i * 3], P[i * 3 + 1], P[i * 3 + 2]], o * 3); uv[o * 2] = k & 1 ? 1 : -1; uv[o * 2 + 1] = k & 2 ? 1 : -1;
    }
    for (let i = 0; i < n; i++) idx.set([i * 4, i * 4 + 1, i * 4 + 3, i * 4, i * 4 + 3, i * 4 + 2], i * 6);
    vd.positions = pos; vd.indices = idx; vd.uvs = uv; vd.colors = col; vd.applyToMesh(mesh, false);
    BABYLON.ShaderStore.ShadersStoreWGSL['ptquadVertexShader'] = PT_VS; BABYLON.ShaderStore.ShadersStoreWGSL['ptquadFragmentShader'] = PT_FS;
    const m = new BABYLON.ShaderMaterial('pts-' + shape.id, this.scene, { vertex: 'ptquad', fragment: 'ptquad' },
      { attributes: ['position', 'uv', 'color'], uniforms: ['worldViewProjection', 'worldView', 'viewport', 'widthPx', 'tint', 'alpha', 'pp', 'att', 'lw'], shaderLanguage: BABYLON.ShaderLanguage.WGSL, needAlphaBlending: true });
    const c = hasCol ? [1, 1, 1] : spec.mat ? (spec.mat.f.emissiveColor || [1, 1, 1]) : [1, 1, 1];
    m.setVector3('tint', new BABYLON.Vector3(c[0], c[1], c[2])); m.setFloat('alpha', spec.mat ? 1 - spec.mat.f.transparency : 1); m.setVector2('viewport', new BABYLON.Vector2(320, 240));
    m.alphaMode = BABYLON.Engine.ALPHA_COMBINE; m.backFaceCulling = false; m.disableDepthWrite = true; m._lw = R.bridge.pointSize || 2; m.setFloat('widthPx', m._lw); m.setFloat('lw', m._lw);
    const pp = spec.pp, pf = pp ? pp.f : null, at = pf ? pf.attenuation || [1, 0, 0] : [1, 0, 0];
    m.setVector4('pp', pf ? new BABYLON.Vector4(pf.pointSizeScaleFactor, pf.pointSizeMinValue, pf.pointSizeMaxValue, 1) : new BABYLON.Vector4(1, 1, 1, 0)); m.setVector3('att', new BABYLON.Vector3(at[0], at[1], at[2]));
    mesh.material = m; mesh.alphaIndex = 5; (this.ribbons ||= []).push(m);           // the frame loop sets viewport and widthPx of every ribbon material (widthPx = _lw times the pixel ratio)
    return mesh;
  };
}
const PT_VS = `
attribute position: vec3f;
attribute uv: vec2f;
attribute color: vec4f;
uniform worldViewProjection: mat4x4f;
uniform viewport: vec2f;
uniform widthPx: f32;
uniform worldView: mat4x4f;
uniform pp: vec4f;
uniform att: vec3f;
uniform lw: f32;
varying vUV: vec2f;
varying vD: f32;
varying vC: vec4f;
@vertex
fn main(input: VertexInputs) -> FragmentInputs {
  let c = uniforms.worldViewProjection * vec4f(vertexInputs.position, 1.0);
  // PointProperties (pp.w > 0.5): size = clamp(scale / (a + b d + c d^2), min, max) pixels, d the distance from the eye (19775-1 12.4.3); otherwise the plain point width
  let d = length((uniforms.worldView * vec4f(vertexInputs.position, 1.0)).xyz);
  let sz = clamp(uniforms.pp.x / max(1e-6, uniforms.att.x + uniforms.att.y * d + uniforms.att.z * d * d), uniforms.pp.y, uniforms.pp.z) * uniforms.widthPx / max(uniforms.lw, 1e-6);
  let w = select(uniforms.widthPx, sz, uniforms.pp.w > 0.5);
  let reach = w * 0.5 + 1.0;
  vertexOutputs.position = vec4f(c.xy + vertexInputs.uv * reach * 2.0 / uniforms.viewport * c.w, c.z, c.w);
  vertexOutputs.vUV = vertexInputs.uv * reach;
  vertexOutputs.vD = w * 0.5;
  vertexOutputs.vC = vertexInputs.color;
}`;
const PT_FS = `
uniform tint: vec3f;
uniform alpha: f32;
varying vUV: vec2f;
varying vD: f32;
varying vC: vec4f;
@fragment
fn main(input: FragmentInputs) -> FragmentOutputs {
  let cover = clamp(fragmentInputs.vD + 0.5 - length(fragmentInputs.vUV), 0.0, 1.0);
  fragmentOutputs.color = vec4f(uniforms.tint * fragmentInputs.vC.rgb, uniforms.alpha * fragmentInputs.vC.a * cover);
}`;

/* TextureCoordinateGenerator (19775-1 18.4.7): coordinates made from the geometry. The object-space modes (COORD, SPHERE-LOCAL, SPHERE-REFLECT-LOCAL) are computed once when the geometry is built. The
   camera-space modes (SPHERE, CAMERASPACENORMAL, CAMERASPACEPOSITION, CAMERASPACEREFLECTIONVECTOR, COORD-EYE, SPHERE-REFLECT) depend on the view: they are computed from the mesh's model-view matrix before each
   frame in which the camera or the mesh moved (BR.tcg.update), so a turning camera turns the mapping. s and t are used for a 2D texture. NOISE and NOISE-EYE are not made (uv stays 0).
   Formulas: SPHERE s,t = n.x * 0.5 + 0.5, n.y * 0.5 + 0.5 (n = unit normal in camera space); CAMERASPACENORMAL and CAMERASPACEPOSITION give n and the camera-space position as they are; the reflection
   vector r = reflect(unit position, n); SPHERE-REFLECT maps r by the sphere-map formula s,t = r.x / m + 0.5, r.y / m + 0.5 with m = 2 sqrt(r.x^2 + r.y^2 + (r.z + 1)^2). */
R.bridge.tcg = {
  CAM: /^(SPHERE|CAMERASPACENORMAL|CAMERASPACEPOSITION|CAMERASPACEREFLECTIONVECTOR|COORD-EYE|SPHERE-REFLECT|NOISE-EYE)$/,
  P: [],                                    // the parameter list of the generator being filled (NOISE: scale xyz, translation xyz)
  perlin(x, y) {                            // the 2D value noise of X_ITE 16.6.0's Perlin2.glsl (hash of fract(sin(dot) * 43758.5453), cosine-smoothed), -1..1; the GPU's float32 sin gives other hash values, so the pattern is of the same kind, not the same pixels
    const fr = (v) => v - Math.floor(v), rnd = (a, b) => fr(Math.sin(a * 12.9898 + b * 78.233) * 43758.5453), r3 = (a, b, l, t) => rnd(rnd(rnd(a, b), l), t);
    const fx = Math.floor(x), fy = Math.floor(y), c = r3(fx, fy, 1, 0), cx = r3(fx + 1, fy, 1, 0), cy = r3(fx, fy + 1, 1, 0), cxy = r3(fx + 1, fy + 1, 1, 0);
    const dx = -0.5 * Math.cos(fr(x) * Math.PI) + 0.5, dy = -0.5 * Math.cos(fr(y) * Math.PI) + 0.5;
    return ((c + (cx - c) * dx) * (1 - dy) + (cy + (cxy - cy) * dx) * dy) * 2 - 1;
  },
  LOCAL: /^(COORD|SPHERE-LOCAL|SPHERE-REFLECT-LOCAL|NOISE)$/,
  fill(mode, uv, i, p, n) {                 // p, n: position and unit normal in the space of the mode
    const reflect = () => { const l = Math.hypot(p[0], p[1], p[2]) || 1, e = [p[0] / l, p[1] / l, p[2] / l], d = e[0] * n[0] + e[1] * n[1] + e[2] * n[2]; return [e[0] - 2 * d * n[0], e[1] - 2 * d * n[1], e[2] - 2 * d * n[2]]; };
    const sphereMap = (r) => { const m = 2 * Math.sqrt(r[0] * r[0] + r[1] * r[1] + (r[2] + 1) * (r[2] + 1)) || 1; uv[i * 2] = r[0] / m + 0.5; uv[i * 2 + 1] = r[1] / m + 0.5; };
    switch (mode) {
      case 'SPHERE': case 'SPHERE-LOCAL': uv[i * 2] = n[0] * 0.5 + 0.5; uv[i * 2 + 1] = n[1] * 0.5 + 0.5; break;
      case 'NOISE': case 'NOISE-EYE': { const q = R.bridge.tcg.P, g = (k) => q[k] || 0, a = p[0] * g(0) + g(3), b = p[1] * g(1) + g(4), c = p[2] * g(2) + g(5); uv[i * 2] = R.bridge.tcg.perlin(a, b); uv[i * 2 + 1] = R.bridge.tcg.perlin(b, c); break; }   // texture s, t = the first two of vec3(perlin(p.xy), perlin(p.yz), perlin(p.zx))
      case 'CAMERASPACENORMAL': uv[i * 2] = n[0]; uv[i * 2 + 1] = n[1]; break;
      case 'CAMERASPACEPOSITION': case 'COORD-EYE': case 'COORD': uv[i * 2] = p[0]; uv[i * 2 + 1] = p[1]; break;
      case 'CAMERASPACEREFLECTIONVECTOR': { const r = reflect(); uv[i * 2] = r[0]; uv[i * 2 + 1] = r[1]; break; }
      case 'SPHERE-REFLECT': case 'SPHERE-REFLECT-LOCAL': sphereMap(reflect()); break;
      default: uv[i * 2] = 0; uv[i * 2 + 1] = 0;
    }
  },
  update(body, mesh, g) {                  // camera-space modes: one pass over the vertices with the current model-view matrix
    const T = (g.__src || g).f.texCoord, d = body.geometryData(g); if (!T || !d || !d.pos) return;
    const mode = String(T.f.mode || 'SPHERE').toUpperCase(); if (!R.bridge.tcg.CAM.test(mode)) return; R.bridge.tcg.P = T.f.parameter || [];
    const wv = mesh.getWorldMatrix().multiply(body.scene.activeCamera.getViewMatrix()), key = wv.m.join(',') + mode; if (mesh._tcgKey === key) return; mesh._tcgKey = key;
    const n = d.pos.length / 3, uv = new Float32Array(n * 2), m = wv.m, nrm = d.nrm || (() => { const a = new Float32Array(d.pos.length); BABYLON.VertexData.ComputeNormals(d.pos, d.idx, a); return a; })();
    for (let i = 0; i < n; i++) {
      const x = d.pos[i * 3], y = d.pos[i * 3 + 1], z = d.pos[i * 3 + 2], a = nrm[i * 3], b = nrm[i * 3 + 1], c = nrm[i * 3 + 2];
      const p = [x * m[0] + y * m[4] + z * m[8] + m[12], x * m[1] + y * m[5] + z * m[9] + m[13], x * m[2] + y * m[6] + z * m[10] + m[14]];
      let nv = [a * m[0] + b * m[4] + c * m[8], a * m[1] + b * m[5] + c * m[9], a * m[2] + b * m[6] + c * m[10]]; const l = Math.hypot(nv[0], nv[1], nv[2]) || 1; nv = [nv[0] / l, nv[1] / l, nv[2] / l];
      R.bridge.tcg.fill(mode, uv, i, p, nv);
    }
    d.uv = uv; mesh.updateVerticesData(BABYLON.VertexBuffer.UVKind, uv);
  },
};
{
  const _data = Body.prototype.geometryData;
  Body.prototype.geometryData = function (g) {
    const d = _data.call(this, g), T = (g.f || {}).texCoord;
    if (!T || T.type !== 'TextureCoordinateGenerator' || !d || !d.pos) return d;
    const mode = String(T.f.mode || 'SPHERE').toUpperCase(), key = (T.version || 0) + '/' + mode + '/' + (T.f.parameter || []).join(','); if (d._gen === key) return d; R.bridge.tcg.P = T.f.parameter || [];
    let nrm = d.nrm;
    if (!nrm) { nrm = new Float32Array(d.pos.length); BABYLON.VertexData.ComputeNormals(d.pos, d.idx, nrm); }
    if (!R.bridge.tcg.CAM.test(mode) && !R.bridge.tcg.LOCAL.test(mode)) this.note('TextureCoordinateGenerator mode ' + mode + ' is not made (uv left at 0)');
    const n = d.pos.length / 3, uv = new Float32Array(n * 2);
    for (let i = 0; i < n; i++) R.bridge.tcg.fill(mode, uv, i, [d.pos[i * 3], d.pos[i * 3 + 1], d.pos[i * 3 + 2]], [nrm[i * 3], nrm[i * 3 + 1], nrm[i * 3 + 2]]);   // the first frame before the camera is read: object space
    d.uv = uv; d._gen = key; return d;
  };
  const _bg = Body.prototype.babylonGeometry;
  Body.prototype.babylonGeometry = function (g, wantColor) {          // the uv buffer of a camera-space generator is rewritten every frame the view changes: it must be updatable
    const geo = _bg.call(this, g, wantColor), T = ((g.__src || g).f || {}).texCoord;
    if (T && T.type === 'TextureCoordinateGenerator' && R.bridge.tcg.CAM.test(String(T.f.mode || 'SPHERE').toUpperCase()) && !geo._tcgUpd) { const d = this.geometryData(g); if (d.uv) geo.setVerticesData(BABYLON.VertexBuffer.UVKind, d.uv, true, 2); geo._tcgUpd = true; }
    return geo;
  };
  const _mk = Body.prototype.makeMesh;
  Body.prototype.makeMesh = function (shape, g, spec, pass) {
    const mesh = _mk.call(this, shape, g, spec, pass), T = ((g.__src || g).f || {}).texCoord;
    if (mesh && T && T.type === 'TextureCoordinateGenerator' && R.bridge.tcg.CAM.test(String(T.f.mode || 'SPHERE').toUpperCase())) {
      const obs = this.scene.onBeforeRenderObservable.add(() => { if (!mesh.isDisposed()) R.bridge.tcg.update(this, mesh, g); });
      mesh.onDisposeObservable.add(() => this.scene.onBeforeRenderObservable.remove(obs));
    }
    return mesh;
  };
}

/* MultiTexture: the textures are drawn over each other on a canvas texture; texture i meets the result so far by mode[i], moved by the TextureTransform of stage i (the Appearance's
   MultiTextureTransform, or one TextureTransform for all stages). MovieTexture: a Babylon VideoTexture on the node's <video> element. */
{
  // 3x3 affine as [a b c d e f] (x' = a x + c y + e, y' = b x + d y + f); tc' = T + C + R S (tc - C)
  const mul = (m, n) => [m[0] * n[0] + m[2] * n[1], m[1] * n[0] + m[3] * n[1], m[0] * n[2] + m[2] * n[3], m[1] * n[2] + m[3] * n[3], m[0] * n[4] + m[2] * n[5] + m[4], m[1] * n[4] + m[3] * n[5] + m[5]];
  const inv = (m) => { const d = m[0] * m[3] - m[1] * m[2]; return [m[3] / d, -m[1] / d, -m[2] / d, m[0] / d, (m[2] * m[5] - m[3] * m[4]) / d, (m[1] * m[4] - m[0] * m[5]) / d]; };
  const ttMatrix = (t) => { const f = t.f, c = f.center || [0, 0], s = f.scale || [1, 1], r = f.rotation || 0, T = f.translation || [0, 0], co = Math.cos(r), si = Math.sin(r);
    return mul(mul(mul([1, 0, 0, 1, T[0] + c[0], T[1] + c[1]], [co, si, -si, co, 0, 0]), [s[0], 0, 0, s[1], 0, 0]), [1, 0, 0, 1, -c[0], -c[1]]); };
  R.bridge.ttMatrix = ttMatrix;
  const _tex = Body.prototype.tex;
  Body.prototype.tex = function (node) {
    if (node && node.type === 'MovieTexture') {
      const hit = this.texCache.get(node.id); if (hit) return hit;
      if (!node._video) return null;
      const t = new BABYLON.VideoTexture('mov-' + node.id, node._video, this.scene, false, true, BABYLON.Texture.TRILINEAR_SAMPLINGMODE, { autoPlay: false, loop: false, muted: true });
      this.texCache.set(node.id, t); return t;
    }
    if (!node || node.type !== 'MultiTexture') return _tex.call(this, node);
    const hit = this.texCache.get(node.id); if (hit) return hit;
    const body = this, SZ = 256, dt = new BABYLON.DynamicTexture('mt-' + node.id, { width: SZ, height: SZ }, this.scene, false);
    const imgs = [], ctx = dt.getContext();
    const app = this.world.nodes.find((x) => x.type === 'Appearance' && x.f.texture === node), tt = app && app.f.textureTransform;
    const stageTT = (i) => !tt ? null : tt.type === 'MultiTextureTransform' ? (tt.f.textureTransform || [])[i] || null : tt;
    // MultiTextureCoordinate: stage i reads texture channel i. The textures are combined once, in the first channel's coordinates, so channel i is carried as the affine map that takes channel 0 to
    // channel i (a least-squares fit over the vertices; exact for a quad or any planar mapping, the nearest affine map otherwise, with a note)
    const flat = (P) => { const a = Array.from(P || []); return a.length && typeof a[0] === 'object' ? a.flat() : a; };
    const solve3 = (N, r) => { const d = (a) => a[0] * (a[4] * a[8] - a[5] * a[7]) - a[1] * (a[3] * a[8] - a[5] * a[6]) + a[2] * (a[3] * a[7] - a[4] * a[6]), D = d(N); if (Math.abs(D) < 1e-9) return null;
      return [0, 1, 2].map((c) => { const M = N.slice(); for (let k = 0; k < 3; k++) M[k * 3 + c] = r[k]; return d(M) / D; }); };
    const channelMap = (i) => {
      const shp = body.world.nodes.find((x) => x.type === 'Shape' && x.f.appearance === app), tc = shp && shp.f.geometry && shp.f.geometry.f.texCoord;
      if (!tc || tc.type !== 'MultiTextureCoordinate') return null;
      const kids = tc.f.texCoord || [], k0 = kids[0], ki = kids[i]; if (!k0 || !ki || k0 === ki) return null;
      const P0 = flat(k0.f.point), PK = flat(ki.f.point), n = Math.min(P0.length, PK.length) >> 1; if (n < 3) return null;
      const N = [0, 0, 0, 0, 0, 0, 0, 0, 0], rx = [0, 0, 0], ry = [0, 0, 0];
      for (let j = 0; j < n; j++) { const x = P0[j * 2], y = P0[j * 2 + 1], w = [x, y, 1];
        for (let a = 0; a < 3; a++) { for (let b = 0; b < 3; b++) N[a * 3 + b] += w[a] * w[b]; rx[a] += w[a] * PK[j * 2]; ry[a] += w[a] * PK[j * 2 + 1]; } }
      const sx = solve3(N, rx), sy = solve3(N, ry); if (!sx || !sy) return null;
      const m = [sx[0], sy[0], sx[1], sy[1], sx[2], sy[2]]; let worst = 0;
      for (let j = 0; j < n; j++) { const x = P0[j * 2], y = P0[j * 2 + 1]; worst = Math.max(worst, Math.abs(m[0] * x + m[2] * y + m[4] - PK[j * 2]), Math.abs(m[1] * x + m[3] * y + m[5] - PK[j * 2 + 1])); }
      if (worst > 1e-3 && !body._mtcNote) { body._mtcNote = 1; body.note('MultiTextureCoordinate channel ' + i + ' is not an affine map of channel 0: drawn with the nearest affine map'); }
      return m;
    };
    // a PixelTexture stage becomes a small canvas (first row = bottom row), drawn with hard texels like any small picture
    const pixelImage = (t) => { const px = BR.tex3 && BR.tex3.decode(t); if (!px) return null; const cv = document.createElement('canvas'); cv.width = px.w; cv.height = px.h;
      const img = new ImageData(px.w, px.h); for (let y = 0; y < px.h; y++) img.data.set(px.data.subarray((px.h - 1 - y) * px.w * 4, (px.h - y) * px.w * 4), y * px.w * 4);
      cv.getContext('2d').putImageData(img, 0, 0); cv.complete = true; cv.naturalWidth = px.w; cv.naturalHeight = px.h; return cv; };
    const OPS = { REPLACE: 'source-over', MODULATE: 'multiply', MODULATE2X: 'multiply', MODULATE4X: 'multiply', ADD: 'lighter' };
    const P = [SZ, 0, 0, -SZ, 0, SZ];                                   // uv -> canvas pixels (v up)
    dt.redraw = () => {
      ctx.globalCompositeOperation = 'source-over'; ctx.fillStyle = '#fff'; ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.fillRect(0, 0, SZ, SZ);
      imgs.forEach((im, i) => {
        if (!im || !im.complete || !im.naturalWidth) return;
        const mode = String((node.f.mode || [])[i] || 'MODULATE').toUpperCase(), op = OPS[mode];
        if (!op && i) body.note('MultiTexture mode ' + mode + ' drawn as MODULATE');
        ctx.globalCompositeOperation = i === 0 ? 'source-over' : op || 'multiply';
        ctx.imageSmoothingEnabled = im.naturalWidth >= SZ && im.naturalHeight >= SZ;   // a small image is magnified with hard texels, as X_ITE 16.6.0 does (a 2 x 1 image is two flat halves)
        const t = stageTT(i), ch = i ? channelMap(i) : null;
        if (t || ch) {                                                  // canvas(px) = image(Q px) with Q = P M P^-1; the image is placed by Q^-1 and tiled
          const M = mul(t ? ttMatrix(t) : [1, 0, 0, 1, 0, 0], ch || [1, 0, 0, 1, 0, 0]), Q = mul(mul(P, M), inv(P)), D = inv(Q);
          if (!D.every(Number.isFinite)) {                              // every vertex reads one texel (a collapsed channel): the whole stage is that texel, as X_ITE samples it
            const tx = M[4] - Math.floor(M[4]), ty = M[5] - Math.floor(M[5]), c1 = document.createElement('canvas'); c1.width = im.naturalWidth; c1.height = im.naturalHeight; const x1 = c1.getContext('2d'); x1.drawImage(im, 0, 0);
            const px = x1.getImageData(Math.min(c1.width - 1, Math.floor(tx * c1.width)), Math.min(c1.height - 1, Math.floor((1 - ty) * c1.height)), 1, 1).data; ctx.fillStyle = `rgba(${px[0]},${px[1]},${px[2]},${px[3] / 255})`; ctx.fillRect(0, 0, SZ, SZ); return;
          }
          const pat = ctx.createPattern(im, 'repeat');
          pat.setTransform(new DOMMatrix([D[0] * SZ / im.naturalWidth, D[1] * SZ / im.naturalWidth, D[2] * SZ / im.naturalHeight, D[3] * SZ / im.naturalHeight, D[4], D[5]]));
          ctx.fillStyle = pat; ctx.fillRect(0, 0, SZ, SZ);
        } else ctx.drawImage(im, 0, 0, SZ, SZ);
        const extra = mode === 'MODULATE2X' ? 1 : mode === 'MODULATE4X' ? 3 : 0;
        for (let k = 0; k < extra && i; k++) { ctx.globalCompositeOperation = 'lighter'; ctx.drawImage(ctx.canvas, 0, 0); }
      });
      ctx.globalCompositeOperation = 'source-over'; dt.update();
    };
    for (const t of node.f.texture || []) {
      if (t.type === 'PixelTexture') { imgs.push(pixelImage(t)); continue; }                 // a stage that cannot be drawn keeps its place (null), so the modes, transforms and channels of the later stages still line up
      const u = t.f.url && t.f.url[0]; if (!u) { imgs.push(null); continue; }
      const im = new Image(); im.crossOrigin = 'anonymous'; im.onload = dt.redraw; im.src = this.resolve(u, this.baseUrl); imgs.push(im);
    }
    dt.redraw(); this.texCache.set(node.id, dt); return dt;
  };
}

/* TwoSidedMaterial: two passes of the same geometry, front faces then back faces, each with its own colours */
{
  const _mats = Body.prototype.materialsFor;
  Body.prototype.materialsFor = function (shape, g, app) {
    const mat = app && app.f.material;
    if (!mat || mat.type !== 'TwoSidedMaterial') return _mats.call(this, shape, g, app);
    return (g.f.solid === true ? [false] : [false, true]).map((back) => ({ kind: 'twosided', mat, back, deps: [mat] }));   // solid = TRUE: the back faces are culled (X_ITE 16.6.0 does the same with a TwoSidedMaterial)
  };
  const _mm = Body.prototype.makeMaterial;
  Body.prototype.makeMaterial = function (shape, g, spec, mesh) {
    if (spec.kind !== 'twosided') return _mm.call(this, shape, g, spec, mesh);
    const f = spec.mat.f, sep = f.separateBackColor, B = spec.back && sep;
    const src = { f: { diffuseColor: B ? f.backDiffuseColor : f.diffuseColor, emissiveColor: B ? f.backEmissiveColor : f.emissiveColor, transparency: B ? f.backTransparency : f.transparency, specularColor: B ? f.backSpecularColor : f.specularColor, shininess: B ? f.backShininess : f.shininess, ambientIntensity: B ? f.backAmbientIntensity : f.ambientIntensity } };
    const m = new BABYLON.StandardMaterial('two-' + (spec.back ? 'back-' : 'front-') + shape.id, this.scene);
    m.specularColor.set(0, 0, 0); m.backFaceCulling = true;
    let gd = null; try { gd = this.geometryData(g); } catch (e) { /* a primitive has no vertex data */ }
    // data geometry is wound counter-clockwise (X3D); Babylon's own Box, Sphere and Cylinder are wound the other way in this right-handed scene. Both passes cull the back faces of their own mesh: the back
    // pass draws a copy whose winding and normals are reversed (Babylon applies two sided lighting only to a material that does not cull, which would draw both sides).
    m.sideOrientation = gd && gd.pos ? BABYLON.Material.CounterClockWiseSideOrientation : BABYLON.Material.ClockWiseSideOrientation;
    this.refreshPhong(m, src); m._two = spec.back ? 'back' : 'front';
    return m;
  };
  const _mk2 = Body.prototype.makeMesh;
  Body.prototype.makeMesh = function (shape, g, spec, pass) {
    const mesh = _mk2.call(this, shape, g, spec, pass);
    if (mesh && spec.kind === 'twosided' && spec.back && mesh.getTotalVertices() && mesh.getIndices()) {
      mesh.makeGeometryUnique();
      const ix = Array.from(mesh.getIndices()), nr = mesh.getVerticesData(BABYLON.VertexBuffer.NormalKind);
      for (let k = 0; k + 2 < ix.length; k += 3) { const t = ix[k + 1]; ix[k + 1] = ix[k + 2]; ix[k + 2] = t; }
      mesh.setIndices(ix, mesh.getTotalVertices(), true);
      if (nr) mesh.setVerticesData(BABYLON.VertexBuffer.NormalKind, Float32Array.from(nr, (v) => -v), false, 3);
    }
    return mesh;
  };
}

/* FillProperties: filled=false hides the fill; hatched=true lays a line pattern over the surface (the geometry's own texture coordinates) */
{
  const _bs = Body.prototype.buildShape;
  Body.prototype.buildShape = function (n, parent, chain) {
    const r = _bs.call(this, n, parent, chain), fp = n.f.appearance && n.f.appearance.f.fillProperties;
    if (fp && r.meshes && r.meshes.length) this.applyFill(r, fp);
    return r;
  };
  R.bridge.HATCH = (function () {
  /* The 19 hatch patterns of FillProperties, 32 x 32 one-bit masks. Derived from the hatching images shipped with X_ITE 16.6.0 (assets/hatching/1.png to 19.png, MIT licence, Holger Seelig), the reference this bridge is compared with. */
  return [
  '/////wAAAAAAAAAAAAAAAP////8AAAAAAAAAAAAAAAD/////AAAAAAAAAAAAAAAA/////wAAAAAAAAAAAAAAAP////8AAAAAAAAAAAAAAAD/////AAAAAAAAAAAAAAAA/////wAAAAAAAAAAAAAAAP////8AAAAAAAAAAAAAAAA=',
  'ERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERERE=',
  'AwMDAwYGBgYMDAwMGBgYGDAwMDBgYGBgwMDAwIGBgYEDAwMDBgYGBgwMDAwYGBgYMDAwMGBgYGDAwMDAgYGBgQMDAwMGBgYGDAwMDBgYGBgwMDAwYGBgYMDAwMCBgYGBAwMDAwYGBgYMDAwMGBgYGDAwMDBgYGBgwMDAwIGBgYE=',
  'AwMDA4GBgYHAwMDAYGBgYDAwMDAYGBgYDAwMDAYGBgYDAwMDgYGBgcDAwMBgYGBgMDAwMBgYGBgMDAwMBgYGBgMDAwOBgYGBwMDAwGBgYGAwMDAwGBgYGAwMDAwGBgYGAwMDA4GBgYHAwMDAYGBgYDAwMDAYGBgYDAwMDAYGBgY=',
  '/////xEREREREREREREREf////8RERERERERERERERH/////ERERERERERERERER/////xEREREREREREREREf////8RERERERERERERERH/////ERERERERERERERER/////xEREREREREREREREf////8RERERERERERERERE=',
  'AwMDA4eHh4fMzMzMeHh4eDAwMDB4eHh4zMzMzIeHh4cDAwMDh4eHh8zMzMx4eHh4MDAwMHh4eHjMzMzMh4eHhwMDAwOHh4eHzMzMzHh4eHgwMDAweHh4eMzMzMyHh4eHAwMDA4eHh4fMzMzMeHh4eDAwMDB4eHh4zMzMzIeHh4c=',
  'AwADAAGAAYAAwADAAGAAYAAwADAAGAAYAAwADAAGAAYAAwADgAGAAcAAwABgAGAAMAAwABgAGAAMAAwABgAGAAMAAwABgAGAAMAAwABgAGAAMAAwABgAGAAMAAwABgAGAAMAA4ABgAHAAMAAYABgADAAMAAYABgADAAMAAYABgA=',
  'AwAAAwEAgIEAAMDAAABgYAAAMDAAABgYAAAMDAAABgYAAAMDAICBAQDAwAAAYGAAADAwAAAYGAAADAwAAAYGAAADAwCAgQEAwMAAAGBgAAAwMAAAGBgAAAwMAAAGBgAAAwMAAIEBAIDAAADAYAAAYDAAADAYAAAYDAAADAYAAAY=',
  'AwMDA4GBgYHAwMDAYGBgYDAwMDAYABgADAAMAAYABgADAAMAAYABgADAAMAAYABgADAAMBgYGBgMDAwMBgYGBgMDAwOBgYGBwMDAwGBgYGAwMDAwGAAYAAwADAAGAAYAAwADAAGAAYAAwADAAGAAYAAwADAYGBgYDAwMDAYGBgY=',
  'AwADAAeAB4AMwAzAGGAYYDAwMDBgGGAYwAzADIAHgAcAAwADgAeAB8AMwAxgGGAYMDAwMBhgGGAMwAzAB4AHgAMAAwAHgAeADMAMwBhgGGAwMDAwYBhgGMAMwAyAB4AHAAMAA4AHgAfADMAMYBhgGDAwMDAYYBhgDMAMwAeAB4A=',
  'AAADAACAAYAAwADAAGAAYCAwIDBgGGAYwAzADIAHgAcAAwADgAeAB8AMwAxgGGAYMBAwEBgAGAAMAAwABgAGAAMAAwABgAGAAMAAwABgAGAgMCAwYBhgGMAMwAyAB4AHAAMAA4AHgAfADMAMYBhgGDAQMBAYABgADAAMAAcABgA=',
  'AAMDA4CBgQHAwMAAYGBgADAwMAAYGBgADAwMAAYGBgADAwMAgYEBgMDAAMBgYABgMDAAMBgYABgMDAAMBgYABgMDAAOBAYCBwADAwGAAYGAwADAwGAAYGAwADAwGAAYGAwADAwGAgYEAwMDAAGBgYAAwMDAAGBgYAAwMDAAGBgY=',
  '/P8DAAAAAAAAAAAAAAAAAP//AAAAAAAAAAAAAAAAAAAA//8AAAAAAAAAAAAAAAAA//8AAAAAAAAAAAAAAAAAAAD8/wMAAAAAAAAAAAAAAAD/AAD/AAAAAAAAAAAAAAAA//8AAAAAAAAAAAAAAAAAAADA/z8AAAAAAAAAAAAAAAA=',
  'A4ADAAGAAYABwADAAeAAYAGwgP8AmIAYAIyADID/gAaAA4ADgAGAAcAAwADgAOAAsPD/AJgQGACMEAwA/xAG+AMQAwgBkAGIANAAyABwAGgAMAA4ABgAGAAcAAwAFgAOABMAC4ARgAnAEMAIYJD/D/+fMAAZgBgADYAMAAeABgA=',
  'AAMDA4CBgQHAwMAAYGBgADAwMAAYABgADAAMAAYABgADAAMAAYABgADAAMAAYABgADAAMBgYABgMDAAMBgYABgMDAAOBAYCBwADAwGAAYGAwADAwGAAYAAwADAAGAAYAAwADAAGAAYAAwADAAGAAYAAwMDAAGBgYAAwMDAAGBgY=',
  'gIEBAMDAAABgYAAAMDAAABgAABgMAAAMBgAABgMAAAMAgIEBAMDAAABgYAAAMDAAGBgAAAwMAAAGBgAAAwMAAAEAgIEAAMDAAABgYAAAMDAAGBgAAAwMAAAGBgAAAwMAgQEAgMAAAMBgAABgMAAAMAAAGBgAAAwMAAAGBgAAAwM=',
  'AAAAAAAAAAAAwA8AAHj4A4A/MAbgGBh8/wwMzIEHBoYDAwMDhoGBB8zAwAx4YGAYMDAwMBgYeGAMDMzABwaGgQMDAwOBgQeGwMAMzGBgGHgwMDAwGHhgGAzMwAyGh4EH8z8DAx3gh4EHAPzAAAB4eAAAwA8AAAAAAAAAAAAAAAA=',
  'EKQgBAAAAECAIAgICECAAAAQAAABgAQAQAAgAgAAAEBAAQAABEAKAAAFABAIACQBgAAAAAACAAiAICFACAIAAAAAAAQAEISAQAAIAAAIAAACICgIQAAAAAAkAAAAgIAAESBACAAAAQCEgABBCAgQAAAAAAAAIARKRASAAAAAAAA=',
  'VVVVVQAAAACqqqqqAAAAAFVVVVUAAAAAqqqqqgAAAABVVVVVAAAAAKqqqqoAAAAAVVVVVQAAAACqqqqqAAAAAFVVVVUAAAAAqqqqqgAAAABVVVVVAAAAAKqqqqoAAAAAVVVVVQAAAACqqqqqAAAAAFVVVVUAAAAAqqqqqgAAAAA='
]; })();
  Body.prototype.applyFill = function (r, fp) {
    const f = fp.f, extra = [];
    for (const m of r.meshes) {
      if (f.filled === false) m.visibility = 0;          // not drawn but still picked, as X_ITE 16.6.0 does
      if (f.hatched !== false) {
        const SZ = 32, dt = new BABYLON.DynamicTexture('hatch-' + fp.id, { width: SZ, height: SZ }, this.scene, true), c = dt.getContext(), col = f.hatchColor || [1, 1, 1];
        const style = Math.max(1, Math.min(19, f.hatchStyle | 0)), bits = Uint8Array.from(atob(R.bridge.HATCH[style - 1]), (ch) => ch.charCodeAt(0));   // the 19 patterns of 19775-1 FillProperties, 32 x 32, one bit per pixel
        const id = c.createImageData(SZ, SZ); for (let k = 0; k < SZ * SZ; k++) if (bits[k >> 3] >> (k & 7) & 1) { id.data[k * 4] = Math.round(col[0] * 255); id.data[k * 4 + 1] = Math.round(col[1] * 255); id.data[k * 4 + 2] = Math.round(col[2] * 255); id.data[k * 4 + 3] = 255; }
        c.putImageData(id, 0, 0); dt.hasAlpha = true; dt.update(); dt.updateSamplingMode(BABYLON.Texture.NEAREST_NEAREST); dt.wrapU = dt.wrapV = BABYLON.Texture.WRAP_ADDRESSMODE;
        // screen space, one texel per pixel like X_ITE 16.6.0 (Hatch.glsl: texture(hatch, fragCoord / 32 with the row flipped)): a ShaderMaterial that reads the fragment position
        const ss = BABYLON.ShaderStore.ShadersStoreWGSL;
        ss['hatchVertexShader'] = 'attribute position: vec3f;\nuniform worldViewProjection: mat4x4f;\n@vertex\nfn main(input: VertexInputs) -> FragmentInputs { vertexOutputs.position = uniforms.worldViewProjection * vec4f(vertexInputs.position, 1.0); }';
        ss['hatchFragmentShader'] = 'var tex0Sampler: sampler;\nvar tex0: texture_2d<f32>;\n@fragment\nfn main(input: FragmentInputs) -> FragmentOutputs { let t = fragmentInputs.position.xy / 32.0; let c = textureSample(tex0, tex0Sampler, vec2f(t.x, t.y)); fragmentOutputs.color = vec4f(c.rgb, c.a); }';
        const o = m.clone(m.name + '-hatch'); o.parent = m.parent; o.isPickable = false;
        const hm = new BABYLON.ShaderMaterial('hatchmat-' + fp.id, this.scene, { vertex: 'hatch', fragment: 'hatch' }, { attributes: ['position'], uniforms: ['worldViewProjection'], samplers: ['tex0'], shaderLanguage: BABYLON.ShaderLanguage.WGSL, needAlphaBlending: true });
        hm.setTexture('tex0', dt); hm.alphaMode = BABYLON.Engine.ALPHA_COMBINE; hm.backFaceCulling = false; hm.zOffset = -2; hm.disableDepthWrite = true;
        o.material = hm; o.metadata = { hatch: true }; o.isVisible = true; o.visibility = 1; extra.push(o);
      }
    }
    r.hatch = extra;
  };
}

/* FogCoordinate: a shape whose geometry has a fogCoord gets its fog overlay (BR.fog.coord) */
{
  const _bs = Body.prototype.buildShape;
  Body.prototype.buildShape = function (n, parent, chain) { const r = _bs.call(this, n, parent, chain); BR.fog.coord(this, n, r); return r; };
}

{ // a rebuilt Shape also drops its hatch overlay meshes
  const _rb = Body.prototype.rebuildShapeIn;
  Body.prototype.rebuildShapeIn = function (r) { (r.hatch || []).forEach((m) => m.dispose(false, true)); r.hatch = []; return _rb.call(this, r); };
}

/* OrthoViewpoint: the camera goes orthographic while one is bound. The pose gets an `ortho` record ({ f: fieldOfView, near, far, scale }), applyCamera sets the Babylon camera's mode and its
   left/right/top/bottom from it, and the user's zoom changes the record's scale (moving along the view axis changes nothing in an orthographic view). */
{
  const B = Body.prototype, ORTHO = (v) => v && v.type === 'OrthoViewpoint';
  const _pose = B.vpPose;
  B.vpPose = function (vp) { const p = _pose.call(this, vp); if (ORTHO(vp)) { p.fov = 0.7854; p.ortho = { f: Array.from(vp.f.fieldOfView), near: vp.f.nearDistance, far: vp.f.farDistance, scale: 1 }; } return p; };
  const _bind = B.bindViewpoint;
  B.bindViewpoint = function (vp, on) {
    const prev = this.bound; _bind.call(this, vp, on);
    if (on && (ORTHO(vp) || ORTHO(prev))) { this.tr = null; this.pose = this.vpPose(vp); this.started = true; this.applyCamera(); }
  };
  const _apply = B.applyCamera;
  B.applyCamera = function () {
    _apply.call(this);
    const c = this.cam, o = this.pose && this.pose.ortho, C = BABYLON.Camera;
    if (!o) { if (c.mode !== C.PERSPECTIVE_CAMERA) c.mode = C.PERSPECTIVE_CAMERA; return; }
    const w = this.canvas.clientWidth || 1, h = this.canvas.clientHeight || 1, ratio = (w * c.viewport.width) / (h * c.viewport.height), f = o.f, s = o.scale || 1;
    const x0 = (f[0] ?? -1) * s, y0 = (f[1] ?? -1) * s, x1 = (f[2] ?? 1) * s, y1 = (f[3] ?? 1) * s, sx = x1 - x0, sy = y1 - y0;
    c.mode = C.ORTHOGRAPHIC_CAMERA;
    if (ratio > sx / sy) { const cx = (x0 + x1) / 2, hw = sy * ratio / 2; c.orthoLeft = cx - hw; c.orthoRight = cx + hw; c.orthoBottom = y0; c.orthoTop = y1; }
    else { const cy = (y0 + y1) / 2, hh = sx / ratio / 2; c.orthoLeft = x0; c.orthoRight = x1; c.orthoBottom = cy - hh; c.orthoTop = cy + hh; }
    c.minZ = o.near > 0 ? o.near : 0.1; c.maxZ = o.far > 0 ? o.far : 1e4;
  };
  const _zoom = B.zoom;
  B.zoom = function (k) { const o = this.pose && this.pose.ortho; if (!o) return _zoom.call(this, k); o.scale = Math.min(50, Math.max(0.02, (o.scale || 1) * k)); this.applyCamera(); };
  const _pan = B.pan;
  B.pan = function (dx, dy) {
    const p = this.pose, c = this.cam, o = p && p.ortho; if (!o) return _pan.call(this, dx, dy);
    const u = (c.orthoTop - c.orthoBottom) / (this.canvas.clientHeight || 1), up = R.quat.rotate(p.q, [0, 1, 0]), right = R.quat.rotate(p.q, [1, 0, 0]);
    const t = R.v3.add(R.v3.scale(right, -dx * u), R.v3.scale(up, dy * u)); p.pos = R.v3.add(p.pos, t); p.center = R.v3.add(p.center, t); this.applyCamera();
  };
  const _sw = B.setWorld;
  B.setWorld = function (...a) {          // an OrthoViewpoint that comes first in the file is bound at load (the stock body binds nothing at load; a first Viewpoint stays as it was)
    const r = _sw.apply(this, a), w = this.world, first = w && w.nodes.find((n) => n.type === 'Viewpoint' || n.type === 'OrthoViewpoint');
    if (ORTHO(first)) this.bindViewpoint(first, true);
    return r;
  };
}

/* the page's viewpoint list: body.viewpointList() -> [{ node, path, text }] for the loaded world, with the viewer where the camera is (ViewpointGroup proximity) */
Body.prototype.viewpointList = function () { return this.world ? R.bridge.viewpoints(this.world, this.pose ? this.pose.pos : null) : []; };

/* Layers: a world that goes away takes its layer cameras with it */
{
  const _cw = Body.prototype.clearWorld;
  Body.prototype.clearWorld = function () { BR.wvp.drop(this); if (this._layers) { for (const it of this._layers.items) if (it) it.cam.dispose(); this._layers = null; this.scene.activeCameras = []; } return _cw.call(this); };
}

/* Textures that are not a plain picture. PixelTexture (2D) and PixelTexture3D / ComposedTexture3D (their first slice, since the geometry has 2D texture coordinates only) are drawn as pictures; an
   ImageCubeMapTexture or GeneratedCubeMapTexture on an Appearance makes the Shape an environment mirror: the cube sampled with the reflection of the view (Babylon reflectionTexture in cube mode). */
{
  const CUBE = { ImageCubeMapTexture: 1, GeneratedCubeMapTexture: 1 };
  const _t = Body.prototype.tex;
  Body.prototype.tex = function (node) {
    if (node) {
      if (CUBE[node.type]) return null;                 // never a flat picture
      if (node.type === 'PixelTexture' || node.type === 'PixelTexture3D') { let t = this.texCache.get(node.id); if (!t) { t = BR.tex3.make(this, node); this.texCache.set(node.id, t); } return t; }
      if (node.type === 'ComposedTexture3D') { const first = (node.f.texture || [])[0]; if (!first) return null; const t = this.tex(first); if (t && t.updateSamplingMode) t.updateSamplingMode(BABYLON.Texture.NEAREST_SAMPLINGMODE); return t; }   // a volume is read without smoothing, as X_ITE does

    }
    return _t.call(this, node);
  };
  const _mf = Body.prototype.materialsFor;
  Body.prototype.materialsFor = function (shape, g, app) {
    const t = app && app.f.texture;
    if (t && CUBE[t.type] && !(app.f.material && app.f.material.type === 'TwoSidedMaterial') && g.type !== 'Text') {
      const mat = app.f.material && app.f.material.type === 'Material' ? app.f.material : null;
      return [{ kind: 'cube', mat, tex: t, deps: [t, mat].filter(Boolean) }];
    }
    return _mf.call(this, shape, g, app);
  };
  const _mm = Body.prototype.makeMaterial;
  Body.prototype.makeMaterial = function (shape, g, spec, mesh) {
    if (spec.kind !== 'cube') return _mm.call(this, shape, g, spec, mesh);
    const m = new BABYLON.StandardMaterial('cube-' + shape.id, this.scene);
    m.specularColor.set(0, 0, 0); m.backFaceCulling = false;
    if (spec.mat) this.refreshPhong(m, spec.mat); else { m.disableLighting = true; m.diffuseColor.set(0, 0, 0); m.emissiveColor.set(0, 0, 0); }
    BR.cube.apply(this, m, spec.tex, mesh);
    if (!this._gcmHook) { this._gcmHook = true; this.scene.onBeforeRenderObservable.add(() => BR.cube.generatedFrame(this)); }
    return m;
  };
  const _cw2 = Body.prototype.clearWorld;
  Body.prototype.clearWorld = function () {
    if (this._gcm) { for (const e of this._gcm) { try { e.probe.dispose(); } catch (x) { /* already gone */ } } this._gcm.clear(); }
    for (const [k, e] of this.texCache) if (typeof k === 'string' && k.startsWith('cube:') && e.tex && !e.probe) { try { e.tex.dispose(); } catch (x) { /* already gone */ } }
    return _cw2.call(this);
  };
}

/* Headlight (Navigation, 19775-1 section 21.4.1): NavigationInfo.headlight (default TRUE, also when the world has no NavigationInfo) is a directional light that points where the camera
   looks, white, intensity 1, no ambient term. The stock body had none, so a Material shape in a world without a light was drawn black. The first NavigationInfo of the world decides
   (the bind stack of NavigationInfo is not kept by the body); a page that sets R.bridge.headlight = false keeps the older unlit look. */
R.bridge.headlight = (body) => {
  if (body._head) { body.scene.onBeforeRenderObservable.remove(body._headObs); try { body._head.dispose(); } catch (e) { /* already gone with the scene */ } body._head = null; }
  if (R.bridge.headlight.off || !body.world) return;
  const ni = body.world.nodes.find((x) => x.type === 'NavigationInfo'), l = new BABYLON.DirectionalLight('x3d-headlight', new BABYLON.Vector3(0, 0, -1), body.scene);
  l.diffuse = new BABYLON.Color3(1, 1, 1); l.specular = new BABYLON.Color3(1, 1, 1); l.intensity = 1; l.setEnabled(!ni || ni.f.headlight !== false);
  body._headObs = body.scene.onBeforeRenderObservable.add(() => { l.direction.copyFrom(body.cam.getForwardRay(1).direction); });
  body._head = l; body._headNode = ni;
};
{
  const _sw = Body.prototype.setWorld;
  Body.prototype.setWorld = function (...a) {
    for (const l of this._x3dLights || []) { try { l.dispose(); } catch (e) { /* gone with the scene */ } }
    this._x3dLights = [];
    const r = _sw.apply(this, a); R.bridge.headlight(this);
    this.scene.materials.forEach((m) => { if (m.maxSimultaneousLights !== undefined) m.maxSimultaneousLights = 8; });
    if (R.bridge.light) R.bridge.light.scope(this);
    return r;
  };
  const _ch = Body.prototype.changed;
  Body.prototype.changed = function (node, field) {
    if (node.type === 'NavigationInfo' && field === 'headlight' && this._head && node === this._headNode) this._head.setEnabled(node.f.headlight !== false);
    return _ch.call(this, node, field);
  };
  const _cw = Body.prototype.clearWorld;
  Body.prototype.clearWorld = function () { if (this._head) { this.scene.onBeforeRenderObservable.remove(this._headObs); try { this._head.dispose(); } catch (e) { /* gone with the scene */ } this._head = null; } return _cw.call(this); };
}

/* Material + texture (19775-1 17.2.2, 17.2.3). The stock body drew a picture only on shapes without a Material (unlit) or through a PhysicalMaterial; a plain Material shape ignored its texture.
   Now the Material's StandardMaterial takes the Appearance texture as its diffuse picture, multiplied with diffuseColor (X3D 4.0 and X_ITE 16.6.0: a white image leaves the colour, measured), the headlight and any other
   light shade it, emissiveColor is added. A TextureTransform (also each stage of a MultiTextureTransform on its own MultiTexture, done in the canvas) becomes the texture's matrix. The image's own alpha makes the shape see-through
   (PNG, WebP, GIF decoded once; a PixelTexture by its component count), as X_ITE does. */
{
  const _mm = Body.prototype.makeMaterial;
  const alphaOn = (m, t) => { t.hasAlpha = true; m.useAlphaFromDiffuseTexture = true; m.transparencyMode = BABYLON.Material.MATERIAL_ALPHABLEND; m.disableDepthWrite = false; };
  const alphaOf = (body, node, m, t) => {     // an image file is probed once for a channel that is not all 255; a pixel texture is known by its component count
    if (node._alphaProbe === undefined) {
      if (node.type === 'PixelTexture') { const c = (node.f.image || [0, 0, 0])[2]; node._alphaProbe = c === 2 || c === 4; }
      else {
        const u = node.f.url && node.f.url[0]; node._alphaProbe = false;
        if (u && /\.(png|webp|gif|avif)(\?|$)/i.test(u)) {
          const im = new Image(); im.crossOrigin = 'anonymous';
          im.onload = () => { try { const c = document.createElement('canvas'); c.width = im.naturalWidth; c.height = im.naturalHeight; const g = c.getContext('2d'); g.drawImage(im, 0, 0); const d = g.getImageData(0, 0, c.width, c.height).data; for (let i = 3; i < d.length; i += 4) if (d[i] < 255) { node._alphaProbe = true; break; } if (node._alphaProbe) for (const mm of body.meshesOf.get(node.id) || []) if (mm.material && mm.material._x3dTex) alphaOn(mm.material, t); } catch (e) { /* tainted or unreadable: stays opaque */ } };
          im.src = body.resolve(u, body.baseUrl);
        }
      }
    }
    return node._alphaProbe;
  };
  const apply = (body, m, tn, shape) => {
    const t = body.tex(tn); if (!t) return;
    m.diffuseTexture = t; m._x3dTex = true;
    if (alphaOf(body, tn, m, t)) alphaOn(m, t); else { t.hasAlpha = false; m.useAlphaFromDiffuseTexture = false; }
    const app = shape.f.appearance, tt = app && app.f.textureTransform;
    if (tt && tt.type === 'TextureTransform' && tn.type !== 'MultiTexture') {
      const a = R.bridge.ttMatrix(tt); const M = BABYLON.Matrix.FromArray([a[0], a[1], 0, 0, a[2], a[3], 0, 0, 0, 0, 1, 0, a[4], a[5], 0, 1]);
      t.getTextureMatrix = () => M;
      (body._ttUsers ||= new Map()).set(tt.id, tt);
    }
  };
  Body.prototype.makeMaterial = function (shape, g, spec, mesh) {
    const m = _mm.call(this, shape, g, spec, mesh);
    if ((spec.kind === 'phong') && m instanceof BABYLON.StandardMaterial && g.type !== 'Text' && g.type !== 'IndexedLineSet') {   // a Color node replaces diffuseColor (19775-1 17.2.2.1), Babylon multiplies the two: the colours are the whole diffuse
      let d = null; try { d = this.geometryData(g); } catch (e) { /* geometry without vertex data */ }
      if (d && d.col) { m._vcol = true; m.diffuseColor.set(1, 1, 1); }
    }
    if ((spec.kind === 'phong') && m instanceof BABYLON.StandardMaterial) { const a = shape.f.appearance, tn = a && a.f.texture; if (tn && g.type !== 'Text') { apply(this, m, tn, shape); const l = this.meshesOf.get(tn.id) || []; if (mesh) { l.push(mesh); this.meshesOf.set(tn.id, l); } } }
    return m;
  };
  const _rp = Body.prototype.refreshPhong;
  Body.prototype.refreshPhong = function (m, mat) {
    const r = _rp.call(this, m, mat); if (m._vcol) m.diffuseColor.set(1, 1, 1);
    const f = mat.f;   // Phong specular (19775-1 17.2.2.4): specularColor * (N . H) ^ (shininess * 128); the stock body drew none
    const sc = f.specularColor, sh = f.shininess;
    if (sc) { m.specularColor.set(sc[0], sc[1], sc[2]); m.specularPower = Math.max(1, (sh === undefined ? 0.2 : sh) * 128); }
    const ai = f.ambientIntensity === undefined ? 0.2 : f.ambientIntensity, dc = m._vcol ? [1, 1, 1] : f.diffuseColor; m.ambientColor.set(ai * dc[0], ai * dc[1], ai * dc[2]);   // times the scene ambient colour (the lights' ambientIntensity)
    return r;
  };
  const _ch = Body.prototype.changed;
  Body.prototype.changed = function (node, field) {
    if (node.type === 'TextureTransform') { for (const r of Array.from(this.rec.values())) { const a = r.node && r.node.type === 'Shape' && r.node.f.appearance; if (a && a.f.textureTransform === node && r.tn) this.rebuildShapeIn(r); } return; }
    return _ch.call(this, node, field);
  };
}

/* PhysicalMaterial side orientation. The stock body gives every PBRMaterial CounterClockWise (right: data geometry is wound counter-clockwise), but Babylon's own Box, Sphere, Cylinder and Cone are wound
   the other way in this right-handed scene (the Phong path already knows: refreshed above by geometryData). On a primitive the PBR material then treated the outside of a closed shape as its back:
   solid shapes drew their inside, and the normal pointed away from the light, so a PhysicalMaterial under a DirectionalLight came out black (oracle probe: 0 of 255, X_ITE 110; with the orientation of the
   Phong path 124). A primitive takes ClockWise, data geometry stays CounterClockWise. */
{
  const _mm = Body.prototype.makeMaterial;
  Body.prototype.makeMaterial = function (shape, g, spec, mesh) {
    const m = _mm.call(this, shape, g, spec, mesh);
    if (spec.kind === 'pbr' && m instanceof BABYLON.PBRMaterial && this.opts.ccw !== false) {
      let gd = null; try { gd = this.geometryData(g); } catch (e) { /* a primitive has no vertex data */ }
      m.sideOrientation = gd && gd.pos ? BABYLON.Material.CounterClockWiseSideOrientation : BABYLON.Material.ClockWiseSideOrientation;
    }
    return m;
  };
}

/* PixelTexture (2D). The stock body reads a texture's url only, so a PixelTexture drew as nothing (white). Its image field is [width, height, components, pixel...] (one integer per pixel,
   components 1 grey, 2 grey + alpha, 3 RGB, 4 RGBA, the first row at the bottom of the picture): a RawTexture with the nearest texel, as X_ITE draws it (sharp blocks). Found by the render oracle (lit_texture_pixel). */
{
  const _tex = Body.prototype.tex;
  Body.prototype.tex = function (texNode) {
    if (!texNode || texNode.type !== 'PixelTexture') return _tex.call(this, texNode);
    const hit = this.texCache.get(texNode.id); if (hit) return hit;
    const im = texNode.f.image || [], w = im[0], h = im[1], c = im[2];
    if (!(w > 0 && h > 0 && c >= 1 && c <= 4) || im.length < 3 + w * h) return null;
    const rgba = new Uint8Array(w * h * 4);
    for (let i = 0; i < w * h; i++) {
      const p = im[3 + i] >>> 0; let r, g, b, a = 255;
      if (c === 1) r = g = b = p & 255; else if (c === 2) { r = g = b = (p >>> 8) & 255; a = p & 255; } else if (c === 3) { r = (p >>> 16) & 255; g = (p >>> 8) & 255; b = p & 255; } else { r = (p >>> 24) & 255; g = (p >>> 16) & 255; b = (p >>> 8) & 255; a = p & 255; }
      rgba.set([r, g, b, a], i * 4);
    }
    /* invertY false: the rows are already bottom first, which is what Babylon's v = 0 reads. With invertY true (as before) every PixelTexture was mirrored top to bottom; specs whose
       pictures are symmetric in t did not see it, GeoElevationGrid and TextureProjector did (found when the WebGL2 lane made the projector visible) */
    const t = BABYLON.RawTexture.CreateRGBATexture(rgba, w, h, this.scene, false, false, BABYLON.Texture.NEAREST_SAMPLINGMODE);
    t.hasAlpha = c === 2 || c === 4;
    if (texNode.f.repeatS === false) t.wrapU = BABYLON.Texture.CLAMP_ADDRESSMODE; else t.wrapU = BABYLON.Texture.WRAP_ADDRESSMODE;
    if (texNode.f.repeatT === false) t.wrapV = BABYLON.Texture.CLAMP_ADDRESSMODE; else t.wrapV = BABYLON.Texture.WRAP_ADDRESSMODE;
    this.texCache.set(texNode.id, t);
    return t;
  };
}

/* UnlitMaterial without a texture (19775-1 4.0 17.2.2): no lighting, the shape is drawn in emissiveColor (default 1 1 1) with 1 - transparency. The stock body looked at the Material type for Material and
   PhysicalMaterial only, so an UnlitMaterial became "no Material": white, whatever its colour (oracle: exp2_a_unlit_default, emissive 0.5 drew 255 where X_ITE draws 128). A texture on an UnlitMaterial
   keeps the stock textured-unlit look (the picture alone; the emissiveColor tint of the picture is not applied). */
{
  const _mf = Body.prototype.materialsFor;
  Body.prototype.materialsFor = function (shape, g, app) {
    const mat = app && app.f.material;
    if (mat && mat.type === 'UnlitMaterial' && !(app.f.texture || mat.f.emissiveTexture) && !['Text', 'IndexedLineSet'].includes(g.type)) return [{ kind: 'unlitm', mat, deps: [mat] }];
    return _mf.call(this, shape, g, app);
  };
  const _mm = Body.prototype.makeMaterial;
  Body.prototype.makeMaterial = function (shape, g, spec, mesh) {
    if (spec.kind !== 'unlitm') return _mm.call(this, shape, g, spec, mesh);
    const m = new BABYLON.StandardMaterial('unlitm-' + (spec.mat.def || shape.id), this.scene);
    let gd = null; try { gd = this.geometryData(g); } catch (e) { /* a primitive has no vertex data */ }
    m.disableLighting = true; m.diffuseColor.set(0, 0, 0); m.specularColor.set(0, 0, 0);
    m.backFaceCulling = g.f.solid === true; m.twoSidedLighting = this.opts.twoSided !== false;
    m.sideOrientation = gd && gd.pos ? BABYLON.Material.CounterClockWiseSideOrientation : BABYLON.Material.ClockWiseSideOrientation;
    BR.unlit(m, spec.mat); return m;
  };
  BR.unlit = (m, mat) => {
    const e = mat.f.emissiveColor || [1, 1, 1]; m.emissiveColor.set(e[0], e[1], e[2]); m.alpha = 1 - (mat.f.transparency || 0);
    if (m.alpha < 0.999) { m.transparencyMode = BABYLON.Material.MATERIAL_ALPHABLEND; m.disableDepthWrite = true; }
  };
  const _ch = Body.prototype.changed;
  Body.prototype.changed = function (node, field) {
    if (node.type === 'UnlitMaterial') { for (const mesh of this.meshesOf.get(node.id) || []) if (mesh.material instanceof BABYLON.StandardMaterial && mesh.material.disableLighting) BR.unlit(mesh.material, node); return; }
    return _ch.call(this, node, field);
  };
}

/* The first Viewpoint of a world is bound at load (19775-1 23.4.1: the first Viewpoint node found in the file). The stock body kept its default pose (0 0 10) and bound nothing until a script or a
   ViewpointGroup asked, so a world whose Viewpoint is at z = 12 was drawn from z = 10. An OrthoViewpoint that comes first is bound by its own code above. R.bridge.bindFirstViewpoint = false keeps the
   older behaviour for a page built against it. */
{
  const _sw = Body.prototype.setWorld;
  Body.prototype.setWorld = function (...a) {
    const r = _sw.apply(this, a), w = this.world;
    if (w && w.nodes.some((n) => n.type === 'Fog')) BR.fog.reg(this);   // a world with a Fog and no LocalFog never started the per-frame fog code: the Fog was read and never drawn (oracle: lit_fog_linear)
    if (R.bridge.bindFirstViewpoint !== false && w) { const first = w.nodes.find((n) => n.type === 'Viewpoint' || n.type === 'OrthoViewpoint'); if (first && first.type === 'Viewpoint' && !first.f.isBound) { this.started = false; this.bindViewpoint(first, true); } }
    return r;
  };
}

/* ColorRGBA on the geometry sets: the alpha of the vertex colours becomes Babylon vertex alpha (the mesh is blended, sorted with the other transparent shapes), times 1 - the Material's transparency. */
{
  const _bg = Body.prototype.babylonGeometry;
  Body.prototype.babylonGeometry = function (g, wantColor) {
    const geo = _bg.call(this, g, wantColor), d = this.geometryData(g);
    if (d && d.alpha && d.col) { const rgba = geo.getVerticesData(BABYLON.VertexBuffer.ColorKind); if (rgba) { const c = Float32Array.from(rgba); for (let i = 0; i < d.alpha.length; i++) c[i * 4 + 3] = d.alpha[i]; geo.setVerticesData(BABYLON.VertexBuffer.ColorKind, c, true, 4); } }
    return geo;
  };
  const _mk = Body.prototype.makeMesh;
  Body.prototype.makeMesh = function (shape, g, spec, pass) {
    const mesh = _mk.call(this, shape, g, spec, pass);
    if (mesh && spec.kind === 'phong') { let d = null; try { d = this.geometryData(g); } catch (e) { /* no vertex data */ } if (d && d.alpha) { mesh.hasVertexAlpha = true; if (mesh.material) { mesh.material.transparencyMode = BABYLON.Material.MATERIAL_ALPHABLEND; mesh.material.disableDepthWrite = true; } mesh.alphaIndex = 1; } }
    return mesh;
  };
}

/* Line quality. The stock ribbon (the screen-width line behind IndexedLineSet, LineSet, Arc2D, Circle2D, Polyline2D) is a quad exactly widthPx wide with no edge, so a 1 px line missed pixel
   centres and drew as dashes on the CPU rasteriser. This version widens the quad by one pixel each side and fades the coverage over the outer pixel (distance to the line centre against half
   the width, in pixels), which is what the MSAA lines of X_ITE show; width, colour, tint and alpha are the stock uniforms, so every existing caller keeps working. The shader sources are swapped
   in under the stock names (the stock makeRibbon writes them on every call, the accessor below ignores that write). */
{
  const VS = `
attribute position: vec3f;
attribute other: vec3f;
attribute color: vec4f;
attribute uv: vec2f;
uniform worldViewProjection: mat4x4f;
uniform viewport: vec2f;
uniform widthPx: f32;
uniform tint: vec3f;
varying vC: vec4f;
varying vEdge: f32;
varying vHalf: f32;
@vertex
fn main(input: VertexInputs) -> FragmentInputs {
  let a = uniforms.worldViewProjection * vec4f(vertexInputs.position, 1.0);
  let b = uniforms.worldViewProjection * vec4f(vertexInputs.other, 1.0);
  let sa = a.xy / a.w * uniforms.viewport * 0.5;
  let sb = b.xy / max(b.w, 1e-5) * uniforms.viewport * 0.5;
  var dir = sb - sa;
  let l = length(dir);
  dir = select(vec2f(1.0, 0.0), dir / l, l > 1e-6);
  let nrm = vec2f(-dir.y, dir.x);
  let half = max(uniforms.widthPx, 1.0) * 0.5;
  let reach = half + 1.0;
  let off = nrm * vertexInputs.uv.y * reach * 2.0 / uniforms.viewport;
  vertexOutputs.position = vec4f(a.xy + off * a.w, a.z, a.w);
  vertexOutputs.vC = vec4f(vertexInputs.color.rgb * uniforms.tint, vertexInputs.color.a);
  vertexOutputs.vEdge = vertexInputs.uv.y * reach;
  vertexOutputs.vHalf = half;
}`;
  const FS = `
uniform alpha: f32;
varying vC: vec4f;
varying vEdge: f32;
varying vHalf: f32;
@fragment
fn main(input: FragmentInputs) -> FragmentOutputs {
  let cover = clamp(fragmentInputs.vHalf + 0.5 - abs(fragmentInputs.vEdge), 0.0, 1.0);
  fragmentOutputs.color = vec4f(fragmentInputs.vC.rgb, uniforms.alpha * cover);
}`;
  const store = BABYLON.ShaderStore.ShadersStoreWGSL;
  for (const [k, src] of [['ribbonVertexShader', VS], ['ribbonFragmentShader', FS]]) Object.defineProperty(store, k, { get: () => src, set: () => {}, configurable: true, enumerable: true });
}

/* Particle systems are not meshes: a world that goes away takes its Babylon particle systems and dot observers with it. */
{
  const _cw = Body.prototype.clearWorld;
  Body.prototype.clearWorld = function () {
    for (const r of this.rec.values()) if (r.dotObs) this.scene.onBeforeRenderObservable.remove(r.dotObs);
    this.scene.particleSystems.slice().forEach((p) => p.dispose());
    return _cw.call(this);
  };
}

/* Volume textures (Texturing3D): a PixelTexture3D, ComposedTexture3D or ImageTexture3D on an Appearance is a Babylon RawTexture3D sampled by (s, t, r) from the geometry's 3D or 4D texture
   coordinates (TextureCoordinate3D, TextureCoordinate4D), moved by a TextureTransform3D / TextureTransformMatrix3D. Without texture coordinates the box of the geometry maps to the volume (the longest
   side is s, then t, then r, all divided by the longest side, 19775-1 18.2.2). 2D coordinates read the volume at r = 0, as before. The shader is a WGSL ShaderMaterial: texel times diffuseColor shaded by
   the headlight (N dot view axis, two sided), plus emissiveColor; alpha from the voxel and Material transparency. Other lights do not reach it (gap). */
{
  const VS = `
attribute position: vec3f;
attribute normal: vec3f;
attribute uv: vec2f;
attribute uv2: vec2f;
uniform worldViewProjection: mat4x4f;
uniform worldView: mat4x4f;
varying vN: vec3f;
varying vW: vec4f;
varying vP: vec3f;
@vertex
fn main(input: VertexInputs) -> FragmentInputs {
  vertexOutputs.position = uniforms.worldViewProjection * vec4f(vertexInputs.position, 1.0);
  vertexOutputs.vP = (uniforms.worldView * vec4f(vertexInputs.position, 1.0)).xyz;
  vertexOutputs.vN = (uniforms.worldView * vec4f(vertexInputs.normal, 0.0)).xyz;
  vertexOutputs.vW = vec4f(vertexInputs.uv, vertexInputs.uv2);
}`;
  const FS = `
var volSampler: sampler;
var vol: texture_3d<f32>;
uniform texMat: mat4x4f;
uniform diffuse: vec3f;
uniform emissive: vec3f;
uniform alpha: f32;
uniform headlight: f32;
uniform head: f32;
uniform l0: vec4f;
uniform l1: vec4f;
uniform l2: vec4f;
uniform l3: vec4f;
uniform c0: vec3f;
uniform c1: vec3f;
uniform c2: vec3f;
uniform c3: vec3f;
uniform flipT: f32;
varying vN: vec3f;
varying vW: vec4f;
varying vP: vec3f;
fn lightTerm(n: vec3f, p: vec3f, l: vec4f, c: vec3f) -> vec3f {
  if (l.w < 0.5) { return vec3f(0.0); }
  let L = select(normalize(l.xyz - p), normalize(l.xyz), l.w < 1.5);
  return c * max(dot(n, L), 0.0);
}
@fragment
fn main(input: FragmentInputs) -> FragmentOutputs {
  let q = select(1.0, fragmentInputs.vW.w, abs(fragmentInputs.vW.w) > 1e-6);
  let tt = select(fragmentInputs.vW.y, 1.0 - fragmentInputs.vW.y, uniforms.flipT > 0.5);
  let p = (uniforms.texMat * vec4f(fragmentInputs.vW.x / q, tt / q, fragmentInputs.vW.z / q, 1.0)).xyz;
  let t = textureSample(vol, volSampler, p);
  let n = normalize(fragmentInputs.vN);
  let nf = select(-n, n, dot(n, -fragmentInputs.vP) >= 0.0);   // the side that faces the viewer lights (one-sided terms, two-sided surface)
  let sum = vec3f(abs(n.z) * uniforms.head) + lightTerm(nf, fragmentInputs.vP, uniforms.l0, uniforms.c0) + lightTerm(nf, fragmentInputs.vP, uniforms.l1, uniforms.c1) + lightTerm(nf, fragmentInputs.vP, uniforms.l2, uniforms.c2) + lightTerm(nf, fragmentInputs.vP, uniforms.l3, uniforms.c3);
  let lit = select(vec3f(1.0), sum, uniforms.headlight > 0.5);
  fragmentOutputs.color = vec4f(t.rgb * uniforms.diffuse * lit + uniforms.emissive, t.a * uniforms.alpha);
}`;
  BABYLON.ShaderStore.ShadersStoreWGSL['vol3dVertexShader'] = VS; BABYLON.ShaderStore.ShadersStoreWGSL['vol3dFragmentShader'] = FS;

  const upload = (body, node, entry, v) => {
    const old = entry.tex, tp = node.f.textureProperties, smooth = !!tp && /NICEST|AVG|LINEAR/i.test(String(tp.f.magnificationFilter || ''));   // 19775-1 18.4: the default filter is FASTEST (nearest), as X_ITE 16.6.0 draws a volume
    const t = new BABYLON.RawTexture3D(v ? v.rgba : new Uint8Array(4), v ? v.w : 1, v ? v.h : 1, v ? v.d : 1, BABYLON.Constants.TEXTUREFORMAT_RGBA, body.scene, false, false, smooth ? BABYLON.Texture.BILINEAR_SAMPLINGMODE : BABYLON.Texture.NEAREST_SAMPLINGMODE);
    t.wrapU = node.f.repeatS ? BABYLON.Texture.WRAP_ADDRESSMODE : BABYLON.Texture.CLAMP_ADDRESSMODE; t.wrapV = node.f.repeatT ? BABYLON.Texture.WRAP_ADDRESSMODE : BABYLON.Texture.CLAMP_ADDRESSMODE; t.wrapR = node.f.repeatR ? BABYLON.Texture.WRAP_ADDRESSMODE : BABYLON.Texture.CLAMP_ADDRESSMODE;
    entry.tex = t; entry.ready = !!v; entry.alpha = !!v && (() => { for (let i = 3; i < v.rgba.length; i += 4) if (v.rgba[i] < 255) return true; return false; })();
    for (const m of entry.mats) { m.setTexture('vol', t); m._blend = entry.alpha || m._tr; }
    if (old) setTimeout(() => { try { old.dispose(); } catch (e) { /* gone */ } }, 100);
  };
  Body.prototype.volTexture = function (node, mat) {
    const key = 'vol:' + node.id; let e = this.texCache.get(key);
    if (!e) {
      e = { tex: null, mats: new Set(), ready: false }; this.texCache.set(key, e); upload(this, node, e, null);
      BR.vol.data(this, node, (v) => { if (this.texCache.get(key) === e) upload(this, node, e, v); });
    }
    e.mats.add(mat); mat.setTexture('vol', e.tex); return e;
  };
  BR.vol.reload = (body, node) => { const e = body.texCache.get('vol:' + node.id); if (!e) return; BR.vol.data(body, node, (v) => upload(body, node, e, v)); };
  const _mf = Body.prototype.materialsFor;
  Body.prototype.materialsFor = function (shape, g, app) {
    const t = app && app.f.texture;
    if (t && BR.vol.is3D(t) && !['Text', 'IndexedLineSet'].includes(g.type) && !(R.bridge.specs.get(g.type) || {}).points && !(R.bridge.specs.get(g.type) || {}).lines) {
      const mat = app.f.material && /^(Material|PhysicalMaterial|UnlitMaterial)$/.test(app.f.material.type) ? app.f.material : null;
      return [{ kind: 'vol', mat, tex: t, tt: app.f.textureTransform, deps: [t, mat, app.f.textureTransform].filter(Boolean) }];
    }
    return _mf.call(this, shape, g, app);
  };
  const _mm = Body.prototype.makeMaterial;
  Body.prototype.makeMaterial = function (shape, g, spec, mesh) {
    if (spec.kind !== 'vol') return _mm.call(this, shape, g, spec, mesh);
    const m = new BABYLON.ShaderMaterial('vol-' + shape.id, this.scene, { vertex: 'vol3d', fragment: 'vol3d' },
      { attributes: ['position', 'normal', 'uv', 'uv2'], uniforms: ['worldViewProjection', 'worldView', 'texMat', 'diffuse', 'emissive', 'alpha', 'headlight', 'head', 'l0', 'l1', 'l2', 'l3', 'c0', 'c1', 'c2', 'c3', 'flipT'], samplers: ['vol'], shaderLanguage: BABYLON.ShaderLanguage.WGSL, needAlphaBlending: true });
    const f = spec.mat ? spec.mat.f : null, dc = f ? (f.diffuseColor || f.baseColor || f.unlitColor || [1, 1, 1]) : [1, 1, 1], ec = f && f.emissiveColor && spec.mat.type !== 'PhysicalMaterial' ? f.emissiveColor : [0, 0, 0];
    m.setVector3('diffuse', new BABYLON.Vector3(spec.mat ? dc[0] : 1, spec.mat ? dc[1] : 1, spec.mat ? dc[2] : 1)); m.setVector3('emissive', new BABYLON.Vector3(ec[0], ec[1], ec[2]));
    m.setFloat('alpha', f ? 1 - (f.transparency || 0) : 1); m.setFloat('headlight', spec.mat && spec.mat.type !== 'UnlitMaterial' ? 1 : 0);
    let gd = null; try { gd = this.geometryData(g); } catch (e) { /* a primitive has no vertex data */ }
    m.setFloat('flipT', gd && gd.pos ? 0 : 1);       // Box, Sphere and Cylinder keep Babylon's own uv, whose v runs the other way from the pixel rows of a volume
    m.setMatrix('texMat', BABYLON.Matrix.FromArray(BR.vol.matrix(spec.tt)));
    m.alphaMode = BABYLON.Engine.ALPHA_COMBINE; m.backFaceCulling = false; m._vol = true; m._tr = !!f && (f.transparency || 0) > 0; m._blend = m._tr;
    m.needAlphaBlending = () => !!m._blend;     // an opaque volume writes depth (Babylon draws a blended mesh without), so the far faces of a box do not paint over the near one
    this.volTexture(spec.tex, m);
    if (m._shaded = !!spec.mat && spec.mat.type !== 'UnlitMaterial') {   // the volume is shaded by the headlight and by up to four directional or point lights (spot lights act as point lights: no cone), in view space, refreshed every frame
      const body = this, sc = this.scene, C = [0, 0, 0, 0].map(() => new BABYLON.Vector3(0, 0, 0)), O = [0, 0, 0, 0].map(() => new BABYLON.Vector4(0, 0, 0, 0));
      m._lightObs = sc.onBeforeRenderObservable.add(() => {
        if (m.isDisposed && m.isDisposed()) return;
        const ni = body.world && body.world.nodes.find((x) => x.type === 'NavigationInfo'), V = sc.activeCamera.getViewMatrix(); m.setFloat('head', !ni || ni.f.headlight !== false ? 1 : 0);
        const ls = (body._x3dLights || []).filter((l) => l.isEnabled()).slice(0, 4);
        for (let i = 0; i < 4; i++) {
          const l = ls[i], v = O[i]; if (!l) { v.set(0, 0, 0, 0); m.setVector4('l' + i, v); m.setVector3('c' + i, C[i]); continue; }
          const col = l.diffuse, k = l.intensity;
          if (l.getClassName() === 'DirectionalLight') { const d = BABYLON.Vector3.TransformNormal(l.getShadowDirection().scale(-1), V); d.normalize(); v.set(d.x, d.y, d.z, 1); }
          else { const p = BABYLON.Vector3.TransformCoordinates(l.getAbsolutePosition(), V); v.set(p.x, p.y, p.z, 2); }
          m.setVector4('l' + i, v); m.setVector3('c' + i, C[i].set(col.r * k, col.g * k, col.b * k));
        }
      });
      m.onDisposeObservable.add(() => sc.onBeforeRenderObservable.remove(m._lightObs));
    }
    return m;
  };
  /* texture coordinates: 3D / 4D lists read with their own stride (the stock reader code reads two numbers per coordinate), default box mapping, and a second UV set for r and q */
  const _gd = Body.prototype.geometryData;
  Body.prototype.geometryData = function (g) {
    const d = _gd.call(this, g); if (!d || !d.pos) return d;
    const f = (g.__src || g).f || {}, T = f.texCoord, tcw = BR.tcWidth(T);
    if (d._uvw !== undefined || d.uvw) return d;
    const need = BR.vol && (this._volAny ||= this.world.nodes.some((x) => x.type === 'Appearance' && BR.vol.is3D(x.f.texture)));
    if (!need && tcw === 2) return d;
    const n = d.pos.length / 3, uvw = new Float32Array(n * 4), uv = new Float32Array(n * 2);
    if (tcw > 2) {
      const P = T.f.point, src = g.__src || g; let ix = null;
      if (src.type === 'IndexedFaceSet') { ix = []; const ci = f.coordIndex, TI = f.texCoordIndex && f.texCoordIndex.length ? f.texCoordIndex : ci; let face = []; const fl = () => { if (face.length >= 3) ix.push(...face); face = []; }; for (let i = 0; i < ci.length; i++) { if (ci[i] < 0) fl(); else face.push(TI[i]); } fl(); }
      for (let i = 0; i < n; i++) { const k = (ix ? ix[i] : i) * tcw; uv[i * 2] = P[k]; uv[i * 2 + 1] = P[k + 1]; uvw.set([P[k], P[k + 1], P[k + 2], tcw > 3 ? P[k + 3] : 1], i * 4); }
    } else if (!T && !(d.uv && ['Box', 'Sphere', 'Cylinder', 'Cone'].includes((g.__src || g).type)) && !(g.__src && g.__src.type !== 'IndexedFaceSet' && R.bridge.specs.get(g.__src.type))) {      // no texture coordinates: the box of the geometry
      const lo = [1e30, 1e30, 1e30], hi = [-1e30, -1e30, -1e30]; for (let i = 0; i < n; i++) for (let k = 0; k < 3; k++) { lo[k] = Math.min(lo[k], d.pos[i * 3 + k]); hi[k] = Math.max(hi[k], d.pos[i * 3 + k]); }
      const size = [0, 1, 2].map((k) => hi[k] - lo[k]), ord = [0, 1, 2].sort((a, b) => size[b] - size[a]), L = size[ord[0]] || 1;
      for (let i = 0; i < n; i++) { const c = [0, 1, 2].map((k) => (d.pos[i * 3 + k] - lo[k]) / L); uv[i * 2] = c[ord[0]]; uv[i * 2 + 1] = c[ord[1]]; uvw.set([c[ord[0]], c[ord[1]], c[ord[2]], 1], i * 4); }
    } else if (d.uv) { for (let i = 0; i < n; i++) uvw.set([d.uv[i * 2], d.uv[i * 2 + 1], 0, 1], i * 4); }
    if (tcw > 2 || !T) d.uv = uv;
    d.uvw = uvw; d._uvw = true; return d;
  };
  const _bg = Body.prototype.babylonGeometry;
  Body.prototype.babylonGeometry = function (g, wantColor) {
    const geo = _bg.call(this, g, wantColor), d = this.geometryData(g);
    if (d && d.pos && d.idx && !d.nrm && !geo._rhn) {      // normals the stock code made with Babylon's left-handed rule point away from the front of a counter-clockwise face of this right-handed scene
      const nrm = new Float32Array(d.pos.length); BABYLON.VertexData.ComputeNormals(d.pos, d.idx, nrm, { useRightHandedSystem: true }); geo.setVerticesData(BABYLON.VertexBuffer.NormalKind, nrm, false, 3); geo._rhn = true;
    }
    if (d && d.uvw && !geo._uv2) { const uv2 = new Float32Array(d.uvw.length / 2); for (let i = 0; i < d.uvw.length / 4; i++) { uv2[i * 2] = d.uvw[i * 4 + 2]; uv2[i * 2 + 1] = d.uvw[i * 4 + 3]; } geo.setVerticesData(BABYLON.VertexBuffer.UV2Kind, uv2, false, 2); geo._uv2 = true; }
    return geo;
  };
}

/* Unlit textured shapes (a shape with a texture and no Material, 19775-1 17.2.2 table: the texture alone gives the colour). The stock body draws them with backFaceCulling off and depth write off for every
   geometry, so a closed box shows its far faces over its near ones in whatever order they come (blocks of the wrong face in the picture). Now a solid geometry (solid TRUE, the default of the solid
   shapes) culls its back faces, with the X3D winding, and writes depth; solid FALSE and every shape with a see-through image keep the stock look. */
R.bridge.winding = (mesh) => {   // +1 when the first triangles run counter-clockwise round their vertex normal (seen along it), -1 clockwise, 0 when unknown
  const P = mesh.getVerticesData('position'), N = mesh.getVerticesData('normal'), I = mesh.getIndices(); if (!P || !N || !I || I.length < 3) return 0;
  let s = 0; for (let t = 0; t < Math.min(I.length, 90); t += 3) {
    const a = I[t] * 3, b = I[t + 1] * 3, c = I[t + 2] * 3, u = [P[b] - P[a], P[b + 1] - P[a + 1], P[b + 2] - P[a + 2]], v = [P[c] - P[a], P[c + 1] - P[a + 1], P[c + 2] - P[a + 2]];
    s += (u[1] * v[2] - u[2] * v[1]) * N[a] + (u[2] * v[0] - u[0] * v[2]) * N[a + 1] + (u[0] * v[1] - u[1] * v[0]) * N[a + 2];
  }
  return s > 0 ? 1 : s < 0 ? -1 : 0;
};
{
  const _mm = Body.prototype.makeMaterial;
  Body.prototype.makeMaterial = function (shape, g, spec, mesh) {
    const m = _mm.call(this, shape, g, spec, mesh);
    if (m instanceof BABYLON.ShaderMaterial && /^unlit-/.test(m.name) && g.f && g.f.solid === true) {
      const tn = shape.f.appearance && shape.f.appearance.f.texture, alpha = !tn || (tn.type === 'PixelTexture' ? [2, 4].includes((tn.f.image || [0, 0, 0])[2]) : /\.(png|webp|gif|avif)(\?|$)|^data:image\/(png|webp|gif|avif)/i.test((tn.f.url && tn.f.url[0]) || ''));
      const w = mesh && R.bridge.winding(mesh);   // which way the triangles of this mesh turn round their own normal (Babylon's box, sphere and cylinder against the reader's face sets)
      if (w) { m.backFaceCulling = true; m.sideOrientation = w > 0 ? BABYLON.Material.CounterClockWiseSideOrientation : BABYLON.Material.ClockWiseSideOrientation; }   // a solid never shows its back, see-through image or not
      if (!alpha) m.disableDepthWrite = false;
    }
    return m;
  };
}

/* Background and TextureBackground skies (BR.bg.make) belong to the world that made them: a world that is replaced took its sky meshes with it only for the nodes that were rebuilt, the others stayed
   in the scene and drew the old sky behind the next world; the clear colour a Background had set stayed as well. Found by the batch runner: the sky of the last TextureBackground fixture showed in every fixture run after it in the same page. */
{
  const _cw = Body.prototype.clearWorld;
  Body.prototype.clearWorld = function () {
    if (this._bg) { for (const l of this._bg.values()) for (const m of l) { try { m.dispose(false, false); } catch (e) { /* gone with the scene */ } } this._bg.clear(); }
    this._clear0 ||= this.scene.clearColor.clone();
    const r = _cw.call(this); this.scene.clearColor.copyFrom(this._clear0);   // the stock Background sets the clear colour and a world without one never reset it
    return r;
  };
}

/* HAnim skin: a shape the body rebuilds (a Coordinate changed) loses its bone weights and morph targets, so the humanoids and segments bind again; a world that goes takes its skeletons with it
   (the node file HAnimHumanoid.js holds the skin; Body is not defined yet when node files load, so the two wrappers live here) */
{
  const H = R.bridge.hanim;
  const _re = Body.prototype.rebuildShapeIn;
  Body.prototype.rebuildShapeIn = function (r) {
    const out = _re.call(this, r);
    for (const rec of this.rec.values()) if (rec.hum && rec.node._hs && rec.node.f.skinCoord) H.bindSkin(this, rec.node);
    for (const x of this.world.nodes) if (x.type === 'HAnimSegment' && x._hs) H.bindSegment(this, x);
    return out;
  };
  const _cw = Body.prototype.clearWorld;
  Body.prototype.clearWorld = function () {
    if (this._hanimObs) { this.scene.onBeforeRenderObservable.remove(this._hanimObs); this._hanimObs = null; }
    if (this.world) for (const n of this.world.nodes) { if (n.type === 'HAnimHumanoid') H.unbind(this, n); if (n.type === 'HAnimSegment') H.unbindSegment(n); }
    return _cw.call(this);
  };
}

/* TextureProjector / TextureProjectorParallel (src/nodes/TextureProjector.js): the per frame pass and the list of projectors belong to the world; a world that goes leaves the plugins of its materials with no projector (their defines go off). */
{
  const _cw = Body.prototype.clearWorld;
  Body.prototype.clearWorld = function () {
    if (this._projObs) { this.scene.onBeforeRenderObservable.remove(this._projObs); this._projObs = null; }
    this._projectors = []; this._projState = { list: [], key: '' }; this._projKey = '';
    return _cw.call(this);
  };
}

/* Geospatial: GeoCoordinate points are geographic, so every reader of coord.f.point must see local metres (R.bridge.geo.coordOf: geocentric minus the GeoOrigin, or in its east / up / south frame
   with rotateYUp). The stock geometry code reads f.coord, so for a geometry that holds a GeoCoordinate it is handed a stand-in whose `f` has the converted coordinate in its place (same id, so the
   geometry cache keys on the node's own version plus the GeoOrigin context). A bridge geometry (spec.geometry, __src) reads the real node and calls BR.compose, which converts itself.
   GeoViewpoint: the pose comes from R.bridge.geo (position and centerOfRotation in local metres, orientation composed with the frame at `position`), near 0.125 and far 1e9 as in X_ITE. */
{
  const B = Body.prototype, GV = (v) => v && v.type === 'GeoViewpoint';
  const sub = (g) => {
    const c = g && g.f && g.f.coord;
    return c && c.type === 'GeoCoordinate' && !g.__src ? Object.create(g, { f: { value: Object.assign({}, g.f, { coord: R.bridge.geo.view(c) }) } }) : g;
  };
  const _data = B.geometryData;
  B.geometryData = function (g) { return _data.call(this, sub(g)); };
  const _rib = B.makeRibbon;
  if (_rib) B.makeRibbon = function (shape, g, spec, name) { return _rib.call(this, shape, sub(g), spec, name); };
  const _pose = B.vpPose;
  B.vpPose = function (vp) {
    if (!GV(vp)) return _pose.call(this, vp);
    const G = R.bridge.geo, f = vp.f, par = (this.vpParent && this.vpParent.get(vp)) || null;
    let pos = G.local(vp, f.position), center = G.local(vp, f.centerOfRotation);
    const m = G.locationMatrix(vp, f.position);
    const fq = BABYLON.Quaternion.FromRotationMatrix(BABYLON.Matrix.FromValues(m[0], m[1], m[2], 0, m[4], m[5], m[6], 0, m[8], m[9], m[10], 0, 0, 0, 0, 1));
    let q = R.quat.mul([fq.x, fq.y, fq.z, fq.w], R.quat.fromAxisAngle(f.orientation, f.orientation[3]));
    if (par && par.computeWorldMatrix) {
      const M = par.computeWorldMatrix(true);
      const P = BABYLON.Vector3.TransformCoordinates(new BABYLON.Vector3(...pos), M), C = BABYLON.Vector3.TransformCoordinates(new BABYLON.Vector3(...center), M);
      const sc = new BABYLON.Vector3(), rq = new BABYLON.Quaternion(), tr = new BABYLON.Vector3(); M.decompose(sc, rq, tr);
      pos = [P.x, P.y, P.z]; center = [C.x, C.y, C.z]; q = R.quat.mul([rq.x, rq.y, rq.z, rq.w], q);
    }
    const fov = f.fieldOfView > 0 && f.fieldOfView < Math.PI ? f.fieldOfView : Math.PI / 4;
    return { pos, q: R.quat.norm(q), center, fov, geo: { near: f.nearDistance > 0 ? f.nearDistance : 0.125, far: f.farDistance > 0 ? f.farDistance : 1e9 } };
  };
  const _apply = B.applyCamera;
  B.applyCamera = function () { _apply.call(this); const g = this.pose && this.pose.geo; if (g) { this.cam.minZ = g.near; this.cam.maxZ = g.far; } };
  const _bind = B.bindViewpoint;
  B.bindViewpoint = function (vp, on) {
    const prev = this.bound; _bind.call(this, vp, on);
    if (on && (GV(vp) || GV(prev))) { this.tr = null; this.pose = this.vpPose(vp); this.started = true; this.applyCamera(); }      // a GeoViewpoint is reached by a cut (X_ITE teleports between it and a plain Viewpoint)
  };
  const _sw = B.setWorld;
  B.setWorld = function (...a) {              // a GeoViewpoint that comes first in the file is bound at load, like the first Viewpoint
    const r = _sw.apply(this, a), w = this.world, first = w && w.nodes.find((n) => n.type === 'Viewpoint' || n.type === 'OrthoViewpoint' || n.type === 'GeoViewpoint');
    if (GV(first) && !first.f.isBound) { this.started = false; this.bindViewpoint(first, true); }
    return r;
  };
}

/* MultiTextureCoordinate: a geometry's coordinates for its texture channels. The picture is made in the first channel's coordinates (a MultiTexture is combined on one canvas, the other channels
   are carried as affine maps in its combine step), so the vertex data reads channel 0. Outermost geometryData wrapper: everything below sees a plain TextureCoordinate. */
{
  const _d = Body.prototype.geometryData;
  Body.prototype.geometryData = function (g) {
    const T = g.f && g.f.texCoord;
    if (T && T.type === 'MultiTextureCoordinate') return _d.call(this, Object.create(g, { f: { value: Object.assign({}, g.f, { texCoord: (T.f.texCoord || [])[0] || null }) } }));
    return _d.call(this, g);
  };
}

/* a Coordinate that is the control point list of a NurbsCurve: moving a point draws the curve again, and every surface that is swung or swept along (or cut by) that curve */
{
  const _gcn = Body.prototype.geometryChanged;
  Body.prototype.geometryChanged = function (n) { _gcn.call(this, n); if (n.type === 'Coordinate') for (const c of this.world.nodes) if (c.type === 'NurbsCurve' && c.f.controlPoint === n) { this.regeo(c); BR.nurbs.redrawUsers(this, c); } };
}

/* ImageTexture on the stock path (batch 5, found by the 260-scene render oracle and the new ImageTexture fixture; picture compared with X_ITE 16.6.0):
   1. X_ITE magnifies an image smaller than 16 x 16 with hard texels; the stock Texture is trilinear, so a 4 x 4 image came out as a smeared blur (MAE 91 of 255 against X_ITE on the oracle scene).
   NOT fixed, found in the same picture: on a Box the image is upside down against X_ITE (an IndexedFaceSet quad with texture coordinates is right way up). Turning the V of the mesh UVs and of geometryData's uv /
   uvw changed nothing (MAD identical to 0.01), so the flip is made somewhere else (Suspected: the right-handed scene or a later texture-matrix step); Cylinder, Cone and Sphere are not checked. Logged as a gap. */
{
  const _tex5 = Body.prototype.tex;
  Body.prototype.tex = function (texNode) {
    const had = texNode && this.texCache.get(texNode.id), t = _tex5.call(this, texNode);
    if (t && !had && texNode.type === 'ImageTexture' && t.onLoadObservable) t.onLoadObservable.addOnce(() => { const z = t.getSize(); if (z.width < 16 && z.height < 16) t.updateSamplingMode(BABYLON.Texture.NEAREST_SAMPLINGMODE); });
    return t;
  };
}
