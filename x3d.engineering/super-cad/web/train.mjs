// monsterTruck in WebAssembly, and the X3D scene that shows what it builds. Used by the page and by the tests in Node.
export const PARTS = ["sun", "planet", "ring", "carrier"];
export const COLOURS = { sun: "0.86 0.2 0.1", planet: "0.86 0.88 0.9", ring: "0.16 0.18 0.22", carrier: "0.12 0.4 0.62" };

export async function kernel(bytes) {
  const module = await WebAssembly.compile(bytes), imports = {};
  // the mesher asks for a clock, the way Rust libraries ask a browser for one: "the global thing, please", then "its
  // performance", then "now". The numbers handed over are only tickets. Anything else asked for stops loudly
  const tickets = { static_accessor: () => 1, performance: () => 2, now: () => performance.now(), is_undefined: () => 0, drop_ref: () => {}, clone_ref: n => n, statics_end: () => 1024 };
  for (const { module: m, name } of WebAssembly.Module.imports(module)) {
    const known = Object.keys(tickets).find(k => name.includes(k));
    (imports[m] ??= {})[name] = known ? tickets[known] : () => { throw new Error(`the kernel asked the page for ${name}`); };
  }
  const instance = await WebAssembly.instantiate(module, imports);
  const x = instance.exports;
  const answer = ok => {
    const text = new TextDecoder().decode(new Uint8Array(x.memory.buffer, x.out_at(), x.out_len()));
    if (!ok) throw new Error(text);
    return text;
  };
  return {
    /** One part of the train as a CADPart, or as a STEP file. */
    part: (t, name, step = false) => answer(x.train(PARTS.indexOf(name), step, t.module, t.sun, t.planet, t.planets, t.thin, t.width)),
    /** Read exact X3D back and measure it. */
    weigh(text, tol) {
      const b = new TextEncoder().encode(text), at = x.room(b.length);
      new Uint8Array(x.memory.buffer, at, b.length).set(b);
      try { return JSON.parse(answer(x.weigh(at, b.length, tol))); } finally { x.drop_room(at, b.length); }
    },
  };
}

export const ringTeeth = t => t.sun + 2 * t.planet;
export const ratio = t => 1 + ringTeeth(t) / t.sun;
export const arm = t => t.module * (t.sun + t.planet) / 2;
export const outer = t => t.module * (ringTeeth(t) / 2 + 3.75);

/** Why these numbers cannot be a gear train, or null. The kernel asks the same questions; this only words them sooner. */
export function refusal(t) {
  if ((t.sun + ringTeeth(t)) % t.planets) return "planets cannot sit at equal angles";
  if (2 * arm(t) * Math.sin(Math.PI / t.planets) < t.module * (t.planet + 2) + 0.5) return "planets would touch";
  return null;
}

/** Where every gear is when the sun has turned by `turn` radians. Planet angles are seen from the carrier. */
export function pose(t, turn) {
  const c = turn / ratio(t), planets = [];
  for (let k = 0; k < t.planets; k++) {
    const p = 2 * Math.PI * k / t.planets;
    const rest = p + Math.PI - 2 * Math.PI / t.planet * (0.5 - p * t.sun / (2 * Math.PI));
    planets.push([p, rest - (turn - c) * t.sun / t.planet]);
  }
  return { carrier: c, planets };
}

export function ringRest(t) {
  const spin = pose(t, 0).planets[0][1], mod = v => v - Math.floor(v);
  return -mod(-spin * t.planet / (2 * Math.PI)) * 2 * Math.PI / ringTeeth(t);
}

const HEAD = `<?xml version='1.0' encoding='UTF-8'?>
<!DOCTYPE X3D PUBLIC "ISO//Web3D//DTD X3D 4.0//EN" "https://www.web3d.org/specifications/x3d-4.0.dtd">
<X3D profile='Immersive' version='4.0' xmlns:xsd='http://www.w3.org/2001/XMLSchema-instance' xsd:noNamespaceSchemaLocation='https://www.web3d.org/specifications/x3d-4.0.xsd'>
<head>
<component name='CADGeometry' level='2'/>
<component name='NURBS' level='4'/>
<component name='Shape' level='4'/>
<meta name='title' content='PlanetaryGears'/>
<meta name='generator' content='super-cad, monsterTruck 0.4.3 in WebAssembly'/>
</head>
`;

