#!/usr/bin/env python3
"""Collision primitives: every URDF box, cylinder and sphere that urdf2x3d.py draws, placed in the world from the
X3D alone, against the geom MuJoCo builds from the same URDF, over random poses. Then planted faults must fail.

  python3 prim_check.py ROBOT.urdf ... [--mesh-root DIR] [--poses 100] [--out RESULT.json]

A built-in test robot (three links: a box with a tilted origin, a cylinder, a sphere) is always checked too,
since the robots on hand have boxes only. Compared per primitive: the centre, and
  box       the 8 corners (as a set, so the axis order of the extents does not matter)
  cylinder  the axis direction (either sign), radius and half length
  sphere    the radius
Needs mujoco and numpy. Reads the X3D only through fk_check's posing and frame code.
"""
from __future__ import annotations

import copy
import itertools
import json
import math
import random
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import mujoco
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fk_check as fk  # noqa: E402
import urdf2x3d  # noqa: E402

TOL = 1e-9
TEST_ROBOT = """<robot name="prims">
  <link name="base"><inertial><mass value="1"/><inertia ixx="0.01" iyy="0.01" izz="0.01" ixy="0" ixz="0" iyz="0"/></inertial>
    <collision><origin xyz="0.05 -0.02 0.1" rpy="0.3 -0.2 0.7"/><geometry><box size="0.2 0.1 0.05"/></geometry></collision></link>
  <link name="arm"><inertial><mass value="1"/><inertia ixx="0.01" iyy="0.01" izz="0.01" ixy="0" ixz="0" iyz="0"/></inertial>
    <collision><origin xyz="0 0 0.15" rpy="0 0.4 0"/><geometry><cylinder radius="0.03" length="0.3"/></geometry></collision></link>
  <link name="tip"><inertial><mass value="1"/><inertia ixx="0.01" iyy="0.01" izz="0.01" ixy="0" ixz="0" iyz="0"/></inertial>
    <collision><origin xyz="0.01 0.02 0.03"/><geometry><sphere radius="0.04"/></geometry></collision></link>
  <joint name="j1" type="revolute"><parent link="base"/><child link="arm"/><origin xyz="0 0 0.2" rpy="0 0 0.3"/>
    <axis xyz="0 1 0"/><limit lower="-1.5" upper="1.5" effort="1" velocity="1"/></joint>
  <joint name="j2" type="prismatic"><parent link="arm"/><child link="tip"/><origin xyz="0 0 0.3"/>
    <axis xyz="0 0 1"/><limit lower="0" upper="0.1" effort="1" velocity="1"/></joint>
</robot>"""


def mujoco_prims(urdf: Path):
    """MuJoCo model of the URDF with only its primitive collision geoms (meshes and visuals removed)."""
    r = ET.parse(urdf).getroot()
    for l in r.findall("link"):
        for g in l.findall("visual"):
            l.remove(g)
        for g in l.findall("collision"):
            if g.find("geometry/mesh") is not None:
                l.remove(g)
    for g in r.findall("gazebo") + r.findall("transmission"):
        r.remove(g)
    mj = r.find("mujoco") or ET.SubElement(r, "mujoco")
    ET.SubElement(mj, "compiler", {"fusestatic": "false", "discardvisual": "false", "balanceinertia": "true"})
    with tempfile.NamedTemporaryFile("w", suffix=".urdf", delete=False) as f:
        f.write(ET.tostring(r, encoding="unicode"))
    return mujoco.MjModel.from_xml_path(f.name), r


def x3d_prims(root, link_names):
    """(link, kind, world matrix, params) for each primitive Shape, in document order."""
    frame = next(t for t in root.iter("Transform") if t.get("DEF") == "URDF_ZUP_TO_YUP")
    out = []

    def walk(e, M, link):
        for c in e:
            if c.tag == "Transform":
                Mc = M @ fk.t_matrix(c)
                walk(c, Mc, c.get("DEF") if c.get("DEF") in link_names else link)
            elif c.tag == "Shape":
                for g in c:
                    if g.tag == "Box":
                        out.append((link, "box", M, [float(v) for v in g.get("size").split()]))
                    elif g.tag == "Cylinder":
                        out.append((link, "cylinder", M, [float(g.get("radius")), float(g.get("height"))]))
                    elif g.tag == "Sphere":
                        out.append((link, "sphere", M, [float(g.get("radius"))]))
    walk(frame, np.eye(4), None)
    return out


def corners(M, half):
    return np.array(sorted(tuple(np.round(M[:3, :3] @ (np.array(s) * half) + M[:3, 3], 12))
                           for s in itertools.product((-1, 1), repeat=3)))


