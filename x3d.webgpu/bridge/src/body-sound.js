/* Sound (Sound level 1) for the Babylon body: the port of x3d.threejs/bridge/src/nodes/Sound.js, which reads X_ITE 16.6.0. Same graph (in -> splitter -> four gains -> merger -> out, or one
   stereo gain with spatialize FALSE), same two ellipsoids for the loudness and the same pan law; only the matrices differ (Babylon multiplies row vectors, so products read left to right).
   The clip itself is src/nodes/AudioClip.js. */
{
  const BR = R.bridge, k = BR.snd.clamp, B3 = () => BABYLON.Vector3, V3 = (a) => new (B3())(a[0], a[1], a[2]);
  BR.node('Sound', {
    extend: { Sound: { enabled: ['SFBool', IO, true], description: ['SFString', IO, ''], children: ['MFNode', IO, []] } },
    init: BR.snd.init, receive: BR.snd.receive,
    build(body, n, parent) { BR.snd.space.anchor(body, n, parent); return null; },
  });
  /* the rotation that takes +Z to direction d */
  const aim = (d) => { const q = new BABYLON.Quaternion(); if (d.lengthSquared() > 0) BABYLON.Quaternion.FromUnitVectorsToRef(new (B3())(0, 0, 1), d.normalize(), q); return q; };
  const S0 = (BR.snd.types.Sound = {
    own: true,
    make(c, n) {
      const g = (v) => { const x = c.createGain(); x.gain.value = v; return x; };
      const S = (n._snd = { stereo: g(0), split: c.createChannelSplitter(2), fl: g(0), fr: g(0), bl: g(0), br: g(0), merge: c.createChannelMerger(2), gain: 0, pan: 0.5, rot: 0 });
      S.split.connect(S.fl, 0); S.split.connect(S.fr, 1); S.split.connect(S.br, 0); S.split.connect(S.bl, 1);
      S.fl.connect(S.merge, 0, 0); S.fr.connect(S.merge, 0, 1); S.bl.connect(S.merge, 0, 0); S.br.connect(S.merge, 0, 1);
      return S.merge;
    },
    apply(n) {
      const au = n._au, f = n.f, S = n._snd, off = (a, b) => { try { a.disconnect(b); } catch (e) { /* it was not connected */ } }; if (!au || !S) return;
      if (!au._set) { au._set = true; au.in.channelCount = 2; au.in.channelCountMode = 'explicit'; au.in.channelInterpretation = 'speakers'; S.stereo.connect(au.out); S.merge.connect(au.out); }
      au.in.gain.value = k(f.intensity, 0, 1);
      off(au.in, S.split); off(au.in, S.stereo); au.in.connect(f.spatialize === false ? S.stereo : S.split);
      const on = f.enabled !== false; au.out.gain.value = on ? 1 : 0; off(au.out, au.c.destination); if (on) au.out.connect(au.c.destination);
      S0.source(n);
    },
    source(n) {
      const au = n._au, s = n.f.source && n.f.source._au ? n.f.source : null; if (!au || au._srcN === s) return;
      if (au._srcN && au._srcN._au) { try { au._srcN._au.out.disconnect(au.in); } catch (e) { /* it was not connected */ } }
      au._srcN = s; if (s) s._au.out.connect(au.in);
    },
    ellipsoid(M, f, back, front) {
      const loc = V3(f.location), at = (v, m) => B3().TransformCoordinates(v, m);
      if (back === 0 || front === 0) return { distance: 1, p: at(loc, M) };
      const a = (back + front) / 2, e = a - back, b = Math.sqrt(a * a - e * e), Mx = BABYLON.Matrix;
      const R4 = new Mx(); aim(V3(f.direction)).toRotationMatrix(R4);
      const sm = Mx.Scaling(b, b, a).multiply(Mx.Translation(0, 0, e)).multiply(R4).multiply(Mx.Translation(loc.x, loc.y, loc.z)).multiply(M);
      const inv = sm.clone().invert(), viewer = at(B3().Zero(), inv), nrm = new (B3())(0, 0, -e / a).subtract(viewer).normalize();
      const bq = 2 * B3().Dot(viewer, nrm), core = bq * bq - 4 * (viewer.lengthSquared() - 1), t = core >= 0 ? Math.min((-bq + Math.sqrt(core)) / 2, (-bq - Math.sqrt(core)) / 2) : 0;
      return { distance: viewer.length(), p: at(viewer.add(nrm.scale(t)), sm) };
    },
    pan(M, f) {
      if (f.spatialize === false) return { pan: 0.5, rotation: 0 };
      const d = V3(f.direction), ok = d.lengthSquared() > 0; if (ok) d.normalize();
      let x;
      if (ok && Math.abs(d.y) < 1) x = B3().Cross(B3().Up(), d).normalize();
      else { const R4 = new BABYLON.Matrix(); aim(d.clone()).toRotationMatrix(R4); x = B3().TransformNormal(new (B3())(1, 0, 0), R4); }
      const L = B3().TransformCoordinates(V3(f.location), M).normalize(); x = B3().TransformNormal(x, M).normalize();
      return { pan: 1 - Math.acos(k(L.x, -1, 1)) / Math.PI, rotation: Math.acos(k(x.x, -1, 1)) / Math.PI };
    },
    place(n) {
      const S = n._snd, f = n.f, a = n._anchor, cam = R.bridge.body && R.bridge.body.scene.activeCamera; if (!S || !a || !cam) return; S0.source(n);
      const M = a.computeWorldMatrix(true).multiply(cam.getViewMatrix());
      const max = S0.ellipsoid(M, f, Math.max(f.maxBack, 0), Math.max(f.maxFront, 0)); let g = 0, pan = 0.5, rot = 0;
      if (max.distance < 1) {
        const min = S0.ellipsoid(M, f, Math.max(f.minBack, 0), Math.max(f.minFront, 0)), pr = S0.pan(M, f); pan = pr.pan; rot = pr.rotation;
        g = min.distance < 1 ? 1 : Math.min(max.p.length() / B3().Distance(max.p, min.p), 1);
      }
      const pl = 1 - pan * pan, pr = 1 - (1 - pan) * (1 - pan);
      S.stereo.gain.value = g; S.fl.gain.value = g * (1 - rot) * pl; S.fr.gain.value = g * (1 - rot) * pr; S.bl.gain.value = g * rot * pl; S.br.gain.value = g * rot * pr;
      S.gain = g; S.pan = pan; S.rot = rot;
    },
  });
}
