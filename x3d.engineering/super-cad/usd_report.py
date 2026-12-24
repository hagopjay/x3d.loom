"""What is inside a USD file, read with Pixar's own library (usd-core).
    python usd_report.py gearbox.usdc report.json"""
import json
import pathlib
import sys

import numpy as np
from pxr import Usd, UsdGeom, UsdShade

stage = Usd.Stage.Open(sys.argv[1])
rows, painted, moving = {}, 0, 0
for p in stage.Traverse():
    if UsdGeom.Xformable(p) and UsdGeom.Xformable(p).TransformMightBeTimeVarying():
        moving += 1
    if not p.IsA(UsdGeom.Mesh):
        continue
    m, cache = UsdGeom.Mesh(p), UsdGeom.XformCache(stage.GetStartTimeCode())
    v = np.array(m.GetPointsAttr().Get(), float)
    M = np.array(cache.GetLocalToWorldTransform(p))
    v = (np.c_[v, np.ones(len(v))] @ M)[:, :3] * UsdGeom.GetStageMetersPerUnit(stage) * 1000
    k, at, vol = np.array(m.GetFaceVertexIndicesAttr().Get()), 0, 0.0
    for n in m.GetFaceVertexCountsAttr().Get():
        a = v[k[at]]
        for j in range(1, n - 1):
            vol += np.dot(a, np.cross(v[k[at + j]], v[k[at + j + 1]])) / 6
        at += n
    rows[p.GetParent().GetName()] = vol
    subsets = UsdGeom.Subset.GetAllGeomSubsets(UsdGeom.Imageable(p))
    painted += bool(UsdShade.MaterialBindingAPI(p).ComputeBoundMaterial()[0] or subsets)
pathlib.Path(sys.argv[2]).write_text(json.dumps({"volumes_mm3": rows, "painted": painted, "moving": moving, "up": str(UsdGeom.GetStageUpAxis(stage))}))
