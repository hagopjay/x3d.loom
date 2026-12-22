/* AudioClip (Sound level 1), shared by the Babylon and the three.js bodies: it has no engine code. Who places it in space is the body's Sound node
   (x3d.threejs/bridge/src/nodes/Sound.js, x3d.webgpu/bridge/src/body-sound.js). */
{
  const BR = R.bridge;
  /* AudioClip: the first url that decodes is held as an AudioBuffer and played by a buffer source from startTime to stopTime (the clock is BR.td, the one the other sound sources use), again
     and again with loop, at pitch times the recorded speed; duration_changed is the length in seconds (-1 until it is known). gain is the source's level (X3D 4.0). */
  BR.node('AudioClip', {
    extend: { AudioClip: { enabled: ['SFBool', IO, true], gain: ['SFFloat', IO, 1], pauseTime: ['SFTime', IO, 0], resumeTime: ['SFTime', IO, 0], isPaused: ['SFBool', OUT, false], elapsedTime: ['SFTime', OUT, 0],
                           duration_changed: ['SFTime', OUT, -1], load: ['SFBool', IO, true] } },
    init: BR.snd.init, receive: BR.snd.receive,
    tick(n, now) {
      let what = BR.td.tick(n, now); const au = n._au, C = BR.clip; if (!au) return; const st = BR.td.state(n);
      if (!what && BR.clip.autostart(n, st)) { st.auto = true; st.t0 = now; st.pausedAcc = 0; BR.fire(n, 'isActive', true); BR.fire(n, 'elapsedTime', 0); what = 'start'; }
      if (what === 'start') { st.pos = 0; C.play(n, 0); } else if (what === 'pause') { st.pos = C.pos(n); C.halt(n); } else if (what === 'resume') C.play(n, st.pos || 0); else if (what === 'stop') C.halt(n);
      else if (n.f.isActive && n._ended) { n._ended = false; BR.td.end(n, now); C.halt(n); }
    },
  });
  BR.clip = {
    /* 19775-1 8.2: a looping clip whose startTime and stopTime are left at 0 is active from the moment the world loads, once. BR.td only starts on a startTime above 0. */
    autostart: (n, st) => { const f = n.f; return !f.isActive && !st.auto && f.enabled !== false && !!f.loop && f.startTime <= 0 && f.stopTime <= 0 && !!(f.url && f.url.length); },
    async load(n) {
      const au = n._au, urls = (n.f.url || []).slice(), key = JSON.stringify(urls); if (!au || au._url === key) return; au._url = key; let b = null;
      for (const u of urls) { try { const r = await fetch(BR.resolveUrl(u)); b = await au.c.decodeAudioData(await r.arrayBuffer()); break; } catch (e) { /* the next url */ } }
      if (au._url !== key) return;   // the url changed while this one was loading
      au.buf = b; BR.fire(n, 'duration_changed', b ? b.duration : -1); if (b && n.f.isActive && !au.src) BR.clip.play(n, 0);
    },
    play(n, at) {
      const au = n._au, f = n.f; if (!au) return; BR.clip.halt(n); if (!au.buf) return;
      const s = au.c.createBufferSource(), rate = f.pitch > 0 ? f.pitch : 1; s.buffer = au.buf; s.loop = !!f.loop; s.playbackRate.value = rate; s.connect(au.out);
      s.onended = () => { if (au.src === s) { au.src = null; n._ended = true; } };
      au.t0 = au.c.currentTime - at / rate; au.src = s; s.start(0, at % au.buf.duration);
    },
    halt(n) { const au = n._au; if (au && au.src) { const s = au.src; au.src = null; s.onended = null; try { s.stop(); s.disconnect(); } catch (e) { /* not started */ } } },
    pos: (n) => { const au = n._au; return au && au.src ? (au.c.currentTime - au.t0) * (n.f.pitch > 0 ? n.f.pitch : 1) : 0; },
  };
  BR.snd.types.AudioClip = {
    source: true,
    apply(n) { const au = n._au, f = n.f; if (!au) return; au.out.gain.value = f.gain; if (f.load !== false) BR.clip.load(n); if (au.src) { au.src.playbackRate.value = f.pitch > 0 ? f.pitch : 1; au.src.loop = !!f.loop; } },
  };
}
