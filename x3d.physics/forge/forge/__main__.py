"""python -m forge solve scene.json out.npz [engine]        solve a neutral scene (or an .x3d the forge wrote)
python -m forge x3d scene.json out.x3d [engine]          solve it and write the playing X3D file
python -m forge engines                                   which engines this Python can run"""
import sys
import numpy as np
from . import engines as E, scene as S, x3d

NEED = {"mujoco": "mujoco", "mujoco-rk4": "mujoco", "rapier": "rapier3d", "bullet": "pybullet"}


def main(a):
    if a[:1] == ["engines"]:
        import importlib.util as u, shutil, pathlib
        js = pathlib.Path(__file__).parents[1] / "js/node_modules"; print(" ".join(e for e in E.ENGINES if (u.find_spec(NEED[e]) if e in NEED else shutil.which("node") and (e == "floplab" or (js / {"box3d": "box3d-wasm", "jolt": "jolt-physics"}[e]).exists())))); return
    if len(a) < 3 or a[0] not in ("solve", "x3d"): sys.exit(__doc__)
    sc = x3d.read(a[1]) if a[1].endswith(".x3d") else S.load(a[1]); eng = a[3] if len(a) > 3 else "box3d"; r = E.run(eng, sc)
    if not r.ok: sys.exit(f"{eng} blew up on {sc['name']}: try more inner steps or a softer rope")
    if a[0] == "solve": np.savez_compressed(a[2], pose=r.pose, tension=r.tension(), hash=r.hash, version=r.version)
    else: x3d.write(sc, a[2], r, engine=f"{eng} {r.version}")
    print(f"{eng} {r.version}: {len(r.pose)} frames, {r.ms:.3f} ms each, {r.hash}")


main(sys.argv[1:])
