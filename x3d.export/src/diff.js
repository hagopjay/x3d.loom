/* x3d.export structural diff of two X3D files (browser DOMParser, or xmldom in Node): elements in document order,
   paired by position; attributes compared as text, numbers with |a-b| <= abs + rel*|a| (the add-on's fixed_point
   tolerances: 1e-4 and 1e-4). head/meta are ignored (they hold generator and loss lines). Returns the differences. */
(function (G) {
  function diff(a, b, opts = {}) {
    const P = opts.DOMParser || G.DOMParser, ABS = opts.abs ?? 1e-4, REL = opts.rel ?? 1e-4, out = [];
    const els = (x) => { const d = new P().parseFromString(x, 'application/xml'), sc = d.getElementsByTagName('Scene')[0]; const r = []; const walk = (e) => { for (const c of Array.from(e.childNodes)) if (c.nodeType === 1) { r.push(c); walk(c); } }; if (sc) walk(sc); return r; };
    const A = els(a), B = els(b), num = /^[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?$/;
    if (A.length !== B.length) out.push('element count ' + A.length + ' vs ' + B.length);
    for (let i = 0; i < Math.min(A.length, B.length); i++) {
      const x = A[i], y = B[i], where = '#' + i + ' <' + x.nodeName + '>';
      if (x.nodeName !== y.nodeName) { out.push(where + ' is <' + y.nodeName + '>'); continue; }
      const names = new Set([...Array.from(x.attributes).map((t) => t.name), ...Array.from(y.attributes).map((t) => t.name)]);
      for (const n of names) {
        const u = x.getAttribute(n), v = y.getAttribute(n); if (u === v) continue;
        if (u === null || v === null) { out.push(where + ' ' + n + ': ' + (u === null ? 'added' : 'dropped')); continue; }
        const tu = u.trim().split(/[\s,]+/), tv = v.trim().split(/[\s,]+/);
        if (tu.length !== tv.length) { out.push(where + ' ' + n + ': ' + tu.length + ' vs ' + tv.length + ' values'); continue; }
        let bad = 0, worst = 0; for (let k = 0; k < tu.length; k++) { if (num.test(tu[k]) && num.test(tv[k])) { const p = +tu[k], q = +tv[k], e = Math.abs(p - q); if (e > ABS + REL * Math.abs(p)) { bad++; worst = Math.max(worst, e); } } else if (tu[k] !== tv[k]) bad++; }
        if (bad) out.push(where + ' ' + n + ': ' + bad + ' of ' + tu.length + ' differ' + (worst ? ' (max ' + worst.toPrecision(3) + ')' : ''));
      }
    }
    return out;
  }
  const API = { diff };
  if (typeof module !== 'undefined' && module.exports) module.exports = API; else G.X3DDiff = API;
})(typeof window !== 'undefined' ? window : globalThis);
