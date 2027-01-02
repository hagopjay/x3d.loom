"""The neutral scene: unique meshes, and one occurrence per drawn Shape with its identity. Two doors in.

    read(path)      .x3d  straight from the X3D file, through x3d_mcp's parser and geometry readers (set X3D_MCP)
                    .glb  what x3d-blender-io exports, identity in node extras (x3d_def, x3d_def_path, *_metadata)

Frame: metres, +x east, +y up, +z south: X3D's own, glTF's own, and GeoLocation's local frame. Nothing is turned here.

Identity of an occurrence is (defPath, def, occurrence). A DEF path alone is not unique (USE, or unnamed Shapes under one
DEF), so `occurrence` counts repeats in document order. What a door cannot carry is counted in `scene.dropped`, and
anything that would make the picture wrong in silence (skins, morphs, compressed input) raises Refused.
"""
from __future__ import annotations

import collections
import hashlib
import json
import mimetypes
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .glbio import Refused, accessor, as_float, split

KEEP = ("POSITION", "NORMAL", "TEXCOORD_0", "COLOR_0")
IFC = {"GlobalId": "globalId", "class": "ifcClass", "Name": "name", "Status": "status", "Surface": "surface", "Role": "role"}
MAX_META = 48


@dataclass
class Prim:
    attrs: dict                    # name -> float32 (n, k)
    index: np.ndarray              # uint32 (3m,)
    material: int                  # into Scene.materials, -1 for none


@dataclass
class Mesh:
    prims: list
    key: str = ""

    def __post_init__(self):
        h = hashlib.sha1()
        for p in self.prims:
            h.update(str((p.material, sorted(p.attrs))).encode())
            for k in sorted(p.attrs):
                h.update(p.attrs[k].tobytes())
            h.update(p.index.tobytes())
        self.key = h.hexdigest()[:16]

    @property
    def triangles(self):
        return sum(len(p.index) for p in self.prims) // 3

    def points(self):
        return np.concatenate([p.attrs["POSITION"] for p in self.prims])


@dataclass
class Occurrence:
    matrix: np.ndarray             # 4x4, float64, local frame of the scene
    mesh: str                      # key into Scene.meshes
    def_path: str
    def_: str
    x3d_type: str
    meta: dict                     # column id -> text
    occurrence: int = 0

    @property
    def key(self):
        return (self.def_path, self.def_, self.occurrence)


@dataclass
class Scene:
    meshes: dict = field(default_factory=dict)
    occurrences: list = field(default_factory=list)
    materials: list = field(default_factory=list)   # glTF material JSON, texture indices into Scene.textures
    textures: list = field(default_factory=list)    # {"sampler": {...}, "image": bytes, "mime": str}
    viewpoints: list = field(default_factory=list)  # {name, position, orientation (axis angle), fov, center}
    sensors: list = field(default_factory=list)     # {def, type, path, description, url}
    dropped: collections.Counter = field(default_factory=collections.Counter)
    geo: tuple | None = None                        # (lat, lon, h) of a GeoLocation in the file
    head: dict = field(default_factory=dict)

    def add_mesh(self, prims):
        m = Mesh(prims)
        self.meshes.setdefault(m.key, m)
        return m.key

    def finish(self):
        if not self.occurrences:
            raise Refused("the scene draws no triangles")
        seen = collections.Counter()
        for o in self.occurrences:
            o.occurrence = seen[(o.def_path, o.def_)]
            seen[(o.def_path, o.def_)] += 1
        return self


def read(path, **kw) -> Scene:
    path = Path(path)
    s = read_glb(path.read_bytes()) if path.suffix.lower() == ".glb" else read_x3d(path, **kw)
    return s.finish()


# ------------------------------------------------------------------------------------------------ metadata -> columns
def _ident(text):
    text = re.sub(r"\W+", "_", text).strip("_") or "_"
    return "_" + text if text[0].isdigit() else text


def _bare(v):
    """MFString text '"a"' is the string a; lists stay lists."""
    v = str(v).strip()
    parts = re.findall(r'"((?:[^"\\]|\\.)*)"', v)
    return ", ".join(re.sub(r"\\(.)", r"\1", p) for p in parts) if parts else v


