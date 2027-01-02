// The CesiumJS member of the X3D render family.
//
//   import { openX3D } from './x3d-cesium.js';
//   const x = await openX3D(Cesium, viewer, 'out/quarter/tileset.json');
//   x.on('touch', (e) => console.log(e.sensor.def, e.key));
//   x.highlight('Site/B03_04/Spire/Spire_Body', '#ffb000');  await x.flyTo('Spire_Body');
//
// A tileset has tiles and batches; an X3D scene has DEF names. This file puts the scene's own names back on top of CesiumJS:
// everything is addressed by (defPath, def, occurrence), and nothing by tile. A highlight is therefore still there after the
// viewer has swapped a coarse tile for a fine one. Cesium is an argument, so there is one copy of it: yours.

export const keyOf = (path, occurrence = 0) => `${path}#${occurrence}`;

/** Metres at which a tile of this geometric error hands over to its children, for a canvas this high and a vertical field of view. */
export const refineDistance = (error, height, fovy, sse = 16) => (error * height) / (2 * Math.tan(fovy / 2) * sse);

/** The sensor an X3D browser would wake for geometry at this path: the one whose parent is the nearest ancestor. */
export function sensorFor(sensors, path) {
  let best = null;
  for (const s of sensors)
    if ((s.path === '' || path === s.path || path.startsWith(`${s.path}/`)) && (!best || s.path.length > best.path.length)) best = s;
  return best;
}

export async function openX3D(Cesium, viewer, url, options = {}) {
  const base = new URL(url, globalThis.location?.href);
  const res = await fetch(new URL('scene.json', base));
  const scene = res.ok && (await res.json());
  if (scene?.schema !== 'x3d.loom/cesium-scene/1') throw new Error(`${base}: no scene.json beside this tileset, so it has no X3D names. Build it with: python3 -m x3dcesium build`);
  const tileset = await Cesium.Cesium3DTileset.fromUrl(base.href, { cullRequestsWhileMoving: false, ...options });
  viewer.scene.primitives.add(tileset);
  return new X3DTileset(Cesium, viewer, tileset, scene);
}

