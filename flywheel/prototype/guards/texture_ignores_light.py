#!/usr/bin/env python3
"""Guard: a textured surface with no Material in a scene that sets its own lights. It is legal X3D, but without a Material
the surface is unlit: it shows at full brightness however dark the scene is.

    python3 guards/texture_ignores_light.py <repo, folder or scene.x3d> [--json]

Paid for by: blind court 5, set s, scene 16. Patterned water glowed at night and no file checker said anything.
Code: UNLIT_TEXTURE. Fires only when the headlight is off and the scene has a light, so its author meant the light to matter.
Exit 0 clean, 1 findings, 2 the guard could not run. Reads files only.
"""
import json, sys
import xml.etree.ElementTree as ET
from pathlib import Path
SKIP = {".git", "node_modules", "vendor", ".venv", "venv"}
TEX = {"ImageTexture", "PixelTexture", "MovieTexture", "MultiTexture"}; MAT = {"Material", "PhysicalMaterial", "UnlitMaterial", "TwoSidedMaterial"}
LIGHT = {"DirectionalLight", "PointLight", "SpotLight"}
name = lambda e: e.tag.rsplit("}", 1)[-1] if isinstance(e.tag, str) else ""

def scan(path):
    try: root = ET.parse(path).getroot()
    except (ET.ParseError, OSError, UnicodeDecodeError, ValueError): return None
    al = list(root.iter()); nav = [e for e in al if name(e) == "NavigationInfo" and "USE" not in e.attrib]
    if not any(name(e) in LIGHT and e.get("on", "true") != "false" for e in al) or not nav or nav[0].get("headlight", "true") != "false": return []
    out = []
    for a in al:
        if name(a) != "Appearance" or "USE" in a.attrib: continue
        kids = [name(k) for k in a]
        if TEX & set(kids) and not MAT & set(kids) and not any("Shader" in k or k in ("ProtoInstance", "IS") for k in kids):
            out.append(f"{'Appearance ' + a.get('DEF') if a.get('DEF') else 'an Appearance'} has {next(k for k in kids if k in TEX)} and no Material")
    return out

def main(argv):
    a = [x for x in argv if x != "--json"]
    if len(a) != 1 or not Path(a[0]).exists(): print(__doc__); return 2
    top = Path(a[0]); files = [top] if top.is_file() else sorted(f for f in top.rglob("*.x3d") if not SKIP & set(f.relative_to(top).parts))
    finds, read, bad = [], 0, 0
    for f in files:
        r = scan(f)
        if r is None: bad += 1; continue
        read += 1; finds += [dict(code="UNLIT_TEXTURE", file=str(f.relative_to(top)) if f != top else f.name, text=x, way_out="add a Material, or an UnlitMaterial if the glow is meant") for x in r]
    if not read: print("error: read no scenes"); return 2
    if "--json" in argv: print(json.dumps(dict(read=read, unreadable=bad, findings=finds), indent=1))
    else:
        for x in finds: print(f"{x['code']} {x['file']}  {x['text']}\n    way out: {x['way_out']}")
        print(f"read {read} scenes, {bad} not well-formed, {len(finds)} findings in {len({x['file'] for x in finds})} files")
    return 1 if finds else 0
if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