/** One colour for every face of a part: defined on the first face, used by the rest. */
function painted(part, name) {
  let first = true;
  return part.replaceAll("<Shape containerField='shape'>\n", s => {
    const look = first ? `<Appearance DEF='Look_${name}'><PhysicalMaterial DEF='Paint_${name}' baseColor='${COLOURS[name]}' metallic='0.1' roughness='0.42'/></Appearance>` : `<Appearance USE='Look_${name}'/>`;
    first = false;
    return `${s}   ${look}\n`;
  });
}

/** The whole train as one X3D document: four exact parts, placed, moving, in millimetres under one Transform. */
export function scene(t, parts, { seconds = 9, sky = "1 0.8 0.2" } = {}) {
  const span = 2 * Math.PI / t.planets * ratio(t);          // after this much sun turn every tooth is where another one was
  const steps = 4 * Math.ceil(span / Math.PI) + 1;
  const keys = Array.from({ length: steps }, (_, i) => i / (steps - 1));
  const turn = angle => keys.map(k => `0 0 1 ${angle(k * span)}`).join(" ");
  const R = outer(t), far = R * 3.35;
  const mover = (name, angle) => `<OrientationInterpolator DEF='${name}Path' key='${keys.join(" ")}' keyValue='${turn(angle)}'/>
<ROUTE fromNode='Clock' fromField='fraction_changed' toNode='${name}Path' toField='set_fraction'/>
<ROUTE fromNode='${name}Path' fromField='value_changed' toNode='${name}Turn' toField='set_rotation'/>\n`;
  const at0 = pose(t, 0);
  const planets = at0.planets.map(([p, spin], k) => `<Transform DEF='Planet${k}Turn' translation='${arm(t) * Math.cos(p)} ${arm(t) * Math.sin(p)} 0' rotation='0 0 1 ${spin}'>
${k ? "<CADPart USE='planet'/>" : painted(parts.planet, "planet")}
</Transform>`).join("\n");
  return `${HEAD}<Scene>
<WorldInfo title='PlanetaryGears' info='"sun ${t.sun} teeth, ${t.planets} planets of ${t.planet}, ring ${ringTeeth(t)}, module ${t.module} mm, ratio ${ratio(t).toFixed(4)}" "lengths in millimetres under the Millimetres transform"'/>
<Background DEF='Sky' skyColor='${sky}'/>
<NavigationInfo DEF='Walk' type='"EXAMINE" "ANY"' headlight='false'/>
<Viewpoint DEF='View' description='Gear train' position='${-0.0003 * far} ${-0.0005 * far} ${0.00081 * far}' orientation='${look([-0.3, -0.5, 0.81])}' centerOfRotation='0 0 0' fieldOfView='0.72' nearDistance='0.001' farDistance='10'/>
<DirectionalLight direction='0.3 -0.35 -0.9' intensity='2.4' global='true'/>
<DirectionalLight direction='-0.8 0.5 -0.35' intensity='1.1' global='true'/>
<DirectionalLight direction='0.6 0.8 -0.2' intensity='0.7' global='true'/>
<Transform DEF='Millimetres' scale='0.001 0.001 0.001'>
<CADAssembly DEF='GearTrain' name='GearTrain'>
<Transform DEF='RingPlace' rotation='0 0 1 ${ringRest(t)}'>
${painted(parts.ring, "ring")}</Transform>
<Transform DEF='SunLift'><Transform DEF='SunTurn'>
${painted(parts.sun, "sun")}</Transform></Transform>
<Transform DEF='CarrierTurn'>
<Transform DEF='CarrierLift'>
${painted(parts.carrier, "carrier")}</Transform>
<Transform DEF='PlanetLift'>
${planets}
</Transform>
</Transform>
</CADAssembly>
</Transform>
<TimeSensor DEF='Clock' cycleInterval='${seconds}' loop='true'/>
${mover("Sun", a => a)}${mover("Carrier", a => pose(t, a).carrier)}${at0.planets.map((_, k) => mover(`Planet${k}`, a => pose(t, a).planets[k][1])).join("")}</Scene>
</X3D>
`;
}

/** Turn a camera that sits at `d` so that it looks at the middle with y as near to up as it can be. */
function look(d) {
  const n = v => { const l = Math.hypot(...v); return v.map(x => x / l); }, X = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const z = n(d), x = n(X([0, 1, 0], z)), y = X(z, x);
  const w = Math.acos((x[0] + y[1] + z[2] - 1) / 2);
  return [...n([y[2] - z[1], z[0] - x[2], x[1] - y[0]]), w].join(" ");
}