def columns(trees) -> dict:
    """Metadata trees [(name, text | [children])], outermost ancestor first, as {column: text}; the nearest owner wins."""
    out = {}

    def put(name, value, prefix, ifc):
        if isinstance(value, list):
            if ifc and prefix:
                out["pset"] = name
            for n, v in value:
                put(n, v, (prefix + [name]) if name else prefix, ifc)
        elif ifc and name in IFC:
            out[IFC[name]] = value
        else:
            out[_ident("_".join(prefix + [name]))] = value
    for name, value in trees:
        put(name, value, [], name == "IFC")
    return out


def _tree_from_extras(md):
    v = md.get("value")
    return (md.get("name", ""), [_tree_from_extras(c) for c in v if isinstance(c, dict)] if isinstance(v, list) and any(isinstance(c, dict) for c in v)
            else _bare(v if v is not None else ""))


# ------------------------------------------------------------------------------------------------ door 1: glb
def _local(n):
    if "matrix" in n:
        return np.array(n["matrix"], float).reshape(4, 4).T
    x, y, z, w = n.get("rotation", (0, 0, 0, 1))
    m = np.eye(4)
    m[:3, :3] = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                          [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                          [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]) * np.array(n.get("scale", (1, 1, 1)), float)
    m[:3, 3] = n.get("translation", (0, 0, 0))
    return m


def _axis_angle(r):
    """Rotation matrix -> X3D (x y z angle)."""
    c = np.clip((np.trace(r) - 1) / 2, -1, 1)
    a = float(np.arccos(c))
    if a < 1e-9:
        return [0.0, 0.0, 1.0, 0.0]
    if np.pi - a < 1e-6:
        b = (r + np.eye(3)) / 2
        v = b[int(np.argmax(np.diag(b)))]
        v = v / np.linalg.norm(v)
    else:
        v = np.array([r[2, 1] - r[1, 2], r[0, 2] - r[2, 0], r[1, 0] - r[0, 1]]) / (2 * np.sin(a))
    return [*map(float, v), a]


def read_glb(data: bytes) -> Scene:
    g, buf = split(data)
    s = Scene()
    used = set(g.get("extensionsRequired", [])) - {"KHR_materials_unlit", "KHR_texture_transform", "KHR_lights_punctual"}
    if used:
        raise Refused(f"the glb requires {sorted(used)}: build tiles from the uncompressed export")
    if g.get("skins"):
        raise Refused("skinned meshes do not survive tiling (an HAnim figure belongs in a Model beside the tileset)")
    if g.get("animations"):
        s.dropped["glTF animation (tiles are static)"] += len(g["animations"])
    s.materials = json.loads(json.dumps(g.get("materials", [])))
    for t in g.get("textures", []):
        if "source" not in t:
            raise Refused(f"texture with only an extension source {list(t.get('extensions', {}))}")
        im = g["images"][t["source"]]
        if "bufferView" not in im:
            raise Refused("image by uri: export the glb with images inside")
        v = g["bufferViews"][im["bufferView"]]
        o = v.get("byteOffset", 0)
        s.textures.append({"sampler": g["samplers"][t["sampler"]] if "sampler" in t else {}, "image": bytes(buf[o:o + v["byteLength"]]),
                           "mime": im["mimeType"]})
    cache = {}

    def mesh(i):
        if i not in cache:
            prims = []
            for p in g["meshes"][i]["primitives"]:
                if p.get("mode", 4) != 4:
                    s.dropped["lines or points"] += 1
                    continue
                if p.get("targets"):
                    raise Refused("morph targets do not survive tiling")
                if p.get("extensions"):
                    raise Refused(f"primitive extension {sorted(p['extensions'])}: build tiles from the uncompressed export")
                at = {k: as_float(g, a, accessor(g, buf, a)) for k, a in p["attributes"].items() if k in KEEP}
                for k in set(p["attributes"]) - set(KEEP):
                    s.dropped[f"vertex attribute {k}"] += 1
                n = len(at["POSITION"])
                idx = accessor(g, buf, p["indices"]).ravel().astype("<u4") if "indices" in p else np.arange(n, dtype="<u4")
                prims.append(Prim(at, idx, p.get("material", -1)))
            cache[i] = s.add_mesh(prims) if prims else None
        return cache[i]

    def walk(i, parent, ident, trees, depth=0):
        if depth > 512:
            raise Refused("node tree deeper than 512")
        n = g["nodes"][i]
        m, ex = parent @ _local(n), n.get("extras", {}) or {}
        if "x3d_def" in ex or "x3d_def_path" in ex:
            ident = (str(ex.get("x3d_def_path") or ex.get("x3d_def", "")), str(ex.get("x3d_def", "")), str(ex.get("x3d_type", "")))
        trees = trees + [_tree_from_extras(ex[k]) for k in ("x3d_transform_metadata", "x3d_metadata") if isinstance(ex.get(k), dict)]
        if "mesh" in n:
            if "EXT_mesh_gpu_instancing" in n.get("extensions", {}):
                raise Refused("already instanced input: build from the plain export, identity of each instance is gone here")
            k = mesh(n["mesh"])
            if k:
                s.occurrences.append(Occurrence(m, k, *ident, columns(trees)))
        if "camera" in n:
            cam = g["cameras"][n["camera"]].get("perspective", {})
            s.viewpoints.append({"name": ex.get("x3d_viewpoint_description") or n.get("name", ""), "position": m[:3, 3].tolist(),
                                 "orientation": _axis_angle(m[:3, :3] / np.linalg.norm(m[:3, :3], axis=0)), "fov": cam.get("yfov", 0.7854)})
        if "KHR_lights_punctual" in n.get("extensions", {}):
            s.dropped["light (Cesium lights tiles with the sun)"] += 1
        for c in n.get("children", []):
            walk(c, m, ident, trees, depth + 1)
    for r in g["scenes"][g.get("scene", 0)]["nodes"]:
        walk(r, np.eye(4), ("", "", ""), [])
    return s


