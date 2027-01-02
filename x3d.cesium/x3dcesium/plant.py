"""Deliberate faults, written into a finished tileset. Every gate and witness must fail on the ones it claims to catch."""
from __future__ import annotations

import json
import struct
from pathlib import Path

import numpy as np

from .glbio import accessor, split


def _tiles(out):
    """(tile json, path, is leaf), root first."""
    ts = json.loads((out / "tileset.json").read_text())
    todo = [ts["root"]]
    while todo:
        t = todo.pop(0)
        if "content" in t:
            yield t, out / t["content"]["uri"], not t.get("children")
        todo += t.get("children", [])


def _save(path, g, buf):
    js = json.dumps(g, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    path.write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(js) + len(buf)) + struct.pack("<II", len(js), 0x4E4F534A) + js
                     + struct.pack("<II", len(buf), 0x004E4942) + bytes(buf))


def _patch(g, buf, i, x):
    v = g["bufferViews"][g["accessors"][i]["bufferView"]]
    data = np.ascontiguousarray(x).tobytes()
    buf[v["byteOffset"]:v["byteOffset"] + len(data)] = data


def _rotate_ids(out, leaves):
    """Every feature id moves to the next row: each row still exists, each triangle still has an id, all of them wrong."""
    for _, path, leaf in _tiles(out):
        if leaf != leaves:
            continue
        g, buf = split(path.read_bytes())
        buf = bytearray(buf)
        n = g["extensions"]["EXT_structural_metadata"]["propertyTables"][0]["count"]
        ids = [nd["extensions"]["EXT_mesh_gpu_instancing"]["attributes"]["_FEATURE_ID_0"] for nd in g["nodes"] if "extensions" in nd]
        ids += [p["attributes"]["_FEATURE_ID_0"] for m in g["meshes"] for p in m["primitives"] if "_FEATURE_ID_0" in p["attributes"]]
        for i in ids:
            _patch(g, buf, i, (accessor(g, buf, i) + 1) % n)
        _save(path, g, buf)


def _drop_instance(out):
    """The last instance of the first instanced node is drawn on top of the first one: one thing is missing, all counts agree."""
    for _, path, leaf in _tiles(out):
        g, buf = split(path.read_bytes())
        node = next((n for n in g["nodes"] if "extensions" in n), None)
        if leaf and node:
            buf = bytearray(buf)
            i = node["extensions"]["EXT_mesh_gpu_instancing"]["attributes"]["TRANSLATION"]
            x = accessor(g, buf, i).copy()
            x[-1] = x[0]
            _patch(g, buf, i, x)
            return _save(path, g, buf)
    raise ValueError("nothing is instanced in a leaf")


def _root(change):
    def go(out):
        from .place import enu_frame
        p = out / "tileset.json"
        ts = json.loads(p.read_text())
        w = json.loads((out / "scene.json").read_text())["place"]
        ts["root"]["transform"] = np.asarray(change(enu_frame, w)).T.ravel().tolist()
        p.write_text(json.dumps(ts, indent=1))
    return go


FAULTS = {
    "swap-ids": lambda out: _rotate_ids(out, True),
    "coarse-swap": lambda out: _rotate_ids(out, False),
    "drop-instance": _drop_instance,
    "height+33": _root(lambda f, w: f(w["lat"], w["lon"], w["h"] + 33)),
    "lat-lon-swap": _root(lambda f, w: f(w["lon"], w["lat"], w["h"])),
    "z-up": _root(lambda f, w: f(w["lat"], w["lon"], w["h"]) @ np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1.0]])),
}


def apply(name, out):
    FAULTS[name](Path(out))
