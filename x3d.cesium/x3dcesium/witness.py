#!/usr/bin/env python3
"""Is it true? Ask two viewers what is under a pixel, and compare with geometry that this bridge never touched.

  python3 -m x3dcesium.witness TILESET_DIR REFERENCE.glb --at LAT LON H [--views 4] [--grid 16] [--sse 0|16]
                               [--viewer cesium|three] [--out R.json] [--shot P.png]

The reference is the same X3D file read by Blender through x3d-blender-io (x3d.geo/cesium-leg/x3d_to_glb.py): another parser,
another tessellator, another glTF writer. Each Blender object is paired with one occurrence by position and DEF name; a pair
that cannot be made is a failure. Then rays are cast here, in numpy, and the viewer is asked for the pixel each ray goes through.

Finest level (--sse 0): only pixels where the reference itself is sure are asked (the same object under the pixel and under a ring
4 px around it, or 1 % of a large round thing, and no second surface lying in the first), so every disagreement counts, and so does a surface at the wrong distance.
Coarse levels (--sse 16): a viewer may draw a surface up to 16 px away from where it is. So there must be something, and what the
viewer names must really come within 16 px of that pixel.
"""
from __future__ import annotations

import argparse
import functools
import http.server
import json
import math
import re
import struct
import sys
import threading
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
W, H = 960, 640
A, E2 = 6378137.0, (1 / 298.257223563) * (2 - 1 / 298.257223563)


def frame(lat, lon, h):
    """Own ENU frame (columns east, up, south, origin): takes the y-up local frame straight to Earth-centred metres."""
    a, o = math.radians(lat), math.radians(lon)
    n = A / math.sqrt(1 - E2 * math.sin(a) ** 2)
    east = (-math.sin(o), math.cos(o), 0)
    up = (math.cos(a) * math.cos(o), math.cos(a) * math.sin(o), math.sin(a))
    south = (math.sin(a) * math.cos(o), math.sin(a) * math.sin(o), -math.cos(a))
    m = np.eye(4)
    m[:3, :3] = np.column_stack([east, up, south])
    m[:3, 3] = ((n + h) * up[0], (n + h) * up[1], (n * (1 - E2) + h) * up[2])
    return m


