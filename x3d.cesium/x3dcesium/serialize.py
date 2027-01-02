"""Tile tree -> 3D Tiles 1.1. The only file that knows the format, its frame and its extensions.

Frame: glTF content is y-up; a 3D Tiles runtime turns (x, y, z) into the tile's (x, -z, y), east north up. Boxes are written
in the tile frame. Vertices are relative to the tile's own centre, which sits in the glTF node in double precision.

Identity: EXT_structural_metadata holds one row per occurrence present in the tile, keyed (defPath, def, occurrence).
Geometry drawn once is baked and merged per material, with EXT_mesh_features on its vertices. Geometry drawn several times
in the tile stays one mesh, with EXT_mesh_gpu_instancing and EXT_instance_features: one row per instance.
"""
from __future__ import annotations

import collections
import gzip
import json
from pathlib import Path

import numpy as np

from .glbio import ARRAY, ELEMENT, Writer
from .scene import Prim, Scene
from .tiler import Tile

FLIP = np.diag([-1.0, 1.0, 1.0])


def quat(r):
    """Rotation matrix -> glTF x y z w, numerically safe at every angle."""
    k = np.array([[r[0, 0] - r[1, 1] - r[2, 2], 0, 0, 0], [r[0, 1] + r[1, 0], r[1, 1] - r[0, 0] - r[2, 2], 0, 0],
                  [r[0, 2] + r[2, 0], r[1, 2] + r[2, 1], r[2, 2] - r[0, 0] - r[1, 1], 0],
                  [r[2, 1] - r[1, 2], r[0, 2] - r[2, 0], r[1, 0] - r[0, 1], r[0, 0] + r[1, 1] + r[2, 2]]]) / 3
    v = np.linalg.eigh(k)[1][:, -1]
    return v if v[3] >= 0 else -v


def trs(m):
    """(scale, quaternion) of a 3x3 with positive determinant, or None when it is sheared or flat."""
    s = np.linalg.norm(m, axis=0)
    if s.min() <= 1e-12 * s.max():
        return None
    r = m / s
    return (s, quat(r)) if np.abs(r.T @ r - np.eye(3)).max() < 1e-5 else None


def _mirrored(p: Prim) -> Prim:
    at = {k: (v @ FLIP.astype("<f4") if k in ("POSITION", "NORMAL") else v) for k, v in p.attrs.items()}
    return Prim(at, p.index.reshape(-1, 3)[:, [0, 2, 1]].ravel(), p.material)


def _unit(n):
    return (n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-20)).astype("<f4")


