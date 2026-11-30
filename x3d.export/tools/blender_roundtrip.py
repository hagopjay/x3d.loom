#!/usr/bin/env python3
"""The same round trip through Blender and the x3d-blender-io add-on (a third column beside three.js and Babylon).
For every scene A: factory-empty Blender, import A (default options), export X3D 4.0 -> WALKED; import WALKED, export -> WALKED2;
convergence = diff(WALKED, WALKED2) with the same rules and tolerances as src/diff.js. Pictures: tools/xite_render.js, then judge.py
(no engine judge: Blender's own render is not on this rig).
usage: python3 blender_roundtrip.py ADDON_SOURCE_DIR OUTDIR SCENE.x3d...   (needs the bpy wheel; Blender 5.3.0 here)"""
import sys, os, json, re, shutil, tempfile, time, importlib, pathlib, xml.etree.ElementTree as ET
import bpy
src, out, scenes = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]), sys.argv[3:]
tmp = tempfile.mkdtemp(); (pathlib.Path(tmp) / 'io_scene_x3d').symlink_to(src, target_is_directory=True); sys.path.insert(0, tmp)
addon = importlib.import_module('io_scene_x3d')
NUM = re.compile(r'^[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?$')

def elements(path):
    sc = ET.parse(path).getroot().find('Scene'); r = []
    def walk(e):
        for c in e:
            if isinstance(c.tag, str): r.append(c); walk(c)
    if sc is not None: walk(sc)
    return r
def diff(a, b, ABS=1e-4, REL=1e-4):   # src/diff.js, line for line
    A, B, o = elements(a), elements(b), []
    if len(A) != len(B): o.append(f'element count {len(A)} vs {len(B)}')
    for i, (x, y) in enumerate(zip(A, B)):
        w = f'#{i} <{x.tag}>'
        if x.tag != y.tag: o.append(f'{w} is <{y.tag}>'); continue
        for n in sorted(set(x.attrib) | set(y.attrib)):
            u, v = x.get(n), y.get(n)
            if u == v: continue
            if u is None or v is None: o.append(f"{w} {n}: {'added' if u is None else 'dropped'}"); continue
            tu, tv = re.split(r'[\s,]+', u.strip()), re.split(r'[\s,]+', v.strip())
            if len(tu) != len(tv): o.append(f'{w} {n}: {len(tu)} vs {len(tv)} values'); continue
            bad = sum(1 for p, q in zip(tu, tv) if (abs(float(p) - float(q)) > ABS + REL * abs(float(p)) if NUM.match(p) and NUM.match(q) else p != q))
            if bad: o.append(f'{w} {n}: {bad} of {len(tu)} differ')
    return o
def types(path):
    try: return sorted({e.tag for e in ET.parse(path).getroot().iter() if isinstance(e.tag, str)} - {'X3D', 'head', 'meta', 'Scene', 'component', 'unit', 'ROUTE'})
    except Exception: return []
def losses(path):
    try: return [m.get('content') for m in ET.parse(path).getroot().iter('meta') if m.get('name') in ('info', 'loss', 'warning')][:20]
    except Exception: return []
def trip(src_path, dst):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    try: addon.register()
    except Exception: pass
    r = bpy.ops.import_scene.x3d(filepath=str(src_path))
    if r != {'FINISHED'}: raise RuntimeError('import ' + str(r))
    r = bpy.ops.export_scene.x3d(filepath=str(dst), x3d_version='X3D40', use_selection=False)
    if r != {'FINISHED'}: raise RuntimeError('export ' + str(r))

for d in ('A', 'walked', 'walked2'): (out / d).mkdir(parents=True, exist_ok=True)
env = {'engine': 'blender', 'blender': bpy.app.version_string, 'addon': src.name, 'results': {}, 'chromium': None, 'three': None, 'babylon': None, 'xite': None, 'rig': {'w': 128, 'h': 128}}
for s in scenes:
    n = pathlib.Path(s).stem; res = env['results'][n] = {}; t0 = time.time()
    try:
        shutil.copy(s, out / 'A' / (n + '.x3d'))
        for f in pathlib.Path(s).parent.iterdir():   # textures and sounds the scene names sit beside it
            if f.suffix.lower() in ('.png', '.jpg', '.jpeg', '.gif', '.wav', '.mp3', '.mp4', '.hdr') and not (out / 'walked' / f.name).exists(): shutil.copy(f, out / 'walked' / f.name); shutil.copy(f, out / 'walked2' / f.name)
        trip(s, out / 'walked' / (n + '.x3d')); trip(out / 'walked' / (n + '.x3d'), out / 'walked2' / (n + '.x3d'))
        w = out / 'walked' / (n + '.x3d')
        res['walked'] = {'nodeTypes': types(w), 'losses': losses(w)}; res['convergence'] = diff(w, out / 'walked2' / (n + '.x3d'))
    except Exception as e: res['error'] = str(e)[:300]
    res['ms'] = int((time.time() - t0) * 1000); print(n, 'ERROR ' + res['error'][:80] if 'error' in res else 'conv %d' % len(res['convergence']), flush=True)
    (out / 'roundtrip.json').write_text(json.dumps(env, indent=1))