def compare(m, d, xp):
    """Worst error over primitives, and what failed to match."""
    worst, bad = 0.0, []
    by_body = {}
    for gi in range(m.ngeom):
        if int(m.geom_type[gi]) in (int(mujoco.mjtGeom.mjGEOM_BOX), int(mujoco.mjtGeom.mjGEOM_CYLINDER), int(mujoco.mjtGeom.mjGEOM_SPHERE)):
            by_body.setdefault(mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_BODY, m.geom_bodyid[gi]) or "world", []).append(gi)
    xs = {}
    for link, kind, M, p in xp:
        xs.setdefault(link, []).append((kind, M, p))
    for link in sorted(set(by_body) | set(xs)):
        a, b = by_body.get(link, []), xs.get(link, [])
        if len(a) != len(b):
            bad.append({"link": link, "mujoco": len(a), "x3d": len(b)})
            continue
        for gi, (kind, M, p) in zip(a, b):
            R, c = d.geom_xmat[gi].reshape(3, 3), d.geom_xpos[gi]
            s = m.geom_size[gi]
            e = float(np.linalg.norm(M[:3, 3] - c))
            if kind == "box":
                Mm = np.eye(4); Mm[:3, :3] = R; Mm[:3, 3] = c
                e = max(e, float(np.abs(corners(M, np.array(p) / 2) - corners(Mm, s[:3])).max()))
            elif kind == "cylinder":
                ax_x = M[:3, :3] @ np.array([0, 1, 0.0])
                ax_x /= np.linalg.norm(ax_x)
                e = max(e, float(min(np.linalg.norm(ax_x - R[:, 2]), np.linalg.norm(ax_x + R[:, 2]))),
                        abs(p[0] - s[0]), abs(p[1] / 2 - s[1]))
            else:
                e = max(e, abs(p[0] - s[0]))
            worst = max(worst, e)
            if e > TOL:
                bad.append({"link": link, "kind": kind, "error": e})
    return worst, bad


def run(urdf: Path, mesh_root, poses=100, seed=7, mutate=None):
    m, r = mujoco_prims(urdf)
    d = mujoco.MjData(m)
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "s.x3d"
        st = urdf2x3d.convert(urdf, out, mesh_root)
        scene = ET.parse(out).getroot()
    link_names = {l.get("name") for l in r.findall("link")}
    movable = {j.get("name"): j for j in r.findall("joint") if j.get("type") != "fixed"}
    rng = random.Random(seed)
    worst, bad = 0.0, []
    for i in range(poses):
        q = {}
        for jn, j in movable.items():
            lim = j.find("limit")
            lo, hi = (float(lim.get("lower")), float(lim.get("upper"))) if lim is not None and lim.get("lower") else (-math.pi, math.pi)
            q[jn] = 0.0 if i == 0 else rng.uniform(lo, hi)
        for jn, j in movable.items():
            mim = j.find("mimic")
            if mim is not None:
                q[jn] = float(mim.get("multiplier", "1")) * q[mim.get("joint")] + float(mim.get("offset", "0"))
        root = copy.deepcopy(scene)
        if mutate:
            mutate(root)
        fk.pose_x3d(root, q)
        fk.mujoco_frames(m, d, q, [])  # sets qpos and runs kinematics
        w, b = compare(m, d, x3d_prims(root, link_names))
        worst = max(worst, w)
        bad += b
    return {"robot": r.get("name"), "primitives": st["primitives"], "poses": poses, "worst_m": worst,
            "pass": not bad and st["primitives"] > 0, "first_failures": bad[:3], "mujoco": mujoco.__version__}


def unturned_cylinder(root):  # the +90 degree turn about x dropped: the cylinder lies along y
    for t in root.iter("Transform"):
        if any(c.tag == "Shape" and c.find("Cylinder") is not None for c in t):
            t.attrib.pop("rotation", None)


def half_extents(root):  # box size written as half extents (MuJoCo's convention) instead of full
    for b in root.iter("Box"):
        b.set("size", " ".join(repr(float(v) / 2) for v in b.get("size").split()))


def origin_rpy_lost(root):  # the primitive's own origin rotation dropped
    for t in root.iter("Transform"):
        if any(c.tag == "Shape" and c.find("Box") is not None for c in t):
            t.attrib.pop("rotation", None)


def main(argv):
    mesh_root = Path(argv[argv.index("--mesh-root") + 1]) if "--mesh-root" in argv else None
    poses = int(argv[argv.index("--poses") + 1]) if "--poses" in argv else 100
    out = Path(argv[argv.index("--out") + 1]) if "--out" in argv else None
    skip = {i for f in ("--mesh-root", "--poses", "--out") if f in argv for i in (argv.index(f), argv.index(f) + 1)}
    robots = [Path(a) for i, a in enumerate(argv[1:], 1) if i not in skip]
    with tempfile.TemporaryDirectory() as td:
        test = Path(td) / "prims.urdf"
        test.write_text(TEST_ROBOT)
        rows = [run(test, None, poses)] + [run(u, mesh_root, poses) for u in robots]
        plants = []
        for name, fn, target in [("cylinder not turned onto z", unturned_cylinder, test),
                                 ("box size as half extents", half_extents, test),
                                 ("box origin rotation lost", origin_rpy_lost, test)]:
            r = run(target, None, 10, mutate=fn)
            plants.append({"plant": name, "caught": not r["pass"], "worst_m": r["worst_m"]})
    res = {"schema": "x3d.loom.urdf-prim-check/1", "tolerance_m": TOL, "rows": rows, "plants": plants,
           "ok": all(r["pass"] for r in rows) and all(p["caught"] for p in plants)}
    if out:
        out.write_text(json.dumps(res, indent=1) + "\n")
    for r in rows:
        print(("pass" if r["pass"] else "FAIL"), r["robot"], r["primitives"], "primitives", r["poses"], "poses, worst",
              f"{r['worst_m']:.2e} m", r["first_failures"] or "")
    for p in plants:
        print("caught" if p["caught"] else "MISSED", p["plant"], f"{p['worst_m']:.2e} m")
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
