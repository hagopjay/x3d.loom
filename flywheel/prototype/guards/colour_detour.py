#!/usr/bin/env python3
"""Guard: a colour that eases between two far-apart hues. X3D blends colours around the colour wheel, so the blend passes
through colours nobody asked for: blue to orange goes by way of violet and red.

    python3 guards/colour_detour.py <repo, folder or scene.x3d> [--json]

Paid for by: an expert review ruling of 2 January 2027 on a wall panel that was meant to ease from blue to orange.
Code: COLOUR_DETOUR. Fires on ColorChaser, ColorDamper and neighbouring ColorInterpolator keys when both colours are vivid
(saturation and value at least 0.35) and their hues are 90 to 180 degrees apart. Keys at the same instant are a jump, not a blend.
Exit 0 clean, 1 findings, 2 the guard could not run. A finding is a question for a person: a rainbow may be meant.
"""
import colorsys, json, sys
import xml.etree.ElementTree as ET
from pathlib import Path
SKIP = {".git", "node_modules", "vendor", ".venv", "venv"}
name = lambda e: e.tag.rsplit("}", 1)[-1] if isinstance(e.tag, str) else ""
nums = lambda t: [float(x) for x in (t or "").replace(",", " ").split()]
WORDS = ["red", "orange", "yellow", "lime", "green", "sea green", "cyan", "azure", "blue", "violet", "magenta", "rose"]
word = lambda h: WORDS[round(h * 12) % 12]

def detour(a, b):
    (h1, s1, v1), (h2, s2, v2) = colorsys.rgb_to_hsv(*a), colorsys.rgb_to_hsv(*b); d = (h2 - h1 + .5) % 1 - .5
    return f"{word(h1)} to {word(h2)} passes through {word((h1 + d / 2) % 1)}" if min(s1, v1, s2, v2) >= .35 and abs(d) * 360 >= 90 else None

def scan(path):
    try: root = ET.parse(path).getroot()
    except (ET.ParseError, OSError, UnicodeDecodeError, ValueError): return None
    out = []
    for e in root.iter():
        try:
            if name(e) in ("ColorChaser", "ColorDamper") and "USE" not in e.attrib:
                a, b = nums(e.get("initialValue", "0.8 0.8 0.8")), nums(e.get("initialDestination", "0.8 0.8 0.8")); pairs = [(a, b)] if len(a) == len(b) == 3 else []
            elif name(e) == "ColorInterpolator" and "USE" not in e.attrib:
                k, v = nums(e.get("key")), nums(e.get("keyValue")); c = [v[i:i + 3] for i in range(0, len(v) - 2, 3)]
                pairs = [(c[i], c[i + 1]) for i in range(min(len(k), len(c)) - 1) if k[i + 1] > k[i]]
            else: continue
        except ValueError: continue
        w = [d for d in (detour(a, b) for a, b in pairs) if d]
        if w: out.append(f"{name(e)} {e.get('DEF', '')}: ".replace(" :", ":") + w[0] + (f" (and {len(w) - 1} more)" if len(w) > 1 else ""))
    return out

def main(argv):
    a = [x for x in argv if x != "--json"]
    if len(a) != 1 or not Path(a[0]).exists(): print(__doc__); return 2
    top = Path(a[0]); files = [top] if top.is_file() else sorted(f for f in top.rglob("*.x3d") if not SKIP & set(f.relative_to(top).parts))
    finds, read, bad = [], 0, 0
    for f in files:
        r = scan(f)
        if r is None: bad += 1; continue
        read += 1; finds += [dict(code="COLOUR_DETOUR", file=str(f.relative_to(top)) if f != top else f.name, text=x, way_out="add keys along the straight blend, or ease a fraction into a ColorInterpolator with close keys") for x in r]
    if not read: print("error: read no scenes"); return 2
    if "--json" in argv: print(json.dumps(dict(read=read, unreadable=bad, findings=finds), indent=1))
    else:
        for x in finds: print(f"{x['code']} {x['file']}  {x['text']}\n    way out: {x['way_out']}")
        print(f"read {read} scenes, {bad} not well-formed, {len(finds)} findings in {len({x['file'] for x in finds})} files")
    return 1 if finds else 0
if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
