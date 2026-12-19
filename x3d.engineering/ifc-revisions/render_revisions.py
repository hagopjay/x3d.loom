#!/usr/bin/env python3
"""Draw revisions: IFC -> X3D (../ifc-loop/ifc2x3d.py), add a south-east camera, lights and a lawn, then render
with x3d.wgpu (`x3d-view render`, and `x3d-view aov` for the last one).

  X3D_VIEW_BIN=.../x3d-view python3 render_revisions.py REVISIONS_DIR OUT_DIR r00 r01 r06
"""
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EYE, TARGET = (72.0, 26.0, 62.0), (16.0, 20.0, -10.0)  # X3D Y-up: IFC (x, y, z) -> (x, z, -y)


def look_at(eye, target):
    f = [t - e for t, e in zip(target, eye)]
    n = math.sqrt(sum(c * c for c in f)); f = [c / n for c in f]
    s = [-f[2], 0.0, f[0]]; n = math.sqrt(sum(c * c for c in s)); s = [c / n for c in s]
    u = [s[1] * f[2] - s[2] * f[1], s[2] * f[0] - s[0] * f[2], s[0] * f[1] - s[1] * f[0]]
    m = [[s[0], u[0], -f[0]], [s[1], u[1], -f[1]], [s[2], u[2], -f[2]]]  # columns: x = s, y = u, z = -f
    a = math.acos(max(-1.0, min(1.0, (m[0][0] + m[1][1] + m[2][2] - 1) / 2)))
    ax = [m[2][1] - m[1][2], m[0][2] - m[2][0], m[1][0] - m[0][1]]
    n = math.sqrt(sum(c * c for c in ax)) or 1.0
    return [c / n for c in ax] + [a]


def stage(x3d: Path, out: Path):
    o = " ".join(f"{v:.6f}" for v in look_at(EYE, TARGET))
    add = (f'<Viewpoint description="south-east" position="{" ".join(map(str, EYE))}" orientation="{o}" fieldOfView="0.75"/>'
           '<NavigationInfo headlight="false"/><Background skyColor="0.74 0.82 0.9"/>'
           '<DirectionalLight direction="-0.4 -0.8 -0.45" intensity="1"/>'
           '<DirectionalLight direction="0.5 -0.3 0.6" intensity="0.35"/>'
           '<Transform translation="16 -0.26 -10"><Shape><Appearance><Material diffuseColor="0.33 0.5 0.27"/>'
           '</Appearance><Box size="140 0.02 120"/></Shape></Transform>')
    out.write_text(x3d.read_text().replace("<Scene>", "<Scene>" + add, 1))


def main(rev_dir, out_dir, revs):
    exe = os.environ.get("X3D_VIEW_BIN") or shutil.which("x3d-view")
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    for i, r in enumerate(revs):
        raw, staged = out / f"{r}.x3d", out / f"{r}-staged.x3d"
        subprocess.run([sys.executable, str(HERE.parent / "ifc-loop" / "ifc2x3d.py"), str(Path(rev_dir) / f"{r}.ifc"), str(raw)],
                       check=True, capture_output=True)
        stage(raw, staged)
        subprocess.run([exe, "render", str(staged), "-o", str(out / f"{r}.png"), "--size", "800x600"], check=True)
        if i == len(revs) - 1:
            subprocess.run([exe, "aov", str(staged), "--out", str(out / f"{r}-aov"), "--size", "800x600"], check=True,
                           capture_output=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2], sys.argv[3:]))