class Reference:
    def __init__(self, path):
        b = Path(path).read_bytes()
        n = struct.unpack_from("<I", b, 12)[0]
        g, buf = json.loads(b[20:20 + n]), b[28 + n:]

        def acc(i):
            a = g["accessors"][i]
            v = g["bufferViews"][a["bufferView"]]
            t = {5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}[a["componentType"]]
            k = {"SCALAR": 1, "VEC3": 3}[a["type"]]
            assert "byteStride" not in v
            return np.frombuffer(buf, t, a["count"] * k, v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, k)
        self.tris, self.cull = [], []
        for m in g["meshes"]:
            self.tris.append(np.concatenate([acc(p["attributes"]["POSITION"])[acc(p["indices"]).ravel()].reshape(-1, 3, 3) for p in m["primitives"]]).astype(float))
            self.cull.append(all(not g["materials"][p["material"]].get("doubleSided") if "material" in p else True for p in m["primitives"]))
        self.mesh, self.mat, self.names = [], [], []

        def walk(i, parent, above):
            d = g["nodes"][i]
            x, y, z, w = d.get("rotation", (0, 0, 0, 1))
            r = np.eye(3) + 2 * np.array([[-y * y - z * z, x * y - z * w, x * z + y * w], [x * y + z * w, -x * x - z * z, y * z - x * w],
                                          [x * z - y * w, y * z + x * w, -x * x - y * y]])
            m = np.eye(4)
            m[:3, :3], m[:3, 3] = r * np.array(d.get("scale", (1, 1, 1))), d.get("translation", (0, 0, 0))
            if "matrix" in d:
                m = np.array(d["matrix"], float).reshape(4, 4).T
            m = parent @ m
            ex = d.get("extras", {})
            here = above | {str(ex.get("x3d_def", "")), str(ex.get("x3d_use", "")), *str(ex.get("x3d_def_path", "")).split("/")}
            if "mesh" in d:
                self.mesh.append(d["mesh"]), self.mat.append(m), self.names.append(here - {""})
            for c in d.get("children", []):
                walk(c, m, here)
        for i in g["scenes"][0]["nodes"]:
            walk(i, np.eye(4), set())
        self.mesh, self.mat = np.array(self.mesh), np.array(self.mat)
        self.inv = np.linalg.pinv(self.mat)
        lo, hi = (np.array([f(t.reshape(-1, 3), 0) for t in self.tris])[self.mesh] for f in (np.min, np.max))
        self.center = np.einsum("nij,nj->ni", self.mat[:, :3, :3], (lo + hi) / 2) + self.mat[:, :3, 3]
        self.radius = np.linalg.norm((hi - lo) / 2, axis=1) * np.linalg.norm(self.mat[:, :3, :3], 2, axis=(1, 2)) * 1.001
        self.key = None

    def pair(self, index):
        """Blender object -> (defPath, def, occurrence), one to one. Returns the findings."""
        xyz = np.array([r[3:6] for r in index])
        used, self.key, bad, worst = np.zeros(len(index), bool), [None] * len(self.mesh), [], 0.0
        for i, c in enumerate(self.center):
            d = np.linalg.norm(xyz - c, axis=1)
            d[used] = np.inf
            near = np.flatnonzero(d <= 0.005 + 0.02 * self.radius[i])
            fit = [j for j in near if not index[j][1] or index[j][1] in self.names[i]]
            if not fit:
                bad.append(f"no occurrence for Blender object {i} {sorted(self.names[i])[:3]}" + (f", a {index[near[0]][1]!r} stands there" if len(near) else ""))
                continue
            j = min(fit, key=lambda j: (round(float(d[j]), 3), abs(index[j][6] - self.radius[i]), j))
            used[j], self.key[i], worst = True, tuple(index[j][:3]), max(worst, float(d[j]))
        if not used.all():
            bad.append(f"{int((~used).sum())} occurrences that Blender does not have")
        return bad, worst

    def cast(self, eye, dirs, only=None):
        """Nearest hit of each ray from eye: (object or -1, distance, distance to the next object behind it)."""
        best, who, second = np.full(len(dirs), np.inf), np.full(len(dirs), -1), np.full(len(dirs), np.inf)
        to = self.center - eye
        reach = np.einsum("ij,ij->i", to, to) - self.radius ** 2
        reach = reach if only is None else np.where(only, reach, np.inf)
        by = {}
        for r0 in range(0, len(dirs), 256):
            t = dirs[r0:r0 + 256] @ to.T
            hit = (t ** 2 >= reach) & ((t > 0) | (reach < 0))
            for r, o in zip(*np.nonzero(hit)):
                by.setdefault(int(o), []).append(r0 + int(r))
        for o, rays in by.items():
            rays = np.array(rays)
            m = self.inv[o]
            p, d = m[:3, :3] @ eye + m[:3, 3], dirs[rays] @ m[:3, :3].T            # local frame, t stays the world distance
            tri = self.tris[self.mesh[o]]
            e1, e2 = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
            n, s = np.cross(e1, e2), p - tri[:, 0]
            q, num = np.cross(s, e1), np.einsum("ij,ij->i", np.cross(s, e1), e2)
            for k in range(0, len(rays), 64):
                dd = d[k:k + 64]
                det = -(dd @ n.T)                                                # > 0 where the ray meets the front
                ok = np.abs(det) > 1e-30
                if self.cull[self.mesh[o]]:
                    ok &= det > 0                                                # local space: a mirrored copy needs no flip (glTF 2.0, 3.7.4)
                f = 1 / np.where(ok, det, 1)
                u = np.einsum("rj,tj->rt", dd, np.cross(e2, s)) * f
                v = (dd @ q.T) * f
                t = num * f
                ok &= (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-9)
                near = np.where(ok, t, np.inf).min(1)
                better = near < best[rays[k:k + 64]]
                ids = rays[k:k + 64]
                second[ids] = np.where(better, best[ids], np.minimum(second[ids], near))
                ids = ids[better]
                best[ids], who[ids] = near[better], o
        return who, best, second


def camera(eye, target, fov_wide=math.radians(60)):
    f = np.asarray(target, float) - eye
    f /= np.linalg.norm(f)
    r = np.cross(f, (0, 1, 0))
    r /= np.linalg.norm(r)
    return {"eye": np.asarray(eye, float), "f": f, "r": r, "u": np.cross(r, f), "wide": fov_wide, "high": 2 * math.atan(math.tan(fov_wide / 2) * H / W)}