class _Content:
    """One tile's glb."""

    def __init__(self, scene: Scene, tile: Tile, instance_min: int, lean: bool):
        self.scene, self.w, self.lean = scene, Writer(), lean
        self.rows = sorted({i.row for i in tile.draws})
        self.row = {r: k for k, r in enumerate(self.rows)}
        self.mats, self.tex, self.ext = {}, {}, {"EXT_structural_metadata", "EXT_mesh_features"}
        self.lo, self.hi, self.instanced, self.baked = np.full(3, np.inf), np.full(3, -np.inf), 0, 0
        pts = [(i, i.mesh.points() @ i.matrix[:3, :3].T + i.matrix[:3, 3]) for i in tile.draws]
        for _, q in pts:
            self.lo, self.hi = np.minimum(self.lo, q.min(0)), np.maximum(self.hi, q.max(0))
        self.center = (self.lo + self.hi) / 2
        groups = collections.defaultdict(list)
        for i in tile.draws:
            groups[(i.mesh.key, bool(np.linalg.det(i.matrix[:3, :3]) < 0))].append(i)
        bake = []
        for (_, mirror), its in groups.items():
            parts = [trs(i.matrix[:3, :3] @ (FLIP if mirror else np.eye(3))) for i in its]
            ok = [(i, t) for i, t in zip(its, parts) if t is not None]
            if len(ok) >= instance_min:
                self._instances(ok, mirror)
                bake += [i for i, t in zip(its, parts) if t is None]
            else:
                bake += its
        self._baked(bake)
        self._table()

    def material(self, i):
        if i < 0:
            return None
        if i not in self.mats:
            m = json.loads(json.dumps(self.scene.materials[i]))

            def fix(x):
                if isinstance(x, dict):
                    for k, v in x.items():
                        if k.endswith("Texture") and isinstance(v, dict) and "index" in v:
                            v["index"] = self.texture(v["index"])
                        fix(v)
            fix(m)
            m.pop("extras", None)
            self.ext |= set(m.get("extensions", {}))
            if "KHR_texture_transform" in json.dumps(m):
                self.ext.add("KHR_texture_transform")
            self.w.g.setdefault("materials", []).append(m)
            self.mats[i] = len(self.w.g["materials"]) - 1
        return self.mats[i]

    def texture(self, i):
        if i not in self.tex:
            t, g = self.scene.textures[i], self.w.g
            g.setdefault("images", []).append({"bufferView": self.w.view(t["image"]), "mimeType": t["mime"]})
            g.setdefault("samplers", []).append(t["sampler"])
            g.setdefault("textures", []).append({"source": len(g["images"]) - 1, "sampler": len(g["samplers"]) - 1})
            self.tex[i] = len(g["textures"]) - 1
        return self.tex[i]

    def _names(self, p):
        textured = p.material >= 0 and "Texture" in json.dumps(self.scene.materials[p.material])
        return tuple(k for k in sorted(p.attrs) if not (self.lean and k == "TEXCOORD_0" and not textured))

    def _prim(self, at, idx, material, features=None):
        w, out = self.w, {}
        for k, v in at.items():
            if k == "COLOR_0":
                out[k] = w.accessor(np.round(np.clip(np.c_[v, np.ones(len(v))] if v.shape[1] == 3 else v, 0, 1) * 65535).astype("<u2"), ARRAY, True)
            else:
                out[k] = w.accessor(v.astype("<f4"), ARRAY, bounds=k == "POSITION")
        p = {"attributes": out}
        if features is not None:
            out["_FEATURE_ID_0"] = w.accessor(features.astype("<f4"), ARRAY)
            p["extensions"] = {"EXT_mesh_features": {"featureIds": [{"featureCount": len(self.rows), "attribute": 0, "propertyTable": 0}]}}
        p["indices"] = w.accessor(idx.astype("<u2" if len(next(iter(at.values()))) <= 65535 else "<u4"), ELEMENT)
        m = self.material(material)
        if m is not None:
            p["material"] = m
        return p

    def _instances(self, its, mirror):
        w = self.w
        prims = [_mirrored(p) if mirror else p for p in its[0][0].mesh.prims]
        w.g["meshes"].append({"primitives": [self._prim({k: p.attrs[k] for k in self._names(p)}, p.index, p.material) for p in prims]})
        t = np.array([i.matrix[:3, 3] - self.center for i, _ in its], "<f4")
        q = np.array([q for _, (_, q) in its], "<f4")
        s = np.array([s for _, (s, _) in its], "<f4")
        f = np.array([self.row[i.row] for i, _ in its], "<f4")
        at = {"TRANSLATION": w.accessor(t), "ROTATION": w.accessor(q), "SCALE": w.accessor(s), "_FEATURE_ID_0": w.accessor(f)}
        w.node(mesh=len(w.g["meshes"]) - 1, translation=self.center.tolist(), extensions={
            "EXT_mesh_gpu_instancing": {"attributes": at},
            "EXT_instance_features": {"featureIds": [{"featureCount": len(self.rows), "attribute": 0, "propertyTable": 0}]}})
        self.ext |= {"EXT_mesh_gpu_instancing", "EXT_instance_features"}
        self.w.g["extensionsRequired"] = ["EXT_mesh_gpu_instancing"]
        self.instanced += len(its)

    def _baked(self, its):
        groups = {}
        for i in its:
            m = i.matrix[:3, :3]
            flip = np.linalg.det(m) < 0
            nm = np.linalg.pinv(m).T
            for p in i.mesh.prims:
                names = self._names(p)
                g = groups.setdefault((p.material, names, p.attrs["COLOR_0"].shape[1] if "COLOR_0" in names else 0),
                                      {"at": collections.defaultdict(list), "i": [], "f": [], "n": 0})
                for k in names:
                    v = p.attrs[k]
                    g["at"][k].append((v @ m.T + (i.matrix[:3, 3] - self.center)).astype("<f4") if k == "POSITION" else _unit(v @ nm.T) if k == "NORMAL" else v)
                idx = p.index.reshape(-1, 3)[:, [0, 2, 1]].ravel() if flip else p.index
                n = len(p.attrs["POSITION"])
                g["i"].append(idx.astype(np.int64) + g["n"])
                g["f"].append(np.full(n, self.row[i.row]))
                g["n"] += n
        if groups:
            self.w.g["meshes"].append({"primitives": [self._prim({k: np.concatenate(v) for k, v in g["at"].items()}, np.concatenate(g["i"]), key[0],
                                                                 np.concatenate(g["f"])) for key, g in groups.items()]})
            self.w.node(mesh=len(self.w.g["meshes"]) - 1, translation=self.center.tolist())
        self.baked = len(its)

    def _table(self):
        occ = [self.scene.occurrences[r] for r in self.rows]
        text = {"defPath": [o.def_path for o in occ], "def": [o.def_ for o in occ], "x3dType": [o.x3d_type for o in occ]}
        for c in self.scene_columns(self.scene):
            text[c] = [o.meta.get(c, "") for o in occ]
        props, table = {}, {}
        for name, values in text.items():
            enc = [v.encode() for v in values]
            if not any(enc):
                continue                       # an all-blank column needs an empty bufferView, which glTF forbids
            props[name] = {"type": "STRING"}
            table[name] = {"values": self.w.view(b"".join(enc)),
                           "stringOffsets": self.w.view(np.cumsum([0] + [len(e) for e in enc]).astype("<u4").tobytes())}
        props["occurrence"] = {"type": "SCALAR", "componentType": "UINT32"}
        table["occurrence"] = {"values": self.w.view(np.array([o.occurrence for o in occ], "<u4").tobytes())}
        self.w.g["extensions"] = {"EXT_structural_metadata": {
            "schema": {"id": "x3d_identity", "name": "X3D scene graph identity", "classes": {"x3dNode": {"properties": props}}},
            "propertyTables": [{"name": "x3dNodes", "class": "x3dNode", "count": len(occ), "properties": table}]}}

    @staticmethod
    def scene_columns(scene):
        if not hasattr(scene, "_columns"):
            count = collections.Counter(c for o in scene.occurrences for c, v in o.meta.items() if v)
            keep = [c for c, _ in count.most_common(48)]
            for c in list(count)[48:] if len(count) > 48 else []:
                scene.dropped["metadata column past 48"] += 1
            scene._columns = [c for c in count if c in keep and c not in ("defPath", "def", "x3dType", "occurrence")]
        return scene._columns

    def bytes(self):
        self.w.g["extensionsUsed"] = sorted(self.ext)
        return self.w.bytes()