# ------------------------------------------------------------------------------------------------ door 2: X3D
def _x3d_mcp():
    try:
        from x3d_mcp.usd import x3d_doc, x3d_geometry
    except ImportError:
        root = os.environ.get("X3D_MCP", str(Path(__file__).resolve().parents[3] / "x3d_mcp"))
        if not (Path(root) / "src" / "x3d_mcp" / "usd" / "x3d_geometry.py").is_file():
            raise Refused("reading .x3d needs x3d_mcp (and lxml): set X3D_MCP to a checkout, or give the glb") from None
        sys.path.insert(0, str(Path(root) / "src"))
        from x3d_mcp.usd import x3d_doc, x3d_geometry
    return x3d_doc, x3d_geometry


def _rot(v):
    a = np.asarray(v[:3], float)
    a = a / (np.linalg.norm(a) or 1)
    x, y, z = a
    k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    m = np.eye(4)
    m[:3, :3] = np.eye(3) + np.sin(v[3]) * k + (1 - np.cos(v[3])) * k @ k
    return m


def _shift(v):
    m = np.eye(4)
    m[:3, 3] = v
    return m


def _transform(e):
    c, so = e.vec("center", (0, 0, 0)), _rot(e.vec("scaleOrientation", (0, 0, 1, 0)))
    return (_shift(e.vec("translation", (0, 0, 0))) @ _shift(c) @ _rot(e.vec("rotation", (0, 0, 1, 0))) @ so
            @ np.diag([*e.vec("scale", (1, 1, 1)), 1.0]) @ so.T @ _shift(-np.asarray(c)))


def _linear(c):
    c = np.asarray(c, float)
    return np.where(c <= 0.04045, c / 12.92, ((np.maximum(c, 0) + 0.055) / 1.055) ** 2.4)


PLACED = {"Transform", "HAnimJoint", "HAnimHumanoid", "HAnimSite", "CADPart"}
GROUPS = {"Group", "StaticGroup", "Anchor", "Billboard", "Collision", "CADAssembly", "CADLayer", "CADFace", "HAnimSegment", "Inline", "Switch",
          "LOD", "ViewpointGroup", "PickableGroup", "GeoLocation"} | PLACED
QUIET = {"WorldInfo", "NavigationInfo", "Background", "Shape", "TimeSensor", "TouchSensor", "Viewpoint", "GeoViewpoint"}
SIDES = {"PhysicalMaterial": ("baseColor", "baseTexture"), "Material": ("diffuseColor", "diffuseTexture"), "UnlitMaterial": ("emissiveColor", "emissiveTexture")}


