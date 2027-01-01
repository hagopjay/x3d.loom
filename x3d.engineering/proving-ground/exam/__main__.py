"""Let a physics engine sit the exam that an X3D file carries.

    python -m exam scenes/tautochrone.x3d                      MuJoCo
    python -m exam scenes/*.x3d --engine rapier --json out.json
    python -m exam scenes/domino-scale.x3d --step 0.001        another clock than the file asks for
    python -m exam copy-from-blender.x3d --engine replay       no engine: is the motion recorded in the file still right?

Exit 0 when every question is answered within its tolerance."""
import argparse
import json
import sys

from . import engines
from .judge import sit


def main():
    a = argparse.ArgumentParser(prog="exam", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("files", nargs="+")
    a.add_argument("--engine", default="mujoco", choices=engines.NAMES + ("mujoco-rk4", "replay"))
    a.add_argument("--step", type=float)
    a.add_argument("--json")
    a = a.parse_args()
    rows = []
    for f in a.files:
        for r in sit(f, a.engine, a.step):
            rows.append(r)
            print(f"{'pass' if r['pass'] else 'FAIL'}  {r['file']}  {r['question']}: {r['measured']:.6g} {r['unit']}, expected {r['rule']} {r['expected']:.6g} (tolerance {r['tolerance']:.2g})")
    if a.json:
        with open(a.json, "w") as f:
            json.dump(rows, f, indent=1)
    sys.exit(0 if rows and all(r["pass"] for r in rows) else 1)


main()