def _box(lo, hi):
    """y-up bounds -> 3D Tiles box, z-up."""
    c, h = (lo + hi) / 2, np.maximum((hi - lo) / 2, 1e-4)
    h = h * (1 + 1e-6) + 1e-5                                    # float32 vertices may round outwards
    return [float(v) for v in (c[0], -c[2], c[1], h[0], 0, 0, 0, h[2], 0, 0, 0, h[1])]


def write(scene: Scene, root: Tile, diag: float, frame, out: Path, *, instance_min=2, lean=False, place=None, name="scene"):
    """Write tileset.json, tiles/*.glb and scene.json (viewpoints, sensors, index). Returns counts for the receipt."""
    out = Path(out)
    (out / "tiles").mkdir(parents=True, exist_ok=True)
    for old in (out / "tiles").glob("*.glb"):
        old.unlink()
    stats = collections.Counter()

    def put(t: Tile):
        kids = [put(c) for c in t.children]
        lo, hi = np.full(3, np.inf), np.full(3, -np.inf)
        for _, (a, b) in kids:
            lo, hi = np.minimum(lo, a), np.maximum(hi, b)
        d = {"boundingVolume": {}, "geometricError": t.error, "refine": "REPLACE"}
        if t.draws:
            c = _Content(scene, t, instance_min, lean)
            data = c.bytes()
            (out / "tiles" / f"{t.name}.glb").write_bytes(data)
            d["content"] = {"uri": f"tiles/{t.name}.glb"}
            lo, hi = np.minimum(lo, c.lo), np.maximum(hi, c.hi)
            stats.update(tiles_with_content=1, bytes=len(data), gzip_bytes=len(gzip.compress(data, 9, mtime=0)),
                         draw_calls=sum(len(m["primitives"]) for m in c.w.g["meshes"]), instanced=c.instanced, baked=c.baked)
            if not t.children:
                stats.update(leaf_bytes=len(data), leaf_gzip_bytes=len(gzip.compress(data, 9, mtime=0)), leaves=1,
                             leaf_draw_calls=sum(len(m["primitives"]) for m in c.w.g["meshes"]))
        d["boundingVolume"]["box"] = _box(lo, hi)
        if kids:
            d["children"] = [k for k, _ in kids]
        stats["tiles"] += 1
        return d, (lo, hi)
    tree, _ = put(root)
    tree["transform"] = [float(v) for v in np.asarray(frame).T.ravel()]
    # drawn nothing at all, a viewer is off by the whole scene; 2x keeps it above the root's own error
    ts = {"asset": {"version": "1.1", "generator": "x3d.cesium 1"}, "geometricError": max(diag, 2 * root.error), "root": tree,
          "extras": {"x3d": name, "scene": "scene.json"}}
    (out / "tileset.json").write_text(json.dumps(ts, indent=1))
    index = []
    for o in scene.occurrences:
        q = scene.meshes[o.mesh].points()
        lo, hi = q.min(0), q.max(0)
        c = (o.matrix @ [*(lo + hi) / 2, 1])[:3]
        r = float(np.linalg.norm((hi - lo) / 2) * np.linalg.norm(o.matrix[:3, :3], 2))
        index.append([o.def_path, o.def_, o.occurrence, *(round(float(v), 4) for v in (*c, r))])
    side = {"schema": "x3d.loom/cesium-scene/1", "title": scene.head.get("title", name), "source": name, "place": place,
            "frame": "x east, y up, z south, metres, origin at the tileset root", "viewpoints": scene.viewpoints, "sensors": scene.sensors,
            "dropped": dict(scene.dropped), "columns": ["defPath", "def", "occurrence", "x", "y", "z", "radius"], "index": index}
    (out / "scene.json").write_text(json.dumps(side, separators=(",", ":")))
    return dict(stats)
