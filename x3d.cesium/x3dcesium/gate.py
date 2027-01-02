"""Was it converted faithfully? Reads the written tileset back with its own decoder and compares with the source scene.

  every source triangle, with its identity and colour, is drawn exactly once at the leaves
  every level draws every identity, and nothing else
  content stays inside its tile's box, a child's box inside its parent's, and errors strictly fall
  the measured distance between a coarse tile and the source is at or below the error the tile declares

It does not answer "is it in the right place on Earth" or "does a viewer draw it": witness.py asks a viewer.
The reader here (struct and plain loops over the JSON) shares no code with glbio.Writer or serialize.py.
"""
from __future__ import annotations

import collections
import json
import struct
from pathlib import Path

import numpy as np

from . import lod

FMT = {5121: "B", 5123: "H", 5125: "I", 5126: "f"}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


def decode(path):
    """A tile's glb -> [(key, triangles (m, 3, 3) in the local y-up frame, colours (m, 3, 4) or None)]."""
    b = Path(path).read_bytes()
    assert b[:4] == b"glTF" and struct.unpack_from("<I", b, 8)[0] == len(b), "glb header"
    n = struct.unpack_from("<I", b, 12)[0]
    g, base = json.loads(b[20:20 + n]), 28 + n

    def acc(i):
        a = g["accessors"][i]
        v = g["bufferViews"][a["bufferView"]]
        k, w = FMT[a["componentType"]], WIDTH[a["type"]]
        x = np.array(struct.unpack_from(f"<{a['count'] * w}{k}", b, base + v["byteOffset"] + a.get("byteOffset", 0)), float).reshape(-1, w)
        return x / {"B": 255, "H": 65535}[k] if a.get("normalized") else x
    t = g["extensions"]["EXT_structural_metadata"]["propertyTables"][0]
    raw = lambda i: b[base + g["bufferViews"][i]["byteOffset"]:][:g["bufferViews"][i]["byteLength"]]    # noqa: E731

    def text(c):
        if c not in t["properties"]:
            return [""] * t["count"]
        at = struct.unpack(f"<{t['count'] + 1}I", raw(t["properties"][c]["stringOffsets"]))
        s = raw(t["properties"][c]["values"])
        return [s[p:q].decode() for p, q in zip(at, at[1:])]
    rows = list(zip(text("defPath"), text("def"), struct.unpack(f"<{t['count']}I", raw(t["properties"]["occurrence"]["values"]))))
    out = []
    for i in g["scenes"][0]["nodes"]:
        nd = g["nodes"][i]
        at = np.array(nd.get("translation", (0, 0, 0)), float)
        inst = nd.get("extensions", {}).get("EXT_mesh_gpu_instancing", {}).get("attributes")
        for p in g["meshes"][nd["mesh"]]["primitives"]:
            P = acc(p["attributes"]["POSITION"])
            C = acc(p["attributes"]["COLOR_0"]) if "COLOR_0" in p["attributes"] else None
            I = acc(p["indices"]).astype(int).reshape(-1, 3)
            if inst:
                assert "EXT_instance_features" in nd["extensions"], "instances without identity"
                for d, (x, y, z, w), s, f in zip(*(acc(inst[k]) for k in ("TRANSLATION", "ROTATION", "SCALE", "_FEATURE_ID_0"))):
                    v = P * s
                    u = np.array([x, y, z])
                    r = v + 2 * np.cross(u, np.cross(u, v) + w * v)          # quaternion on a vector, no matrix
                    out.append((rows[int(f[0])], (r + d + at)[I], None if C is None else C[I]))
            else:
                F = acc(p["attributes"]["_FEATURE_ID_0"]).ravel().astype(int)
                f = F[I]
                assert (f == f[:, :1]).all(), "a triangle with two identities"
                for k in np.unique(f[:, 0]):
                    m = f[:, 0] == k
                    out.append((rows[k], (P + at)[I[m]], None if C is None else C[I[m]]))
    return out


def source(scene):
    for o in scene.occurrences:
        for p in scene.meshes[o.mesh].prims:
            q = (p.attrs["POSITION"].astype(float) @ o.matrix[:3, :3].T + o.matrix[:3, 3])[p.index].reshape(-1, 3, 3)
            if np.linalg.det(o.matrix[:3, :3]) < 0:
                q = q[:, [0, 2, 1]]
            c = p.attrs.get("COLOR_0")
            if c is not None:
                c = (np.c_[c, np.ones(len(c))] if c.shape[1] == 3 else c)[p.index].reshape(len(q), 3, 4)
                c = c[:, [0, 2, 1]] if np.linalg.det(o.matrix[:3, :3]) < 0 else c
            yield o.key, q, c


def _match(a, b, tol):
    """Worst corner distance after pairing triangle centres (None when a triangle has no partner)."""
    cell = tol * 8
    ca, cb = a.mean(1), b.mean(1)
    grid = collections.defaultdict(list)
    for j, k in enumerate(map(tuple, np.floor(cb / cell).astype(int))):
        grid[k].append(j)
    used, worst = set(), 0.0
    off = [(x, y, z) for x in (0, -1, 1) for y in (0, -1, 1) for z in (0, -1, 1)]
    for i, k in enumerate(map(tuple, np.floor(ca / cell).astype(int))):
        best = None
        for o in off:
            for j in grid.get((k[0] + o[0], k[1] + o[1], k[2] + o[2]), ()):
                if j not in used:
                    d = min(np.abs(np.roll(b[j], r, 0) - a[i]).max() for r in range(3))      # a flipped winding never matches
                    if best is None or d < best[0]:
                        best = (d, j)
            if best and best[0] <= tol:
                break
        if best is None or best[0] > tol:
            return None
        used.add(best[1])
        worst = max(worst, best[0])
    return worst