def read_x3d(path, content=None) -> Scene:
    x3d_doc, x3d_geometry = _x3d_mcp()
    path = Path(path)
    s = Scene()
    drop = lambda what: s.dropped.update([what])                        # noqa: E731
    doc = x3d_doc.Document(content if content is not None else path.read_bytes(), path.resolve().parent, drop)
    s.head = dict(doc.head)
    unit = doc.units.get("length", 1.0)
    meshes, looks, alike = {}, {}, {}

    def texture(t):
        data, file = doc._file(t.a.get("url"), doc.scope, "ImageTexture") if t.tag == "ImageTexture" else (None, None)
        if t.tag != "ImageTexture":
            drop(f"{t.tag} as a texture")
        if data is None:
            return None
        wrap = lambda f: 10497 if t.flag(f, True) else 33071            # noqa: E731
        s.textures.append({"sampler": {"magFilter": 9729, "minFilter": 9987, "wrapS": wrap("repeatS"), "wrapT": wrap("repeatT")}, "image": data,
                           "mime": mimetypes.guess_type(file.name)[0] or "image/png"})
        return {"index": len(s.textures) - 1}

    def look(app, solid):
        """An Appearance as a glTF material. Material colours are sRGB numbers, PhysicalMaterial colours linear (x3d_mcp's rule)."""
        m = next((k for k in app.kids if k.tag in SIDES), None) if app is not None else None
        tex = next((k for k in app.kids if k.role == "texture"), None) if app is not None else None
        ident = (app.uid if app is not None else 0, solid)
        if ident in looks:
            return looks[ident]
        out = {"name": (app.name if app is not None else "") or (m.name if m else "") or "unlit", "doubleSided": not solid}
        pbr = out["pbrMetallicRoughness"] = {"metallicFactor": 0.0, "roughnessFactor": 1.0}
        color, alpha = (1.0, 1.0, 1.0), 1.0
        if m is None or m.tag == "UnlitMaterial":
            out["extensions"] = {"KHR_materials_unlit": {}}
        if m is not None:
            name, slot = SIDES[m.tag]
            color = m.vec(name, {"Material": (0.8, 0.8, 0.8)}.get(m.tag, (1, 1, 1)))
            color = color if m.tag == "PhysicalMaterial" else _linear(color)
            alpha = 1 - m.num("transparency", 0.0)
            if m.tag == "PhysicalMaterial":
                pbr["metallicFactor"], pbr["roughnessFactor"] = m.num("metallic", 1.0), m.num("roughness", 1.0)
            elif m.tag == "Material":
                pbr["roughnessFactor"] = float(np.sqrt(2 / (2 + 128 * m.num("shininess", 0.2))))
            if m.tag != "UnlitMaterial":
                e = m.vec("emissiveColor", (0, 0, 0))
                e = e if m.tag == "PhysicalMaterial" else _linear(e)
                if np.any(np.asarray(e) > 0):
                    out["emissiveFactor"] = np.clip(e, 0, 1).tolist()
            for k in m.kids:
                if k.role == slot:
                    tex = k
                elif k.role.endswith("Texture"):
                    drop(f"{m.tag} {k.role}")
        pbr["baseColorFactor"] = [*np.clip(color, 0, 1).astype(float).tolist(), float(alpha)]
        if alpha < 1:
            out["alphaMode"] = "BLEND"
        t = texture(tex) if tex is not None else None
        if t:
            pbr["baseColorTexture"] = t
            if m is not None and m.tag == "Material":                    # X3D 4: the texture modulates the material colour
                pbr["baseColorFactor"][:3] = [1.0, 1.0, 1.0] if "diffuseColor" not in m.a else pbr["baseColorFactor"][:3]
        same = json.dumps({k: v for k, v in out.items() if k != "name"}, sort_keys=True)     # per-Shape copies of one look: one material
        if same not in alike:
            s.materials.append(out)
            alike[same] = len(s.materials) - 1
        looks[ident] = alike[same]
        return looks[ident]

    def mesh(shape):
        app, geo = shape.kid("appearance"), shape.kid("geometry")
        if geo is None:
            return None
        ident = (geo.uid, app.uid if app is not None else 0)
        if ident not in meshes:
            m = x3d_geometry.read(geo, drop)
            if m is None or not len(m.tris):
                meshes[ident] = None
            else:
                corner = [m.points[m.tris.ravel()], m.normals.reshape(-1, 3)]
                names = ["POSITION", "NORMAL"]
                if m.uvs is not None:
                    uv = m.uvs.reshape(-1, 2).copy()
                    uv[:, 1] = 1 - uv[:, 1]                                # X3D t runs up, glTF v runs down
                    corner.append(uv), names.append("TEXCOORD_0")
                if m.colors is not None:
                    c = m.colors.reshape(len(m.tris) * 3, -1)
                    corner.append(np.c_[c, np.ones(len(c))] if c.shape[1] == 3 else c), names.append("COLOR_0")
                corner = [c.astype("<f4") + 0.0 for c in corner]            # + 0.0 turns -0 into 0, so equal corners weld
                _, first, inverse = np.unique(np.concatenate(corner, 1), axis=0, return_index=True, return_inverse=True)
                meshes[ident] = s.add_mesh([Prim({n: c[first] for n, c in zip(names, corner)}, inverse.ravel().astype("<u4"), look(app, m.solid))])
        return meshes[ident]

    def tree(el):
        kids = [k for k in el.kids if k.tag.startswith("Metadata")]
        return (el.a.get("name", ""), [tree(k) for k in kids] if el.tag == "MetadataSet" else _bare(el.a.get("value", "")))

    def walk(el, m, path, trees, depth=0):
        if depth > 400:
            raise Refused("scene nested deeper than 400")
        if el.tag not in GROUPS and el.tag not in QUIET:
            if not el.tag.startswith("Metadata"):
                drop(f"{el.tag} (not drawn in tiles)")
            return
        if el.name:
            path = path + [el.name]
        trees = trees + [tree(k) for k in el.kids if k.tag.startswith("Metadata")]
        if el.tag == "Viewpoint":
            p = (m @ [*el.vec("position", (0, 0, 10)), 1])[:3]
            r = m[:3, :3] / np.linalg.norm(m[:3, :3], axis=0) @ _rot(el.vec("orientation", (0, 0, 1, 0)))[:3, :3]
            s.viewpoints.append({"name": el.a.get("description") or el.name, "def": el.name, "position": p.tolist(), "orientation": _axis_angle(r),
                                 "fov": el.num("fieldOfView", 0.7854), "center": (m @ [*el.vec("centerOfRotation", (0, 0, 0)), 1])[:3].tolist()})
        elif el.tag == "TouchSensor" or el.tag == "Anchor":
            scope = path[:-1] if el.tag == "TouchSensor" and el.name else path
            s.sensors.append({"def": el.name, "type": el.tag, "path": "/".join(scope), "description": el.a.get("description", ""),
                              **({"url": x3d_doc.strings(el.a.get("url"))} if el.tag == "Anchor" else {})})
        elif el.tag == "GeoLocation":
            if s.geo or depth != 1:
                raise Refused("one GeoLocation, at the root: several places on Earth are several tilesets")
            system = [w for w in re.split(r'[\s"]+', el.a.get("geoSystem", "GD WE")) if w]
            if system[:1] != ["GD"] or any(w not in ("GD", "WE", "latitude_first", "longitude_first") for w in system):
                raise Refused(f"geoSystem {system}: only GD on the WGS84 ellipsoid (WE) is read")
            c = el.nums("geoCoords", "0 0 0")
            s.geo = (float(c[1]), float(c[0]), float(c[2])) if "longitude_first" in system else tuple(map(float, c))
        if el.tag == "Shape":
            k = mesh(el)
            if k:
                s.occurrences.append(Occurrence(m, k, "/".join(path), path[-1] if path else "", el.tag, columns(trees)))
            return
        if el.tag in PLACED:
            m = m @ _transform(el)
        kids = el.kids
        if el.tag == "Switch":
            i = int(el.num("whichChoice", -1))
            shown = [k for k in kids if not k.tag.startswith("Metadata")]
            kids = shown[i:i + 1] if i >= 0 else []
        elif el.tag == "LOD":
            kids = [k for k in kids if not k.tag.startswith("Metadata")][:1]   # the finest level; the tiler makes its own
        elif el.tag == "Billboard":
            drop("Billboard (drawn in its authored pose)")
        for k in kids:
            walk(k, m, path, trees, depth + 1)
    if unit != 1.0:
        drop(f"length unit {unit} baked into the coordinates")
    for k in doc.scene.kids:
        walk(k, np.diag([unit, unit, unit, 1.0]), [], [], 1)
    for a, _, b, f in doc.routes:
        if b.tag in PLACED:
            drop("ROUTE into a Transform (tiles are static)")
    return s
