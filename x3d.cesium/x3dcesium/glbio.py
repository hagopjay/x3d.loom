"""glb bytes in and out. numpy only. Everything the builder writes goes through Writer; the gate has its own reader."""
from __future__ import annotations

import json
import struct

import numpy as np

DT = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
CT = {"int8": 5120, "uint8": 5121, "int16": 5122, "uint16": 5123, "uint32": 5125, "float32": 5126}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
TYPE = {1: "SCALAR", 2: "VEC2", 3: "VEC3", 4: "VEC4"}
ARRAY, ELEMENT = 34962, 34963


class Refused(ValueError):
    """The input holds something this bridge would have to drop or guess. It says what, and stops."""


def split(data: bytes):
    if len(data) < 20 or data[:4] != b"glTF":
        raise Refused("not a binary glTF file")
    total, n = struct.unpack_from("<I", data, 8)[0], struct.unpack_from("<I", data, 12)[0]
    if total != len(data):
        raise Refused(f"the glb header says {total} bytes, the file has {len(data)}")
    return json.loads(data[20:20 + n]), data[28 + n:]


def accessor(g, buf, i):
    """(count, components) as stored, with byteStride honoured."""
    a = g["accessors"][i]
    if "sparse" in a or "bufferView" not in a or "extensions" in g["bufferViews"][a["bufferView"]]:
        raise Refused("sparse or compressed accessor: build tiles first, compress the tiles afterwards")
    v = g["bufferViews"][a["bufferView"]]
    dt, n = np.dtype(DT[a["componentType"]]), NC[a["type"]]
    off, row = v.get("byteOffset", 0) + a.get("byteOffset", 0), dt.itemsize * n
    step = v.get("byteStride", row)
    raw = np.lib.stride_tricks.as_strided(np.frombuffer(buf, np.uint8, step * (a["count"] - 1) + row, off), (a["count"], row), (step, 1))
    return np.ascontiguousarray(raw).view(dt).reshape(a["count"], n)


def as_float(g, i, x):
    """Normalised integers as the floats they stand for."""
    if x.dtype.kind == "f":
        return x.astype("<f4")
    if not g["accessors"][i].get("normalized"):
        return x.astype("<f4")
    return np.maximum(x / np.iinfo(x.dtype).max, -1).astype("<f4")


class Writer:
    def __init__(self, generator="x3d.cesium"):
        self.bin, self.g = bytearray(), {"asset": {"version": "2.0", "generator": generator}, "scene": 0, "scenes": [{"nodes": []}],
                                         "nodes": [], "meshes": [], "accessors": [], "bufferViews": []}

    def view(self, data: bytes, target=None, stride=None):
        self.bin.extend(b"\0" * (-len(self.bin) % 8))
        v = {"buffer": 0, "byteOffset": len(self.bin), "byteLength": len(data)}
        if stride:
            v["byteStride"] = stride
        if target:
            v["target"] = target
        self.bin.extend(data)
        self.g["bufferViews"].append(v)
        return len(self.g["bufferViews"]) - 1

    def accessor(self, x, target=None, normalized=False, bounds=False):
        x = np.ascontiguousarray(x if x.ndim == 2 else x[:, None])
        a = {"bufferView": self.view(x.tobytes(), target), "componentType": CT[x.dtype.name], "count": len(x), "type": TYPE[x.shape[1]]}
        if normalized:
            a["normalized"] = True
        if bounds:
            a["min"], a["max"] = x.min(0).tolist(), x.max(0).tolist()
        self.g["accessors"].append(a)
        return len(self.g["accessors"]) - 1

    def node(self, **d):
        self.g["nodes"].append(d)
        self.g["scenes"][0]["nodes"].append(len(self.g["nodes"]) - 1)

    def bytes(self) -> bytes:
        self.bin.extend(b"\0" * (-len(self.bin) % 4))
        self.g["buffers"] = [{"byteLength": len(self.bin)}]
        js = json.dumps({k: v for k, v in self.g.items() if v != []}, separators=(",", ":")).encode()
        js += b" " * (-len(js) % 4)
        return (struct.pack("<III", 0x46546C67, 2, 28 + len(js) + len(self.bin)) + struct.pack("<II", len(js), 0x4E4F534A) + js
                + struct.pack("<II", len(self.bin), 0x004E4942) + bytes(self.bin))