def check(scene, out: Path, sample=400, seed=11) -> dict:
    """`sample` occurrences are compared triangle by triangle; counts, identity and area are compared for all."""
    out = Path(out)
    ts = json.loads((out / "tileset.json").read_text())
    rng = np.random.default_rng(seed)
    want = collections.defaultdict(list)
    for k, q, c in source(scene):
        want[k].append((q, c))
    extent = max(1.0, max(float(np.abs(q).max()) for v in want.values() for q, _ in v))
    tol = max(2e-5, extent * 2 ** -21)             # float32 inside a tile, and the source's own float32
    bad, levels, worst = [], [], 0.0
    say = lambda what: bad.append(what) if len(bad) < 20 else None          # noqa: E731
    fit = lambda box: (np.array([box[0], box[1], box[2]]), np.array([box[3], box[7], box[11]]))      # noqa: E731
    leaves = collections.defaultdict(list)

    def walk(t, parent, depth):
        nonlocal worst
        c, h = fit(t["boundingVolume"]["box"])
        if parent:
            pc, ph, pe = parent
            if (np.abs(c - pc) + h > ph + 1e-3).any():
                say(f"depth {depth}: a child's box leaves its parent's")
            if not t["geometricError"] < pe:
                say(f"depth {depth}: geometric error {t['geometricError']} does not fall below {pe}")
        kids = t.get("children", [])
        if not kids and t["geometricError"] != 0:
            say("a leaf with a geometric error")
        below = set()
        for k in kids:
            below |= walk(k, (c, h, t["geometricError"]), depth + 1)
        if "content" in t:
            parts = decode(out / t["content"]["uri"])
            mine = {k for k, *_ in parts}
            for _, q, _ in parts:
                z = np.stack([q[..., 0], -q[..., 2], q[..., 1]], -1)
                if (np.abs(z - c) > h + 1e-3).any():
                    say(f"{t['content']['uri']}: content leaves its box")
                    break
            if kids and mine != below:
                say(f"{t['content']['uri']}: {len(mine ^ below)} identities differ from the level below")
            if kids:
                coarse = collections.defaultdict(list)
                for k, q, _ in parts:
                    coarse[k].append(q)
                keys = sorted(coarse)
                m = 0.0
                for k in [keys[i] for i in rng.choice(len(keys), min(40, len(keys)), replace=False)]:
                    a, full = np.concatenate(coarse[k]), np.concatenate([q for q, _ in want[k]])
                    if t_cut.get(k):                         # cut occurrences are compared only inside this tile
                        zc = np.stack([full[..., 0], -full[..., 2], full[..., 1]], -1).mean(1)
                        full = full[(np.abs(zc - c) <= h + 1e-3).all(1)]
                        m = max(m, lod.one_way(a.reshape(-1, 3)[rng.integers(len(a) * 3, size=60)], np.concatenate([q for q, _ in want[k]])))
                        continue
                    m = max(m, lod.deviation(full, a, 60, int(rng.integers(1 << 30))))
                levels.append({"tile": t["content"]["uri"], "declared_m": round(t["geometricError"], 4), "measured_m": round(m, 4)})
                if m > t["geometricError"] * 1.001:
                    say(f"{t['content']['uri']}: measured error {m:.4f} m above the declared {t['geometricError']:.4f} m")
            if not kids:
                for k, q, col in parts:
                    leaves[k].append((q, col))
            return mine | below
        if not kids:
            say("an empty leaf")
        return below
    t_cut = collections.Counter()

    def count(t):
        if "children" in t:
            for c in t["children"]:
                count(c)
        else:
            for k in {k for k, *_ in decode(out / t["content"]["uri"])}:
                t_cut[k] += 1
    count(ts["root"])
    t_cut = {k: v for k, v in t_cut.items() if v > 1}
    walk(ts["root"], None, 0)
    if set(leaves) != set(want):
        say(f"identities at the leaves: {len(set(want) - set(leaves))} missing, {len(set(leaves) - set(want))} invented")
    area = lambda q: float(np.linalg.norm(np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]), axis=1).sum() / 2)     # noqa: E731
    n_src = n_out = wrong = 0
    shared = sorted(set(leaves) & set(want))
    probe = {shared[i] for i in rng.choice(len(shared), min(sample, len(shared)), replace=False)}
    budget = 60_000
    compared = 0
    for k in shared:
        a, b = np.concatenate([q for q, _ in want[k]]), np.concatenate([q for q, _ in leaves[k]])
        n_src, n_out = n_src + len(a), n_out + len(b)
        flat = lambda v: np.concatenate([np.zeros((len(q), 3, 4)) if c is None else c for q, c in v])                   # noqa: E731
        ok = len(a) == len(b) and abs(area(a) - area(b)) <= 1e-3 * max(area(a), 1e-6) + 1e-9 \
            and np.abs(a.reshape(-1, 3).mean(0) - b.reshape(-1, 3).mean(0)).max() <= 4 * tol \
            and np.abs(flat(want[k]).mean((0, 1)) - flat(leaves[k]).mean((0, 1))).max() <= 2e-4
        if ok and k in probe and (budget := budget - len(a)) > 0:
            d = _match(a, b, 4 * tol)
            compared += len(a)
            ok = d is not None
            worst = max(worst, d or 0)
        wrong += not ok
    if wrong:
        say(f"{wrong} occurrences whose leaf triangles are not the source's")
    return {"pass": not bad, "findings": bad, "identities": len(want), "occurrences_wrong": wrong, "triangles_source": n_src, "triangles_leaves": n_out,
            "triangles_compared_one_by_one": compared, "worst_corner_m": worst, "cut_occurrences": len(t_cut), "coarse_tiles": levels}
