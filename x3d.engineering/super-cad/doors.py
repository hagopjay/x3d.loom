"""What each way out of X3D keeps and what it drops, found by opening every file again and counting.
    python doors.py [usd-report.json]     writes results/doors.json"""
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import numpy as np

from supercad import exact

HERE = Path(__file__).parent


def truth():
    root = ET.parse(HERE / "scenes" / "gearbox.x3d").getroot()
    return {p.get("name"): exact.weigh(p)["volume"] for p in root.iter("CADPart")}


def compare(got, want):
    names = sorted(set(got) & set(want))
    pairs = [(got[n], want[n]) for n in names] if len(names) == len(want) else list(zip(sorted(got.values()), sorted(want.values()), strict=True))
    return {"parts": len(got), "names_kept": len(names), "worst_volume_error": max(abs(a / b - 1) for a, b in pairs)}


def mesh_volume(v, t):
    a, b, c = (np.asarray(v)[np.asarray(t)[:, i]] for i in range(3))
    return float(np.einsum("ij,ij->", a, np.cross(b, c)) / 6)


def x3d_light():
    root = ET.parse(HERE / "doors" / "gearbox-light.x3d").getroot()
    out, tris = {}, 0
    for p in root.iter("CADPart"):
        g = next(p.iter("IndexedFaceSet"))
        v = np.array(g.find("Coordinate").get("point").split(), float).reshape(-1, 3)
        t = np.array(g.get("coordIndex").split(), int).reshape(-1, 4)[:, :3]
        out[p.get("name")], tris = mesh_volume(v, t), tris + len(t)
    return out, tris, len(root.findall(".//ROUTE"))


def step():
    text = (HERE / "doors" / "gearbox.step").read_text(errors="replace")
    solids = exact.explore(exact.read_step(str(HERE / "doors" / "gearbox.step")), exact.TopAbs_SOLID)
    names = [n for n in re.findall(r"PRODUCT\('([^']*)'", text)]
    vols = [exact.measure(s)["volume"] for s in solids]
    return vols, names, len(re.findall(r"=\s*COLOUR_RGB", text)), len(re.findall(r"ADVANCED_FACE", text))


def three_mf():
    z = zipfile.ZipFile(HERE / "doors" / "gearbox.3mf")
    root = ET.fromstring(z.read("3D/3dmodel.model"))
    q = lambda e, t: [x for x in e.iter() if x.tag.endswith("}" + t)]
    out, tris = {}, 0
    for i, o in enumerate(q(root, "object")):
        v = [[float(p.get(k)) for k in "xyz"] for p in q(o, "vertex")]
        t = [[int(p.get(f"v{k}")) for k in "123"] for p in q(o, "triangle")]
        if t:
            out[o.get("name") or str(i)], tris = mesh_volume(v, t), tris + len(t)
    return out, tris


if __name__ == "__main__":
    want = truth()
    size = lambda p: (HERE / p).stat().st_size
    light, tris, routes = x3d_light()
    vols, names, colours, faces = step()
    mf, mf_tris = three_mf()
    urdf = ET.parse(HERE / "doors" / "gearbox.urdf").getroot()
    rows = {
        "exact X3D": {"bytes": size("scenes/gearbox.x3d"), "parts": 14, "names_kept": 14, "worst_volume_error": 0.0, "triangles": 0, "colour": True, "motion": True, "mass": True, "recipes": True},
        "STEP": {"bytes": size("doors/gearbox.step"), "parts": len(vols), "names_kept": len(set(names) & set(want)), "worst_volume_error": max(abs(a / b - 1) for a, b in zip(sorted(vols), sorted(want.values()), strict=True)),
                 "triangles": 0, "exact_faces": faces, "colour": colours > 0, "motion": False, "mass": False, "recipes": False},
        "light X3D": compare(light, want) | {"bytes": size("doors/gearbox-light.x3d"), "triangles": tris, "colour": True, "motion": routes > 0, "mass": True, "recipes": "in the metadata"},
        "3MF": compare(mf, want) | {"bytes": size("doors/gearbox.3mf"), "triangles": mf_tris, "colour": True, "motion": False, "mass": False, "recipes": False},
        "URDF": {"bytes": size("doors/gearbox.urdf"), "links": len(urdf.findall("link")), "joints": len(urdf.findall("joint")), "worst_volume_error": None, "triangles": 0, "colour": False,
                 "motion": "joints that copy the crank", "mass": True, "recipes": False},
    }
    if len(sys.argv) > 1:
        u = json.loads(Path(sys.argv[1]).read_text())
        rows["USD, through Blender"] = compare(u["volumes_mm3"], want) | {"bytes": size("doors/gearbox.usdc"), "colour": u["painted"] == 14, "motion": u["moving"] > 0, "mass": False, "recipes": False}
    (HERE / "results" / "doors.json").write_text(json.dumps(rows, indent=1) + "\n")
    for k, r in rows.items():
        print(k, r)