export class X3DTileset {
  constructor(Cesium, viewer, tileset, scene) {
    Object.assign(this, { Cesium, viewer, tileset, scene, hidden: new Set(), colors: new Map(), rows: new Map(), byDef: new Map() });
    this.paint = null;                                                           // (identity) => css colour or null: a rule for everything
    this.only = null;                                                            // (identity) => boolean: what is shown
    for (const [path, def, occurrence, x, y, z, radius] of scene.index) {
      const row = { key: keyOf(path, occurrence), path, def, occurrence, center: [x, y, z], radius };
      this.rows.set(row.key, row);
      if (!this.byDef.has(def)) this.byDef.set(def, []);
      this.byDef.get(def).push(row);
    }
    this.listeners = new Map();
    const css = new Map(), parse = (c) => css.get(c) ?? css.set(c, Cesium.Color.fromCssColorString(c)).get(c);
    // A custom style is CesiumJS's own way to say this for every tile, those not loaded yet included.
    this.style = new Cesium.Cesium3DTileStyle();
    this.style.color = { evaluateColor: (f, out) => {
      const id = this.identify(f), c = this.colors.get(id.key) ?? (this.paint && this.paint(id));
      return Cesium.Color.clone(c ? parse(c) : Cesium.Color.WHITE, out);
    } };
    this.style.show = { evaluate: (f) => { const id = this.identify(f); return !this.hidden.has(id.key) && (!this.only || this.only(id)); } };
    tileset.style = this.style;
    this.drawn = new Set();                                                      // the tiles of the last frame
    this.off = [viewer.scene.preUpdate.addEventListener(() => this.drawn.clear()), tileset.tileVisible.addEventListener((t) => this.drawn.add(t))];
    this.input = new Cesium.ScreenSpaceEventHandler(viewer.scene.canvas);
    this.input.setInputAction((e) => this.#pointer('touch', e.position), Cesium.ScreenSpaceEventType.LEFT_CLICK);
    this.input.setInputAction((e) => this.listeners.get('over')?.size && this.#pointer('over', e.endPosition), Cesium.ScreenSpaceEventType.MOUSE_MOVE);
  }

  // ---- identity
  identify(feature) {
    const path = feature.getProperty('defPath') ?? '', occurrence = Number(feature.getProperty('occurrence') ?? 0);
    return { key: keyOf(path, occurrence), path, def: feature.getProperty('def') ?? '', occurrence, feature };
  }

  /** Everything the tiles say about one feature: identity, IFC class, name, property sets. */
  properties(feature) {
    return Object.fromEntries(feature.getPropertyIds().map((k) => [k, feature.getProperty(k)]).filter(([, v]) => v !== undefined && v !== ''));
  }

  pick(position) {
    const f = this.viewer.scene.pick(position);
    if (!(f instanceof this.Cesium.Cesium3DTileFeature) || f.tileset !== this.tileset) return null;
    return { ...this.identify(f), properties: this.properties(f) };
  }

  /** A DEF, a path, a path#occurrence or an array of them -> rows of the scene. */
  find(what) {
    if (Array.isArray(what)) return what.flatMap((w) => this.find(w));
    if (typeof what === 'object') return [what];
    if (this.rows.has(what)) return [this.rows.get(what)];
    if (this.byDef.has(what)) return this.byDef.get(what);
    return [...this.rows.values()].filter((r) => r.path === what || r.path.startsWith(`${what}/`) || r.path.endsWith(`/${what}`) || r.path.includes(`/${what}/`));
  }

  search(text, limit = 50) {
    const t = text.toLowerCase(), out = [];
    for (const r of this.rows.values()) if (r.path.toLowerCase().includes(t) && out.push(r) >= limit) break;
    return out;
  }

  // ---- state, kept by name and not by tile
  // (CesiumJS multiplies a feature colour into the material: amber on blue glass reads olive. Use a light colour, or isolate.)
  highlight(what, color = '#ffb000') { for (const r of this.find(what)) color ? this.colors.set(r.key, color) : this.colors.delete(r.key); this.refresh(); }
  hide(what) { for (const r of this.find(what)) this.hidden.add(r.key); this.refresh(); }
  show(what) { for (const r of this.find(what)) this.hidden.delete(r.key); this.refresh(); }
  isolate(what) { const keep = new Set(this.find(what).map((r) => r.key)); this.only = (id) => keep.has(id.key); this.refresh(); }
  reset() { this.hidden.clear(); this.colors.clear(); this.paint = this.only = null; this.refresh(); }
  refresh() { this.tileset.makeStyleDirty(); this.viewer.scene.requestRender(); }

  // ---- space: X3D's y-up metres to the Earth and back
  get frame() {
    const { Matrix4 } = this.Cesium;
    return Matrix4.multiply(this.tileset.root.computedTransform, Matrix4.fromRowMajorArray([1, 0, 0, 0, 0, 0, -1, 0, 0, 1, 0, 0, 0, 0, 0, 1]), new Matrix4());
  }
  toEarth([x, y, z]) { const C = this.Cesium; return C.Matrix4.multiplyByPoint(this.frame, new C.Cartesian3(x, y, z), new C.Cartesian3()); }
  toScene(p) { const C = this.Cesium, v = C.Matrix4.multiplyByPoint(C.Matrix4.inverseTransformation(this.frame, new C.Matrix4()), p, new C.Cartesian3()); return [v.x, v.y, v.z]; }
  #turn(v) { const C = this.Cesium; return C.Cartesian3.normalize(C.Matrix4.multiplyByPointAsVector(this.frame, new C.Cartesian3(...v), new C.Cartesian3()), new C.Cartesian3()); }

  // ---- camera
  flyTo(what, { duration = 1.6, heading = 30, pitch = -25, range } = {}) {
    const C = this.Cesium, rows = this.find(what);
    if (!rows.length) throw new Error(`nothing in this scene is called ${what}`);
    const s = C.BoundingSphere.fromBoundingSpheres(rows.map((r) => new C.BoundingSphere(this.toEarth(r.center), r.radius)));
    return new Promise((complete) => this.viewer.camera.flyToBoundingSphere(s, { duration, complete: () => complete(true), cancel: () => complete(false),
      offset: new C.HeadingPitchRange(C.Math.toRadians(heading), C.Math.toRadians(pitch), range ?? Math.max(s.radius * 3, 4)) }));
  }

  /** Bind an X3D Viewpoint by DEF: its own position, orientation and field of view (X3D's is the smaller of the two angles; so is this). */
  bindViewpoint(def, duration = 1.6) {
    const C = this.Cesium, v = this.scene.viewpoints.find((w) => w.def === def);
    if (!v) throw new Error(`no Viewpoint ${def}`);
    const [x, y, z, a] = v.orientation, len = Math.hypot(x, y, z) || 1;
    const q = C.Matrix3.fromQuaternion(C.Quaternion.fromAxisAngle(new C.Cartesian3(x / len, y / len, z / len), a));
    const at = (k, s) => { const c = C.Matrix3.getColumn(q, k, new C.Cartesian3()); return this.#turn([c.x * s, c.y * s, c.z * s]); };
    const { canvas } = this.viewer.scene, ratio = canvas.clientWidth / canvas.clientHeight, frustum = this.viewer.camera.frustum;
    if (v.fov && frustum.fov !== undefined) frustum.fov = ratio >= 1 ? 2 * Math.atan(Math.tan(v.fov / 2) * ratio) : 2 * Math.atan(Math.tan(v.fov / 2) / ratio);
    return new Promise((complete) => this.viewer.camera.flyTo({ destination: this.toEarth(v.position), orientation: { direction: at(2, -1), up: at(1, 1) }, duration,
      complete: () => complete(true), cancel: () => complete(false) }));
  }

  // ---- events, from the scene's own TouchSensors and Anchors
  on(type, fn) { if (!this.listeners.has(type)) this.listeners.set(type, new Set()); this.listeners.get(type).add(fn); return () => this.listeners.get(type).delete(fn); }
  #emit(type, e) { for (const fn of this.listeners.get(type) ?? []) fn(e); }
  #pointer(type, position) {
    const hit = this.pick(position);
    if (type === 'over' && hit?.key === this.overKey) return;
    if (type === 'over') this.overKey = hit?.key;
    const point = hit && type === 'touch' ? this.viewer.scene.pickPosition(position) : undefined;
    this.#emit(type, { ...(hit ?? { key: null }), sensor: hit && sensorFor(this.scene.sensors, hit.path), hitPoint: point && this.toScene(point) });
  }

  /** Each level of the tree: tiles, tiles drawn in the last frame, and the distance at which it gives way to the next one. */
  levels() {
    const out = [], { canvas } = this.viewer.scene, { fovy } = this.viewer.camera.frustum;
    const walk = (t, depth) => {
      const l = (out[depth] ??= { depth, tiles: 0, drawn: 0, refinesAt: 0 });
      l.tiles++; l.drawn += this.drawn.has(t);
      l.refinesAt = Math.max(l.refinesAt, refineDistance(t.geometricError, canvas.clientHeight, fovy, this.tileset.maximumScreenSpaceError));
      t.children.forEach((c) => walk(c, depth + 1));
    };
    walk(this.tileset.root, 0);
    return out;
  }

  destroy() { this.off.forEach((f) => f()); this.input.destroy(); this.viewer.scene.primitives.remove(this.tileset); }
}
