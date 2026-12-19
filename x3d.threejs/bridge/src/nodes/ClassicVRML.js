/* ClassicVRML for the reader: the X3D Classic VRML encoding (ISO/IEC 19776-2, .x3dv) and VRML97 (.wrl) rewritten as the equivalent X3D XML before R.parseX3D reads it.
   Renderer-neutral (no three.js call): it can move into the shared reader (x3d.webgpu/demo/src) for every body; it lives here until the Babylon thread takes it.
   Carried over: DEF / USE, ROUTE (also inside node bodies), PROTO with its interface and IS, EXTERNPROTO declarations (not loaded: the reader drops them, as for XML),
   Script and shader interface fields, IMPORT / EXPORT, PROFILE, COMPONENT, UNIT, META. Field types come from the reader's own tables (R.DEFS, so bridged nodes too),
   from PROTO interfaces and Script declarations; a field the tables do not know is read by the shape of its value. VRML97 renames: LOD.level and Switch.choice are
   children, Collision.collide is enabled, eventIn / eventOut / field / exposedField are inputOnly / outputOnly / initializeOnly / inputOutput.
   Every engine that takes a string through SAI createX3DFromString (the main file, Inline, the test pages) gets it, because the wrap is on R.parseX3D.
   A syntax error throws "ClassicVRML line N: ...". Same code as x3d.threejs src/bridge/vrml.ts (there with a unit and a browser test). Fixture ClassicVRML. */
{
  const ACCESS = {
    eventIn: "inputOnly",
    eventOut: "outputOnly",
    field: "initializeOnly",
    exposedField: "inputOutput",
    inputOnly: "inputOnly",
    outputOnly: "outputOnly",
    initializeOnly: "initializeOnly",
    inputOutput: "inputOutput"
  };
  const ARITY = {
    SFBool: 1,
    SFInt32: 1,
    SFFloat: 1,
    SFDouble: 1,
    SFTime: 1,
    SFString: 1,
    SFVec2f: 2,
    SFVec2d: 2,
    SFVec3f: 3,
    SFVec3d: 3,
    SFColor: 3,
    SFColorRGBA: 4,
    SFRotation: 4,
    SFVec4f: 4,
    SFVec4d: 4,
    SFMatrix3f: 9,
    SFMatrix3d: 9,
    SFMatrix4f: 16,
    SFMatrix4d: 16
  };
  const RENAME = {
    LOD: { level: "children" },
    Switch: { choice: "children" },
    Collision: { collide: "enabled" }
  };
  const STATEMENT = /* @__PURE__ */ new Set(["PROTO", "EXTERNPROTO", "ROUTE", "IMPORT", "EXPORT"]);
  function isClassicVrml(text) {
    return /^\uFEFF?\s*#(VRML V2\.0|X3D V\d)/.test(text);
  }
  const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/\n/g, "&#10;");
  const isNum = (v) => /^[+-]?(\d|\.\d)/.test(v) || /^0x[0-9a-f]+$/i.test(v) || /^[+-]?(inf|nan)$/i.test(v);
  function tokenize(src) {
    const out = [];
    let i = 0, line = 1;
    const n = src.length;
    while (i < n) {
      const c = src.charCodeAt(i);
      if (c === 10) {
        line++;
        i++;
        continue;
      }
      if (c <= 32 || c === 44 || c === 65279) {
        i++;
        continue;
      }
      if (c === 35) {
        while (i < n && src.charCodeAt(i) !== 10) i++;
        continue;
      }
      if (c === 123 || c === 125 || c === 91 || c === 93) {
        out.push({ t: "p", v: src[i], line });
        i++;
        continue;
      }
      if (c === 34) {
        let s = "", j2 = i + 1;
        const l0 = line;
        while (j2 < n && src.charCodeAt(j2) !== 34) {
          if (src.charCodeAt(j2) === 92 && j2 + 1 < n) {
            s += src[j2 + 1];
            j2 += 2;
            continue;
          }
          if (src.charCodeAt(j2) === 10) line++;
          s += src[j2++];
        }
        if (j2 >= n) throw new Error(`ClassicVRML: unterminated string from line ${l0}`);
        out.push({ t: "s", v: s, line: l0 });
        i = j2 + 1;
        continue;
      }
      let j = i;
      while (j < n) {
        const d = src.charCodeAt(j);
        if (d <= 32 || d === 44 || d === 123 || d === 125 || d === 91 || d === 93 || d === 34 || d === 35) break;
        j++;
      }
      out.push({ t: "w", v: src.slice(i, j), line });
      i = j;
    }
    return out;
  }
  class Reader {
    constructor(toks, cat) {
      this.toks = toks;
      this.cat = cat;
    }
    k = 0;
    protos = /* @__PURE__ */ new Map();
    defs = /* @__PURE__ */ new Map();
    peek(o = 0) {
      return this.toks[this.k + o];
    }
    next() {
      const t = this.toks[this.k++];
      if (!t) throw new Error("ClassicVRML: the file ends too early");
      return t;
    }
    fail(msg, t) {
      throw new Error(`ClassicVRML line ${(t || this.peek() || this.toks[this.toks.length - 1] || { line: 0 }).line}: ${msg}`);
    }
    expect(v) {
      const t = this.next();
      if (t.v !== v || t.t === "s") this.fail(`expected "${v}", found "${t.v}"`, t);
    }
    word() {
      const t = this.next();
      if (t.t !== "w") this.fail(`expected a name, found "${t.v}"`, t);
      return t.v;
    }
    read() {
      const head = [];
      let profile = "Full";
      while (this.peek() && this.peek().t === "w" && ["PROFILE", "COMPONENT", "UNIT", "META"].includes(this.peek().v)) {
        const w = this.word();
        if (w === "PROFILE") profile = this.word();
        else if (w === "COMPONENT") {
          const [name, level] = this.word().split(":");
          head.push(`<component name="${esc(name)}" level="${esc(level || "1")}"/>`);
        } else if (w === "UNIT") {
          const cat = this.word(), name = this.word(), f = this.word();
          head.push(`<unit category="${esc(cat)}" name="${esc(name)}" conversionFactor="${esc(f)}"/>`);
        } else {
          const a = this.next().v, b = this.next().v;
          head.push(`<meta name="${esc(a)}" content="${esc(b)}"/>`);
        }
      }
      const scope = { routes: [] };
      const body = [];
      while (this.peek()) body.push(this.statement(scope, "children"));
      return `<?xml version="1.0" encoding="UTF-8"?>
  <X3D profile="${esc(profile)}" version="4.0"><head>${head.join("")}<meta name="generator" content="x3d.threejs ClassicVRML reader"/></head>
  <Scene>${body.join("")}${scope.routes.join("")}</Scene></X3D>
  `;
    }
    // a statement where nodes may stand: PROTO, EXTERNPROTO, ROUTE, IMPORT, EXPORT or a node
    statement(scope, cf) {
      const t = this.peek();
      if (t.t === "w" && STATEMENT.has(t.v)) {
        this.k++;
        switch (t.v) {
          case "PROTO":
            return this.proto();
          case "EXTERNPROTO":
            return this.externProto();
          case "ROUTE":
            scope.routes.push(this.route());
            return "";
          case "IMPORT": {
            const [inl, exp] = this.dotted(this.word());
            let as = exp;
            if (this.peek()?.v === "AS") {
              this.k++;
              as = this.word();
            }
            return `<IMPORT inlineDEF="${esc(inl)}" importedDEF="${esc(exp)}" AS="${esc(as)}"/>`;
          }
          default: {
            const local = this.word();
            let as = local;
            if (this.peek()?.v === "AS") {
              this.k++;
              as = this.word();
            }
            return `<EXPORT localDEF="${esc(local)}" AS="${esc(as)}"/>`;
          }
        }
      }
      return this.node(cf, scope);
    }
    dotted(w) {
      const i = w.indexOf(".");
      if (i <= 0) this.fail(`expected Node.field, found "${w}"`);
      return [w.slice(0, i), w.slice(i + 1)];
    }
    route() {
      const [a, af] = this.dotted(this.word());
      this.expect("TO");
      const [b, bf] = this.dotted(this.word());
      return `<ROUTE fromNode="${esc(a)}" fromField="${esc(af)}" toNode="${esc(b)}" toField="${esc(bf)}"/>`;
    }
    interfaceDecls(withValues) {
      const decls = /* @__PURE__ */ new Map();
      let xml = "";
      this.expect("[");
      while (this.peek() && this.peek().v !== "]") {
        const a = this.word(), access = ACCESS[a];
        if (!access) this.fail(`expected an access type (field, exposedField, eventIn, eventOut...), found "${a}"`);
        const type = this.word(), name = this.word();
        decls.set(name, { type, access });
        xml += this.fieldXml(name, type, access, withValues && (access === "initializeOnly" || access === "inputOutput"), { routes: [] }).xml;
      }
      this.expect("]");
      return { xml, decls };
    }
    // <field> of a PROTO interface, a Script or a shader; with an initial value when the access type has one
    fieldXml(name, type, access, withValue, scope) {
      if (this.peek()?.v === "IS") {
        this.k++;
        const pf = this.word();
        return { xml: `<field name="${esc(name)}" type="${esc(type)}" accessType="${access}"/>`, is: `<connect nodeField="${esc(name)}" protoField="${esc(pf)}"/>` };
      }
      if (!withValue) return { xml: `<field name="${esc(name)}" type="${esc(type)}" accessType="${access}"/>` };
      if (type === "SFNode" || type === "MFNode") {
        const nodes = this.nodeValue(type, null, scope);
        return { xml: `<field name="${esc(name)}" type="${esc(type)}" accessType="${access}">${nodes}</field>` };
      }
      const v = this.scalar(type);
      return { xml: `<field name="${esc(name)}" type="${esc(type)}" accessType="${access}" value="${esc(v)}"/>` };
    }
    proto() {
      const name = this.word();
      const { xml, decls } = this.interfaceDecls(true);
      this.protos.set(name, decls);
      this.expect("{");
      const scope = { routes: [] };
      const body = [];
      while (this.peek() && this.peek().v !== "}") body.push(this.statement(scope, "children"));
      this.expect("}");
      return `<ProtoDeclare name="${esc(name)}"><ProtoInterface>${xml}</ProtoInterface><ProtoBody>${body.join("")}${scope.routes.join("")}</ProtoBody></ProtoDeclare>`;
    }
    externProto() {
      const name = this.word();
      const { xml, decls } = this.interfaceDecls(false);
      this.protos.set(name, decls);
      const urls = this.mfStrings();
      return `<ExternProtoDeclare name="${esc(name)}" url="${esc(urls)}">${xml}</ExternProtoDeclare>`;
    }
    mfStrings() {
      const list = [];
      if (this.peek()?.v === "[") {
        this.k++;
        while (this.peek() && this.peek().v !== "]") list.push(this.next().v);
        this.expect("]");
      } else list.push(this.next().v);
      return list.map((s) => '"' + s.replace(/\\/g, "\\\\").replace(/"/g, '\\"') + '"').join(" ");
    }
    fieldType(nodeType, field, local) {
      if (local?.has(field)) return local.get(field).type;
      const p = this.protos.get(nodeType);
      if (p) {
        const d2 = p.get(field) || p.get(field.replace(/^set_/, "")) || p.get(field.replace(/_changed$/, ""));
        return d2?.type;
      }
      const fs = this.cat.nodes[nodeType]?.fields;
      if (!fs) return void 0;
      const d = fs[field] || fs[field.replace(/^set_/, "")] || fs[field.replace(/_changed$/, "")];
      return d?.[0];
    }
    isNodeStart(o = 0) {
      const t = this.peek(o);
      if (!t || t.t !== "w") return false;
      if (t.v === "DEF" || t.v === "USE" || t.v === "NULL") return true;
      return this.peek(o + 1)?.v === "{" && /^[A-Za-z_]/.test(t.v);
    }
    // SFNode / MFNode value: one node, NULL, or a [ list ]
    nodeValue(type, field, scope) {
      const cf = field || "children";
      if (this.peek()?.v === "[") {
        this.k++;
        let s = "";
        while (this.peek() && this.peek().v !== "]") s += this.statement(scope, cf);
        this.expect("]");
        return s;
      }
      if (type === "SFNode" || this.isNodeStart()) return this.node(cf, scope);
      return "";
    }
    // the text of a non-node value, as the XML encoding writes it
    scalar(type) {
      const toks = [];
      if (this.peek()?.v === "[") {
        this.k++;
        while (this.peek() && this.peek().v !== "]") toks.push(this.next());
        this.expect("]");
      } else {
        const sf = type ? type.replace(/^MF/, "SF") : void 0;
        let need = sf ? ARITY[sf] : void 0;
        if (sf === "SFImage") {
          const w = this.next(), h = this.next(), c = this.next();
          toks.push(w, h, c);
          need = (parseInt(w.v, 10) || 0) * (parseInt(h.v, 10) || 0);
        }
        if (need !== void 0) for (let i = 0; i < need && this.peek(); i++) toks.push(this.next());
        else {
          while (this.peek()) {
            const t = this.peek();
            if (t.t === "p") break;
            if (t.t === "w" && !isNum(t.v) && t.v !== "TRUE" && t.v !== "FALSE") break;
            toks.push(this.next());
          }
        }
      }
      const strings = toks.some((t) => t.t === "s");
      if (type === "SFString" || !type && strings && toks.length === 1) return toks.map((t) => t.v).join(" ");
      if (type === "MFString" || strings) return toks.map((t) => '"' + t.v.replace(/\\/g, "\\\\").replace(/"/g, '\\"') + '"').join(" ");
      return toks.map((t) => t.v === "TRUE" ? "true" : t.v === "FALSE" ? "false" : t.v).join(" ");
    }
    node(cf, scope) {
      let t = this.next();
      let def = null;
      if (t.v === "NULL") return "";
      if (t.v === "USE") {
        const name = this.word(), d2 = this.defs.get(name);
        if (!d2) this.fail(`USE ${name} before its DEF`, t);
        const cfa2 = this.cfAttr(d2.tag === "ProtoInstance" ? d2.proto : d2.tag, cf, d2.tag === "ProtoInstance");
        return d2.tag === "ProtoInstance" ? `<ProtoInstance name="${esc(d2.proto)}" USE="${esc(name)}"${cfa2}/>` : `<${d2.tag} USE="${esc(name)}"${cfa2}/>`;
      }
      if (t.v === "DEF") {
        def = this.word();
        t = this.next();
      }
      if (t.t !== "w") this.fail(`expected a node type, found "${t.v}"`, t);
      const type = t.v;
      const isProto = this.protos.has(type);
      if (!isProto && !this.cat.nodes[type]) this.fail(`unknown node type "${type}" (no PROTO of that name)`, t);
      if (def) this.defs.set(def, isProto ? { tag: "ProtoInstance", proto: type } : { tag: type });
      this.expect("{");
      const attrs = [], kids = [], iface = [], connects = [], local = /* @__PURE__ */ new Map();
      const renames = RENAME[type] || {};
      while (this.peek() && this.peek().v !== "}") {
        const p = this.peek();
        if (p.t === "w" && STATEMENT.has(p.v)) {
          const s = this.statement(scope, "children");
          if (s) kids.push(s);
          continue;
        }
        const w = this.word();
        if (ACCESS[w] && !isProto && this.peek().t === "w" && /^[SM]F[A-Z]/.test(this.peek().v) && this.peek(1)?.t === "w") {
          const ftype2 = this.word(), name = this.word(), access = ACCESS[w];
          local.set(name, { type: ftype2, access });
          const r = this.fieldXml(name, ftype2, access, access === "initializeOnly" || access === "inputOutput", scope);
          iface.push(r.xml);
          if (r.is) connects.push(r.is);
          continue;
        }
        const field = renames[w] || w;
        if (this.peek()?.v === "IS") {
          this.k++;
          connects.push(`<connect nodeField="${esc(field)}" protoField="${esc(this.word())}"/>`);
          continue;
        }
        const ftype = this.fieldType(type, field, local) || (this.isNodeStart() || this.peek()?.v === "[" && this.isNodeStart(1) ? "MFNode" : void 0);
        if (ftype === "SFNode" || ftype === "MFNode") {
          const v2 = this.nodeValue(ftype, field, scope);
          if (isProto) kids.push(`<fieldValue name="${esc(field)}">${v2}</fieldValue>`);
          else kids.push(v2);
          continue;
        }
        const v = this.scalar(ftype);
        if (isProto) kids.push(`<fieldValue name="${esc(field)}" value="${esc(v)}"/>`);
        else attrs.push(`${field}="${esc(v)}"`);
      }
      this.expect("}");
      const d = def ? ` DEF="${esc(def)}"` : "";
      const cfa = this.cfAttr(type, cf, isProto);
      const is = connects.length ? `<IS>${connects.join("")}</IS>` : "";
      if (isProto) return `<ProtoInstance name="${esc(type)}"${d}${cfa}>${is}${kids.join("")}</ProtoInstance>`;
      const a = attrs.length ? " " + attrs.join(" ") : "";
      return `<${type}${d}${a}${cfa}>${is}${iface.join("")}${kids.join("")}</${type}>`;
    }
    cfAttr(type, cf, proto) {
      const dflt = proto ? "children" : this.cat.nodes[type]?.cf || "children";
      return cf === dflt ? "" : ` containerField="${esc(cf)}"`;
    }
  }
  function classicVrmlToXml(text, cat) {
    return new Reader(tokenize(text), cat).read();
  }
  const catalogue = () => {
    const nodes = {};
    for (const [t, fs] of Object.entries(R.DEFS)) nodes[t] = { cf: (R.CONTAINER && R.CONTAINER[t]) || 'children', fields: fs };
    return { nodes };
  };
  const parse0 = R.parseX3D;
  R.parseX3D = function (text) { return parse0(typeof text === 'string' && isClassicVrml(text) ? classicVrmlToXml(text, catalogue()) : text); };
  R.classicVrmlToXml = (text) => classicVrmlToXml(text, catalogue());
}
