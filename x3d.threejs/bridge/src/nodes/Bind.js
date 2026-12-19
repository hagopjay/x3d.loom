/* Bind stacks for the three.js bridge (19775-1 7.2.2): NavigationInfo here, the Viewpoint family in Body.bindViewpoint.
   Background, TextureBackground and Fog keep the shared stack of the Babylon bridge (BR.bg). The reader drops set_bind on every bindable but Viewpoint
   ("other bindables keep the first one"), so NavigationInfo is registered as a bridge spec (no defs: the reader's field table stays) that takes set_bind:
     the first NavigationInfo of a world is bound at load; set_bind TRUE moves a node to the top, the old top sends isBound FALSE, the node bindTime and isBound TRUE;
     set_bind FALSE takes the node out; when it was on top it sends isBound FALSE and the one under it is bound again (isBound TRUE, bindTime).
   A node already on top that gets TRUE again does nothing; a node not in the stack that gets FALSE does nothing.
   X_ITE 16.6.0 ignores set_bind FALSE on a node that is in the stack but not on top (BindableStack.update pops only the top); 19775-1 7.2.2 rule 6 removes it.
   The bridge follows the specification (fixture ViewpointBindStack, xiteDisagrees). BR.boundNav(world) is the bound NavigationInfo, or null. */
{
  const BR = R.bridge;
  const now = () => (events.ts > 1e9 ? events.ts : Date.now() / 1000);
  BR.bindSend = (n, on) => {   // isBound (and bindTime on TRUE) as events, and the body hears about it
    n.f.isBound = on; events.emit(n, 'isBound', on);
    if (on) { n.f.bindTime = now(); events.emit(n, 'bindTime', n.f.bindTime); }
  };
  const navStack = (w) => {
    if (!w.navStack) { w.navStack = []; const first = w.nodes.find((n) => n.type === 'NavigationInfo'); if (first) { w.navStack.push(first); first.f.isBound = true; first.f.bindTime = now(); } }
    return w.navStack;
  };
  BR.boundNav = (w) => { if (!w) return null; const st = navStack(w); return st.length ? st[st.length - 1] : null; };
  BR.bindNav = (n, on) => {
    const w = n._w; if (!w) return;
    const st = navStack(w), top = st[st.length - 1], i = st.indexOf(n);
    if (on) { if (top === n) return; if (i >= 0) st.splice(i, 1); st.push(n); if (top) BR.bindSend(top, false); BR.bindSend(n, true); }
    else { if (i < 0) return; st.splice(i, 1); if (top !== n) return; BR.bindSend(n, false); const next = st[st.length - 1]; if (next) BR.bindSend(next, true); }
    if (BR.body && BR.body.world === w && BR.body.applyNavigation) BR.body.applyNavigation();
  };
  if (!BR.specs.has('NavigationInfo')) BR.specs.set('NavigationInfo', {
    init(n, w) { n._w = w; navStack(w); },
    receive(n, field, v) { if (field !== 'set_bind') return false; BR.bindNav(n, !!v); return true; },
  });
}
