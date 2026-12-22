/* Inline for the Babylon body (the port of buildInline/loadInline in x3d.threejs/bridge/src/body-three.js). An .x3d file is parsed by the SAI shim and its roots are built under the Inline's
   TransformNode; a .glb or .gltf file is read by Babylon's glTF loader, one AssetContainer per url, instantiated under the node. The loader is not part of the core build: a page that has it
   loaded needs nothing, another sets window.X3DLoaders = () => Promise that loads babylonjs.loaders. load FALSE or a url change unloads; urls are tried in order.
   While glTF files are on the way the body draws a few frames a second only: the loader finishes textures and materials through the render loop, and a full-rate loop starves it.
   Gaps: a TouchSensor does not pick glTF meshes, glTF animations are not played, lights and textures of an inline .x3d behave as in the three.js body. */
{
  const GLTF = /\.(glb|gltf)(\?|#|$)/i;
  const P = Body.prototype;
  const _build = P.build;
  P.build = function (n, parent, chain) {
    if (!n || n.type !== 'Inline') return _build.call(this, n, parent, chain);
    const tn = new BABYLON.TransformNode(n.def || 'Inline', this.scene); tn.parent = parent;
    const r = { node: n, tn, kids: [], chain: [n, ...chain], loaded: false, gen: 0 }; (this.inlines ||= new Set()).add(r); this.rec.set(n.id, r);
    if (n.f.visible === false) tn.setEnabled(false);
    if (n.f.load !== false) this.loadInline(n, r);
    return r;
  };
  P.gltfContainer = function (url) {
    const cache = (this._gltf ||= new Map()); let p = cache.get(url);
    if (p) return p;
    p = (async () => {
      const ready = () => BABYLON.SceneLoader.IsPluginForExtensionAvailable('.glb');
      if (!ready() && window.X3DLoaders) await window.X3DLoaders();
      if (!ready()) throw new Error('the glTF loader is not on the page (babylonjs.loaders, or window.X3DLoaders)');
      const i = url.lastIndexOf('/'), plain = !/^(blob|data):/.test(url);
      const ext = /\.gltf(\?|#|$)/i.test(url) ? '.gltf' : '.glb';
      return BABYLON.SceneLoader.LoadAssetContainerAsync(plain ? url.slice(0, i + 1) : '', plain ? url.slice(i + 1) : url, this.scene, undefined, ext);
    })();
    cache.set(url, p); p.catch(() => cache.delete(url));
    return p;
  };
  P.loadInline = async function (n, r) {
    if (r.dead || r.loaded || r.loading) return; const urls = n.f.url || []; if (!urls.length) return;
    if (r.chain.filter((x) => x.type === 'Inline').length > 8) { this.note('Inline ' + (n.def || '') + ': nested more than 8 deep, not loaded'); return; }
    if ((this.inlineLoads = (this.inlineLoads || 0) + 1) > 512) { this.note('Inline: more than 512 loads in one world, ' + (n.def || '') + ' not loaded'); return; }
    const world0 = this.world; r.loading = true; const my = ++r.gen, stale = () => r.dead || r.gen !== my || n.f.load === false || this.world !== world0, errs = [];
    try {
      for (const u of urls) {
        try {
          const url = this.resolve(u, n.base || this.baseUrl);
          if (r.chain.some((x) => x !== n && x.type === 'Inline' && x._inlineUrl === url)) throw new Error('the file includes itself');
          n._inlineUrl = url;
          if (GLTF.test(url) || GLTF.test(u)) {
            this._gltfPending = (this._gltfPending || 0) + 1;
            try {
              const c = await this.gltfContainer(url); if (stale()) return;
              r.gltf = c.instantiateModelsToScene((name) => name, false);
              for (const root of r.gltf.rootNodes) { root.parent = r.tn; for (const m of [root, ...root.getChildMeshes()]) { m.isPickable = false; if (m.getTotalVertices && m.getTotalVertices() > 0 && !m.isAnInstance) m.receiveShadows = true; } }
            } finally { this._gltfPending--; }
          } else {
            const res = await fetch(url); if (!res.ok) throw new Error(res.status + ' for ' + url);
            let bytes = new Uint8Array(await res.arrayBuffer()); if (bytes.length > 32e6) throw new Error('the file is larger than 32000000 bytes');
            if (bytes[0] === 0x1f && bytes[1] === 0x8b) {
              const rd = new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).body.getReader(), parts = []; let total = 0;
              for (;;) { const { done, value } = await rd.read(); if (done) break; total += value.length; if (total > 128e6) { rd.cancel(); throw new Error('the unzipped file is larger than 128000000 bytes'); } parts.push(value); }
              bytes = new Uint8Array(await new Blob(parts).arrayBuffer());
            }
            const text = new TextDecoder().decode(bytes); if (stale()) return;
            const sc = await X3DSAI.B.createX3DFromString(text, url); if (stale()) { this.releaseWorld(sc._world); return; }
            r.world = sc._world;
            const lights = (this.lightNodes || []).length;
            try { for (const root of r.world.children) r.kids.push(this.build(root, r.tn, r.chain)); } catch (e) { this.unloadInline(r, true); throw e; }
            if ((this.lightNodes || []).length !== lights) this.buildLights();
          }
          r.loaded = true; this.applyClip(); return;
        } catch (e) { errs.push(String((e && e.message) || e)); }
      }
      this.note('Inline ' + (n.def || '') + ' did not load: ' + errs.join(' | '));
    } finally { if (r.gen === my) r.loading = false; }
  };
  /* what the parse of an inline file added to the page is taken off again: its TimeSensors and its DEFs */
  P.releaseWorld = function (world) {
    if (!world) return; const set = new Set(world.nodes); this.timeSensors = (this.timeSensors || []).filter((t) => !set.has(t));
    const cur = X3DSAI.B.currentScene; if (cur && cur._world && cur._world !== world) for (const [k, v] of world.defs) if (cur._world.defs.get(k) === v) cur._world.defs.delete(k);
  };
  const dropContent = (body, r) => {
    for (const k of r.kids) body.disposeRec(k); r.kids = [];
    if (r.gltf) { for (const g of r.gltf.animationGroups) g.dispose(); for (const s of r.gltf.skeletons) s.dispose(); for (const root of r.gltf.rootNodes) root.dispose(false, false); r.gltf = null; }
    if (r.world) { body.releaseWorld(r.world); r.world = null; }
  };
  P.unloadInline = function (r, keepGen) { if (!keepGen) r.gen++; dropContent(this, r); r.loaded = false; r.loading = false; };
  const _disposeRec = P.disposeRec;
  P.disposeRec = function (k) {
    if (k && k.node && k.node.type === 'Inline') { k.dead = true; dropContent(this, k); if (this.inlines) this.inlines.delete(k); }
    return _disposeRec.call(this, k);
  };
  const _changed = P.changed;
  P.changed = function (node, field) {
    if (node.type !== 'Inline') return _changed.call(this, node, field);
    for (const r of this.inlines || []) {   // every use of the node (DEF and USE) answers
      if (r.node !== node || r.dead) continue;
      if (field === 'load') { if (node.f.load !== false) this.loadInline(node, r); else this.unloadInline(r); }
      else if (field === 'url') { this.unloadInline(r); if (node.f.load !== false) this.loadInline(node, r); }
      else if (field === 'visible') r.tn.setEnabled(node.f.visible !== false);
    }
    return undefined;
  };
  const _clearWorld = P.clearWorld;
  P.clearWorld = function () {
    for (const r of this.inlines || []) { r.dead = true; r.gen++; r.world = null; r.gltf = null; } this.inlines = new Set(); this.inlineLoads = 0;
    const out = _clearWorld.call(this);
    for (const p of (this._gltf || new Map()).values()) p.then((c) => c.dispose(), () => {}); this._gltf = new Map();
    return out;
  };
  const _frame = P.frame;
  P.frame = function () {
    if (this._gltfPending > 0 && !this.frameWaiters?.length) { const now = performance.now(); if (now - (this._gltfDrawn || 0) < 150) return undefined; this._gltfDrawn = now; }
    return _frame.call(this);
  };
}