def rays(c, px):
    t = math.tan(c["wide"] / 2)
    d = c["f"] + np.outer((2 * (px[:, 0] + 0.5) / W - 1) * t, c["r"]) + np.outer((1 - 2 * (px[:, 1] + 0.5) / H) * t * H / W, c["u"])
    return d / np.linalg.norm(d, axis=1, keepdims=True)


def views(ref, n):
    """Even ones look at the whole scene, odd ones come close to one object that is in plain sight."""
    lo = (ref.center - ref.radius[:, None] * 0.5).min(0)
    hi = (ref.center + ref.radius[:, None] * 0.5).max(0)
    rest = np.delete(ref.center, int(np.argmax(ref.radius)), 0) if len(ref.center) > 3 else ref.center
    mid, span = (np.percentile(rest, 5, 0) + np.percentile(rest, 95, 0)) / 2, float(np.linalg.norm(np.minimum(hi, np.percentile(rest, 98, 0)) - np.maximum(lo, np.percentile(rest, 2, 0))))
    order, rng, out = np.argsort(ref.radius), np.random.default_rng(7), []
    for k in range(n):
        a = 0.7 + k * 2.399963                                                   # the golden angle: no view repeats another
        if k % 2 == 0:
            d, h = span * (1.15, 0.62, 0.3)[k // 2 % 3], span * (0.55, 0.22, 0.12)[k // 2 % 3]
            out.append(camera(mid + [d * math.cos(a), h, d * math.sin(a)], mid))
            continue
        for _ in range(60):
            o = int(order[int(len(order) * rng.uniform(0.4, 0.95))])
            d, b = 14 * ref.radius[o] * rng.uniform(0.8, 1.6), rng.uniform(0, 2 * math.pi)
            eye = ref.center[o] + d * np.array([math.cos(b) * 0.9, 0.45, math.sin(b) * 0.9])
            c = camera(eye, ref.center[o])
            who = ref.cast(eye, c["f"][None])[0]
            if who[0] == o:                                                      # nothing stands in the way
                break
        out.append(c)
    return out


def project(c, p):
    """Local points to pixels (and the depth along the view)."""
    v = p - c["eye"]
    z, t = v @ c["f"], math.tan(c["wide"] / 2)
    z1 = np.where(z > 1e-6, z, np.nan)
    return np.column_stack([((v @ c["r"]) / z1 / t + 1) * W / 2 - 0.5, (1 - (v @ c["u"]) / z1 / (t * H / W)) * H / 2 - 0.5]), z


def within(ref, c, o, pixel, px):
    """Does object o come within px pixels of this pixel? Coarse tiles may move a surface that far, and no further."""
    p = ref.tris[ref.mesh[o]].reshape(-1, 3) @ ref.mat[o][:3, :3].T + ref.mat[o][:3, 3]
    q, z = project(c, p)
    if (z < 0.1).any():                                                          # it passes the camera, so it has no outline: cast a disc of rays at it alone
        a, r = np.meshgrid(np.arange(24) * math.pi / 12, np.linspace(0, px, 9))
        only = np.full(len(ref.mesh), False)
        only[o] = True
        return bool((ref.cast(c["eye"], rays(c, pixel + np.column_stack([(r * np.cos(a)).ravel(), (r * np.sin(a)).ravel()])), only)[0] == o).any())
    if (np.hypot(*(q - pixel).T) <= px).any():
        return True
    a, b, d = q[0::3] - pixel, q[1::3] - pixel, q[2::3] - pixel                  # then the edges and the insides of its triangles

    def edge(u, v):
        w = v - u
        k = np.clip(-(u * w).sum(1) / np.maximum((w * w).sum(1), 1e-12), 0, 1)
        return np.hypot(*(u + k[:, None] * w).T)

    def cross(u, v):
        return u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
    s = np.sign([cross(a, b), cross(b, d), cross(d, a)])
    return bool((np.nanmin(np.r_[edge(a, b), edge(b, d), edge(d, a), np.inf]) <= px) or (np.abs(s.sum(0)) == 3).any())


def serve():
    class Quiet(http.server.SimpleHTTPRequestHandler):
        extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript", ".mjs": "text/javascript", ".wasm": "application/wasm"}

        def log_message(self, *a):
            pass

        def translate_path(self, path):
            p = path.split("?")[0]
            m = re.match(r"^/tileset/(.*)", p)
            return str(self.server.tiles / m.group(1)) if m else super().translate_path(path)
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
    s.tiles = ROOT
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


def witness(tiles, reference, at, n_views=4, grid=16, sse=0.0, viewer="cesium", shot=None, chromium=None, ref=None):
    from playwright.sync_api import sync_playwright
    tiles = Path(tiles).resolve()
    ref = ref or Reference(reference)
    side = json.loads((tiles / "scene.json").read_text())
    bad, worst = ref.pair(side["index"])
    rec = {"schema": "x3d.loom/cesium-pick-receipt/1", "viewer": viewer, "tileset": tiles.name, "reference": Path(reference).name, "sse": sse,
           "objects_in_blender": len(ref.mesh), "occurrences_in_tileset": len(side["index"]), "paired": sum(k is not None for k in ref.key), "worst_pair_distance_m": worst,
           "findings": bad, "views": []}
    by_key = {k: i for i, k in enumerate(ref.key) if k}
    M = frame(*at)
    tan = math.tan(math.radians(30)) * H / W
    with sync_playwright() as p:
        s = serve()
        s.tiles = tiles
        b = p.chromium.launch(executable_path=chromium, args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
        try:
            pg = b.new_page(viewport={"width": W, "height": H})
            errors = []
            pg.on("pageerror", lambda e: errors.append(str(e)[:200]))
            pg.on("console", lambda m: errors.append(m.text[:200]) if m.type == "error" else None)
            pg.goto(f"http://127.0.0.1:{s.server_port}/web/witness{'-three' if viewer == 'three' else ''}.html")
            pg.wait_for_function("window.__ready === true", timeout=60000)
            rec["engine"] = pg.evaluate("([u, s]) => window.load(u, s)", [f"http://127.0.0.1:{s.server_port}/tileset/tileset.json", sse or 0.01])
            for c in views(ref, n_views):
                xs, ys = np.meshgrid(np.linspace(20, W - 20, grid).round(), np.linspace(20, H - 20, max(4, grid * 2 // 3)).round())
                px = np.column_stack([xs.ravel(), ys.ravel()])
                ring = 4.0 if sse == 0 else float(sse)
                off = np.array([(0, 0)] + [(ring * math.cos(a), ring * math.sin(a)) for a in np.arange(12) * math.pi / 6])
                who, dist, behind = (v.reshape(len(px), -1) for v in ref.cast(c["eye"], rays(c, (px[:, None] + off).reshape(-1, 2))))
                if sse == 0:                                                     # finest level: one right answer, asked where the reference is sure of it
                    clear = behind[:, 0] > np.where(who[:, 0] < 0, 0, dist[:, 0]) * 1.0006 + 0.02   # two surfaces in one plane have no right answer
                    hits = np.flatnonzero((who == who[:, :1]).all(1) & (who[:, 0] >= 0) & clear)
                    # two tessellations of a round thing differ by about 1 % of its radius: keep that far from the outline too
                    sag = np.minimum(0.01 * ref.radius[who[hits, 0]] / (dist[hits, 0] * 2 * tan / H), 80.0)
                    for i in np.flatnonzero(sag > ring)[::-1]:
                        if (ref.cast(c["eye"], rays(c, px[hits[i]] + off[1:] / ring * sag[i]))[0] != who[hits[i], 0]).any():
                            hits = np.delete(hits, i)
                else:                                                            # coarse level: something must be there, and it must be something that is really that close
                    hits = np.flatnonzero((who >= 0).all(1))
                sky = np.flatnonzero((who < 0).all(1))[:20]
                cam = {"eye": (M @ [*c["eye"], 1])[:3].tolist(), "direction": (M[:3, :3] @ c["f"]).tolist(), "up": (M[:3, :3] @ c["u"]).tolist(),
                       "fovWide": c["wide"], "fovHigh": c["high"], "width": W, "height": H}
                state = pg.evaluate("c => window.look(c)", cam)
                if state["size"] != [W, H]:
                    bad.append(f"canvas is {state['size']}, rays were cast for {[W, H]}")
                got = pg.evaluate("p => window.pick(p)", px[np.r_[hits, sky].astype(int)].tolist())
                wrong, far, examples, seen, gap = 0, 0, [], set(), 0.0
                for i, g in zip(hits, got):
                    want = ref.key[who[i, 0]]
                    if sse and g is not None and tuple(g[:3]) in by_key:
                        want = tuple(g[:3]) if within(ref, c, by_key[tuple(g[:3])], px[i], float(sse)) else want
                    seen.add(want)
                    if g is None or tuple(g[:3]) != want:
                        wrong += 1
                        if len(examples) < 3:
                            examples.append({"pixel": px[i].tolist(), "want": want, "got": g, "blender": sorted(ref.names[who[i, 0]])[:4]})
                    elif g[3] is not None and sse == 0:
                        # the surface may move by what the ring saw, by two tessellations of one round thing, and by the depth buffer
                        slack = float(np.ptp(dist[i])) + 0.05 + 0.02 * ref.radius[who[i, 0]] * (ref.radius[who[i, 0]] < 40) + 0.0006 * dist[i, 0]
                        e = abs(g[3] - dist[i, 0])
                        gap = max(gap, e)
                        far += e > slack
                        if e > slack and len(examples) < 3:
                            examples.append({"pixel": px[i].tolist(), "object": want, "distance": dist[i, 0], "got": g[3], "slack": slack, "radius": ref.radius[who[i, 0]]})
                for i, g in zip(sky, got[len(hits):]):
                    if g is not None and len(examples) < 3:
                        examples.append({"pixel": px[i].tolist(), "want": "nothing there", "got": g})
                ghosts = sum(g is not None for g in got[len(hits):])
                v = {"asked": len(hits), "objects": len(seen), "wrong": wrong, "wrong_distance": far, "worst_distance_gap_m": round(gap, 4), "sky_asked": len(sky), "sky_hit": ghosts,
                     "tiles_drawn": state["drawn"], "loaded": state["loaded"], "examples": examples}
                if state["ray"]:
                    d = rays(c, np.array([[W * 0.2 - 0.5, H * 0.3 - 0.5]]))[0]
                    v["ray_vs_cesium"] = float(np.abs(M[:3, :3] @ d - state["ray"]).max())
                rec["views"].append(v)
                if shot and len(rec["views"]) == 1 and viewer == "cesium":
                    pg.evaluate("window.sun()")
                    pg.screenshot(path=str(shot))
            rec["chromium"] = b.version
        finally:
            b.close()
            s.shutdown()
    total = {k: sum(v[k] for v in rec["views"]) for k in ("asked", "wrong", "wrong_distance", "sky_asked", "sky_hit")}
    rec |= total
    rec["coarse_tiles_drawn"] = sorted({t for v in rec["views"] for t in v["tiles_drawn"] if t in coarse_names(tiles)})
    rec["pixel_footprint_m"] = round(2 * tan / H * float(np.linalg.norm(views(ref, 1)[0]["eye"] - ref.center.mean(0))), 3)
    rec["page_errors"] = errors[:5]
    rec["pass"] = not bad and not errors and total["asked"] >= 30 and total["wrong"] + total["wrong_distance"] + total["sky_hit"] == 0 and all(v["loaded"] for v in rec["views"])
    return json.loads(json.dumps(rec, default=lambda o: o.item()))               # numpy scalars out


def coarse_names(tiles):
    todo, out = [json.loads((Path(tiles) / "tileset.json").read_text())["root"]], set()
    while todo:
        t = todo.pop()
        if t.get("children"):
            todo += t["children"]
            if "content" in t:
                out.add(t["content"]["uri"].split("/")[-1])
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("tiles"), p.add_argument("reference")
    p.add_argument("--at", nargs=3, type=float, required=True, help="where the scene was meant to be: latitude, longitude, ellipsoidal height")
    p.add_argument("--views", type=int, default=4), p.add_argument("--grid", type=int, default=16), p.add_argument("--sse", type=float, default=0)
    p.add_argument("--viewer", choices=["cesium", "three"], default="cesium")
    p.add_argument("--out"), p.add_argument("--shot"), p.add_argument("--chromium")
    a = p.parse_args(argv)
    r = witness(a.tiles, a.reference, a.at, a.views, a.grid, a.sse, a.viewer, a.shot, a.chromium)
    if a.out:
        Path(a.out).write_text(json.dumps(r, indent=1))
    print(json.dumps({k: v for k, v in r.items() if k != "views"}))
    for v in r["views"]:
        print("  ", json.dumps({k: x for k, x in (v | {"examples": v["examples"]}).items() if k != "tiles_drawn"} | {"tiles": len(v["tiles_drawn"])}))
    return 0 if r["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
