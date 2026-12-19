#!/usr/bin/env python3
"""Construction change detection with exact ground truth: Drillfield Tower revisions seen from fixed site cameras.

  X3D_VIEW_BIN=.../x3d-view python3 change_dataset.py OUT_DIR [--size 640x480]

For every revision and every camera, x3d.wgpu writes rgb, instance ids, planar depth, normals and a pinhole
camera.json (`x3d-view aov`). For every consecutive pair the per-pixel change mask comes from GlobalIds: the
instance id at a pixel names the IFC element there (ifc2x3d gives each product the DEF g<GlobalId>), and
ifc_rev_diff.py says, from the IFC files alone, what happened to that element.

Mask classes (uint8 PNG, in the AFTER frame; `before` and `after` are the elements seen at the pixel):
  0 unchanged   same element, and the IFC shows no visible change to it (a property-only change stays 0)
  1 added       `after` did not exist in the earlier revision
  2 removed     `before` no longer exists
  3 geometry    a moved or reshaped element is at the pixel, in either frame
  4 appearance  same element, new material or type
  5 occlusion   a different element is seen, though neither was added or removed: something moved in front
                of or away from the line of sight
  255 sky       nothing in either frame

Two sequences:
  design   r00 -> r01 -> ... -> r06, the full design model at each revision
  site     what stands on site: from r04, only elements whose DT_Status is Installed or UnderConstruction, so
           r04 -> r05 shows the structure growing from L07 to L11

The gate (`results/change-dataset.json`) checks the masks against the ledger, both ways, and runs planted
faults that must fail:
  MASK_MISSES_CHANGE  a logged visible change to an element seen in the pair has no mask pixel
  MASK_UNLOGGED       a mask pixel (classes 1 to 4) names an element the ledger does not list as changed
  MASK_CLASS          a mask pixel's class disagrees with the ledger's kind for its element
  CAMERA_DRIFT        a camera's camera.json differs between the two revisions of a pair
Then two baselines are scored against the masks (IoU and F1 of changed against unchanged): the RGB
difference above a threshold, and the depth difference above 2 cm (an upper bound for a depth sensor).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ifc_rev_diff as D  # noqa: E402
from render_revisions import look_at  # noqa: E402

REVS = ["r00", "r01", "r02", "r03", "r04", "r05", "r06"]
SITE_REVS = ["r04", "r05"]
CLASSES = {0: "unchanged", 1: "added", 2: "removed", 3: "geometry", 4: "appearance", 5: "occlusion", 255: "sky"}
GEOMETRY, APPEARANCE = {"moved", "reshaped"}, {"material", "retyped"}
# X3D frame: IFC (x, y, z) -> (x, z, -y). The tower spans x 0..32, z 0..-20, y 0..48.
CAMERAS = [
    ("se-ground", (70.0, 1.7, 45.0), (16.0, 18.0, -10.0)),
    ("sw-ground", (-38.0, 1.7, 45.0), (16.0, 18.0, -10.0)),
    ("ne-ground", (70.0, 1.7, -65.0), (16.0, 18.0, -10.0)),
    ("nw-ground", (-38.0, 1.7, -65.0), (16.0, 18.0, -10.0)),
    ("crane", (60.0, 70.0, 30.0), (16.0, 15.0, -10.0)),
    ("drone", (16.0, 110.0, 25.0), (16.0, 20.0, -10.0)),
    ("interior-L01", (2.0, 6.1, -2.0), (30.0, 5.5, -4.0)),  # along the inside of the south facade
]
SITE_STATUS = {"Installed", "UnderConstruction"}
CLIP = {"near", "far"}
CAM_TOL = 1e-5  # metres and matrix entries; one camera moved 0.5 um between revisions in float32


def guid_of(defname: str) -> str | None:
    return defname[1:].replace("__", "$") if defname and defname.startswith("g") and len(defname) >= 23 else None


def stage(x3d_text: str, keep: set | None = None) -> str:
    """Add the site cameras, lights and a lawn; with keep, drop every product Transform not in it."""
    import xml.etree.ElementTree as ET
    if keep is not None:  # ifc2x3d writes every product, and nothing else, as a Transform with DEF g<GlobalId>
        root = ET.fromstring(x3d_text.encode())
        parents = {c: p for p in root.iter() for c in p}
        for t in list(root.iter("Transform")):
            g = guid_of(t.get("DEF", ""))
            if g and g not in keep:
                parents[t].remove(t)
        x3d_text = '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode")
    vps = "".join(
        f'<Viewpoint description="{n}" position="{" ".join(map(str, e))}" '
        f'orientation="{" ".join(f"{v:.9f}" for v in look_at(e, t))}" fieldOfView="0.8"/>'
        for n, e, t in CAMERAS)
    add = (vps + '<NavigationInfo headlight="false"/><Background skyColor="0.74 0.82 0.9"/>'
           '<DirectionalLight direction="-0.4 -0.8 -0.45" intensity="1"/>'
           '<DirectionalLight direction="0.5 -0.3 0.6" intensity="0.35"/>'
           '<Transform translation="16 -0.26 -10"><Shape><Appearance><Material diffuseColor="0.33 0.5 0.27"/>'
           '</Appearance><Box size="200 0.02 200"/></Shape></Transform>')
    return x3d_text.replace("<Scene>", "<Scene>" + add, 1)


def read_pfm(p: Path) -> np.ndarray:
    raw = p.read_bytes()
    a, b, c, data = raw.split(b"\n", 3)
    w, h = map(int, b.split())
    ch = 3 if a == b"PF" else 1
    return np.frombuffer(data, dtype="<f4" if float(c) < 0 else ">f4").reshape(h, w, ch)[::-1]


def guid_image(aov: Path) -> np.ndarray:
    """Per pixel: the GlobalId seen there, "static" for the lawn, "" for sky."""
    a = np.asarray(Image.open(aov / "instance.png").convert("RGB")).astype(np.int64)
    ids = a[..., 0] + 256 * a[..., 1] + 65536 * a[..., 2]
    labels = json.loads((aov / "labels.json").read_text())["labels"]
    lut = np.zeros(ids.max() + 1 if ids.size else 1, dtype=object)
    lut[:] = ""
    for l in labels:
        if l["id"] < len(lut):
            lut[l["id"]] = guid_of(l.get("def") or "") or ("static" if l["id"] else "")
    return lut[ids]


def render_all(out: Path, exe: str, size: str) -> dict:
    """revision -> camera -> aov folder, for both sequences."""
    rev_dir = HERE / "revisions"
    frames = {}
    for seq, revs in (("design", REVS), ("site", SITE_REVS)):
        for r in revs:
            x3d = out / "x3d" / f"{r}.x3d"
            if not x3d.exists():
                x3d.parent.mkdir(parents=True, exist_ok=True)
                subprocess.run([sys.executable, str(HERE.parent / "ifc-loop" / "ifc2x3d.py"), str(rev_dir / f"{r}.ifc"),
                                str(x3d)], check=True, capture_output=True)
            keep = None
            if seq == "site":
                snap = D.snapshot(rev_dir / f"{r}.ifc")
                keep = {g for g, v in snap.items() if v["psets"].get("DT_Status", {}).get("Status") in SITE_STATUS}
            staged = out / "x3d" / f"{r}-{seq}-staged.x3d"
            staged.write_text(stage(x3d.read_text(), keep))
            for i, (cam, _, _) in enumerate(CAMERAS):
                d = out / seq / r / cam
                if not (d / "manifest.json").exists():
                    subprocess.run([exe, "aov", str(staged), "--out", str(d), "--size", size, "--viewpoint", str(i)],
                                   check=True, capture_output=True)
                frames[(seq, r, cam)] = d
    return frames


def visible_changes(a: Path, b: Path, site_keep=None) -> dict:
    """guid -> mask class the ledger implies (added, removed, geometry, appearance), from the IFC diff alone."""
    sa, sb = D.snapshot(a), D.snapshot(b)
    if site_keep is not None:
        ka, kb = site_keep
        sa = {g: v for g, v in sa.items() if g in ka}
        sb = {g: v for g, v in sb.items() if g in kb}
    out = {}
    for c in D.diff(sa, sb):
        k = c["kind"]
        cls = 1 if k == "added" else 2 if k == "removed" else 3 if k in GEOMETRY else 4 if k in APPEARANCE else None
        if cls is not None:
            out[c["guid"]] = min(out.get(c["guid"], 99), cls)  # an element both moved and retyped counts as geometry
    return out


def make_mask(gb: np.ndarray, ga: np.ndarray, changes: dict) -> np.ndarray:
    m = np.zeros(ga.shape, dtype=np.uint8)
    cls_a = np.vectorize(lambda g: changes.get(g, 0) if g else 0, otypes=[np.uint8])(ga)
    cls_b = np.vectorize(lambda g: changes.get(g, 0) if g else 0, otypes=[np.uint8])(gb)
    same = gb == ga
    m[(ga == "") & (gb == "")] = 255
    m[same & np.isin(cls_a, [3, 4])] = cls_a[same & np.isin(cls_a, [3, 4])]
    diff = ~same
    m[diff] = 5
    m[diff & ((cls_a == 3) | (cls_b == 3))] = 3  # a moved or reshaped element arrived here or left
    m[diff & (cls_b == 2)] = 2
    m[diff & (cls_a == 1)] = 1
    return m


def same_camera(a, b, tol=CAM_TOL) -> bool:
    """camera.json equal apart from near and far, numbers within tol (the f32 pose can wobble by ~1e-6)."""
    def eq(x, y):
        if isinstance(x, dict):
            return isinstance(y, dict) and x.keys() == y.keys() and all(eq(x[k], y[k]) for k in x if k not in CLIP)
        if isinstance(x, list):
            return isinstance(y, list) and len(x) == len(y) and all(eq(p, q) for p, q in zip(x, y))
        if isinstance(x, (int, float)) and isinstance(y, (int, float)):
            return abs(x - y) <= tol
        return x == y
    return eq(a, b)


def gate(pair, gb, ga, mask, changes, cam_a, cam_b) -> list[dict]:
    fails = []
    ja, jb = json.loads(cam_a.read_text()), json.loads(cam_b.read_text())
    # near and far follow the scene's extent, so they may differ; depth is metric, so only its step changes
    if not same_camera(ja, jb):
        fails.append({"code": "CAMERA_DRIFT", "pair": pair})
    seen = {g for g in np.unique(np.concatenate([gb.ravel(), ga.ravel()])) if g and g != "static"}
    for g, cls in changes.items():
        if g not in seen:
            continue
        # every pixel of a changed element must be marked changed; its class may be a stronger one where another
        # change covers it (a moved window behind a new balcony is class 1 there), which MASK_CLASS checks
        where = ga == g if cls in (1, 4) else gb == g if cls == 2 else (ga == g) | (gb == g)
        hit = np.any(where & np.isin(mask, [1, 2, 3, 4, 5]))
        if not hit:
            fails.append({"code": "MASK_MISSES_CHANGE", "pair": pair, "guid": g, "class": CLASSES[cls]})
    for cls in (1, 2, 3, 4):
        sel = mask == cls
        if not sel.any():
            continue
        names = set(np.unique((gb if cls == 2 else ga)[sel]))
        if cls == 3:  # either side may be the moved element; each pixel needs one of them logged as geometry
            ok = np.vectorize(lambda x, y: changes.get(x) == 3 or changes.get(y) == 3, otypes=[bool])(ga[sel], gb[sel])
            names = set(np.unique(ga[sel][~ok])) | set(np.unique(gb[sel][~ok])) if not ok.all() else set()
        for g in sorted(names):
            if not g or g == "static":
                fails.append({"code": "MASK_UNLOGGED", "pair": pair, "guid": g or "sky", "class": CLASSES[cls]})
            elif g not in changes:
                fails.append({"code": "MASK_UNLOGGED", "pair": pair, "guid": g, "class": CLASSES[cls]})
            elif changes[g] != cls:
                fails.append({"code": "MASK_CLASS", "pair": pair, "guid": g, "mask": CLASSES[cls],
                              "ledger": CLASSES[changes[g]]})
    return fails


def score(pred: np.ndarray, mask: np.ndarray) -> dict:
    valid = mask != 255
    truth = np.isin(mask, [1, 2, 3, 4, 5]) & valid
    p = pred & valid
    tp, fp, fn = int((p & truth).sum()), int((p & ~truth).sum()), int((~p & truth & valid).sum())
    return {"tp": tp, "fp": fp, "fn": fn, "iou": tp / (tp + fp + fn) if tp + fp + fn else None,
            "f1": 2 * tp / (2 * tp + fp + fn) if tp + fp + fn else None}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--size", default="640x480")
    ap.add_argument("--receipt", default=str(HERE / "results" / "change-dataset.json"))
    a = ap.parse_args()
    exe = os.environ.get("X3D_VIEW_BIN") or shutil.which("x3d-view")
    if not exe:
        print("x3d-view not found: set X3D_VIEW_BIN")
        return 2
    out = Path(a.out)
    t0 = time.perf_counter()
    frames = render_all(out, exe, a.size)
    rev_dir = HERE / "revisions"
    status = {r: {g for g, v in D.snapshot(rev_dir / f"{r}.ifc").items()
                  if v["psets"].get("DT_Status", {}).get("Status") in SITE_STATUS} for r in SITE_REVS}
    pairs = [("design", REVS[i], REVS[i + 1]) for i in range(len(REVS) - 1)] + [("site", "r04", "r05")]
    rows, fails, totals = [], [], {"rgb": [0, 0, 0], "depth": [0, 0, 0]}
    keep_for_plants = None
    for seq, ra, rb in pairs:
        site = (status[ra], status[rb]) if seq == "site" else None
        changes = visible_changes(rev_dir / f"{ra}.ifc", rev_dir / f"{rb}.ifc", site)
        if seq == "site":  # an element that became visible on site appeared; one that left was removed
            for g in status[rb] - status[ra]:
                changes[g] = 1
            for g in status[ra] - status[rb]:
                changes[g] = 2
        for cam, _, _ in CAMERAS:
            fa, fb = frames[(seq, ra, cam)], frames[(seq, rb, cam)]
            gb, ga = guid_image(fa), guid_image(fb)
            mask = make_mask(gb, ga, changes)
            pd = out / "pairs" / seq / f"{ra}-{rb}" / cam
            pd.mkdir(parents=True, exist_ok=True)
            Image.fromarray(mask).save(pd / "mask.png")
            pair = f"{seq}/{ra}-{rb}/{cam}"
            f = gate(pair, gb, ga, mask, changes, fa / "camera.json", fb / "camera.json")
            fails += f
            if keep_for_plants is None and np.isin(mask, [1, 2, 3, 4]).sum() > 500 and ((mask == 4) & (ga == gb)).any():
                keep_for_plants = (pair, gb, ga, mask, changes, fa / "camera.json", fb / "camera.json")
            rgb_a = np.asarray(Image.open(fa / "rgb.png").convert("RGB")).astype(np.int16)
            rgb_b = np.asarray(Image.open(fb / "rgb.png").convert("RGB")).astype(np.int16)
            pred_rgb = np.abs(rgb_a - rgb_b).max(axis=2) > 12
            da, db = read_pfm(fa / "depth.pfm")[..., 0], read_pfm(fb / "depth.pfm")[..., 0]
            pred_depth = np.abs(da - db) > 0.02
            s_rgb, s_depth = score(pred_rgb, mask), score(pred_depth, mask)
            for k, s in (("rgb", s_rgb), ("depth", s_depth)):
                for i, key in enumerate(("tp", "fp", "fn")):
                    totals[k][i] += s[key]
            counts = {CLASSES[c]: int((mask == c).sum()) for c in CLASSES}
            unchanged_rgb = int((pred_rgb & (mask == 0)).sum())
            rows.append({"pair": pair, "mask_sha256": sha(pd / "mask.png"), "pixels": counts,
                         "logged_changes": len(changes),
                         "changed_elements_seen": len({g for g in np.unique(np.concatenate([gb.ravel(), ga.ravel()]))
                                                       if g in changes}),
                         "rgb_baseline": s_rgb, "depth_baseline": s_depth,
                         "unchanged_pixels_rgb_changed": unchanged_rgb, "gate": [x["code"] for x in f]})
    # planted faults on one real pair: each must raise its code
    pair, gb, ga, mask, changes, ca, cb = keep_for_plants
    plants = []
    m = mask.copy()
    # the element the next plants spoil: an appearance change seen in place in both frames, so its pixels are its own
    g0 = next(g for g in np.unique(ga[(mask == 4) & (ga == gb)]) if g)
    own = ((ga == g0) | (gb == g0)) & np.isin(mask, [1, 2, 3, 4, 5])
    m[own] = 0
    plants.append(("one changed element erased from the mask", "MASK_MISSES_CHANGE", m, changes, ca))
    m = mask.copy()
    g1 = next(g for g in np.unique(ga[mask == 0]) if g and g != "static" and g not in changes)
    m[(ga == g1) & (mask == 0)] = 4
    plants.append(("an unchanged element painted as appearance", "MASK_UNLOGGED", m, changes, ca))
    m = mask.copy()
    m[own] = 3
    plants.append(("one element's class swapped", "MASK_CLASS", m, changes, ca))
    moved = out / "plant-camera.json"
    cam = json.loads(cb.read_text())
    cam["cx"] = cam["cx"] + 1.0
    moved.write_text(json.dumps(cam))
    plants.append(("camera principal point moved 1 px in the after frame", "CAMERA_DRIFT", mask, changes, moved))
    pres = []
    for name, code, mm, ch, cam_b in plants:
        got = sorted({x["code"] for x in gate(pair, gb, ga, mm, ch, ca, cam_b)})
        pres.append({"plant": name, "expect": code, "got": got, "caught": code in got})
    def agg(t):
        tp, fp, fn = t
        return {"iou": round(tp / (tp + fp + fn), 4) if tp + fp + fn else None,
                "f1": round(2 * tp / (2 * tp + fp + fn), 4) if tp + fp + fn else None, "tp": tp, "fp": fp, "fn": fn}
    files = sorted(p for p in out.rglob("*") if p.is_file() and p.suffix in (".png", ".pfm", ".json")
                   and "x3d" not in p.parts and p.name not in ("plant-camera.json", "manifest.json"))
    # manifest.json names the absolute source path, so it differs between output folders; the files it hashes do not
    res = {"schema": "x3d.loom.change-dataset/1", "size": a.size, "cameras": [c for c, _, _ in CAMERAS],
           "sequences": {"design": REVS, "site": SITE_REVS}, "pairs": len(rows),
           "classes": {str(k): v for k, v in CLASSES.items()},
           "renderer": json.loads((frames[("design", "r00", CAMERAS[0][0])] / "manifest.json").read_text())["engine"],
           "seconds": round(time.perf_counter() - t0, 1), "gate_failures": fails[:20], "gate_ok": not fails,
           "plants": pres, "baselines": {"rgb_diff_gt_12": agg(totals["rgb"]), "depth_diff_gt_2cm": agg(totals["depth"])},
           "rows": rows, "files": len(files),
           "files_sha256": hashlib.sha256("".join(f"{p.relative_to(out)} {sha(p)}\n" for p in files).encode()).hexdigest(),
           "ok": not fails and all(p["caught"] for p in pres)}
    Path(a.receipt).parent.mkdir(parents=True, exist_ok=True)
    Path(a.receipt).write_text(json.dumps(res, indent=1, default=str) + "\n")
    print(json.dumps({k: res[k] for k in ("pairs", "gate_ok", "baselines", "seconds", "files")}, indent=1))
    for p in pres:
        print("caught" if p["caught"] else "MISSED", p["plant"], p["got"])
    for f in fails[:10]:
        print("GATE", f)
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
