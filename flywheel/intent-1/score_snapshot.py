"""Golden-picture control for intent 1, rule fixed before any snapshot was taken.

    python3 score_snapshot.py <snapshot dir>

A fault counts as caught by the picture when its screenshot differs from its twin's (more than 0.5% of the view has
a channel more than 0.1 apart) in both shots, and the twin's two shots do not differ from each other by that rule.
"""
import json, sys
from pathlib import Path
import numpy as np
from PIL import Image

d = Path(sys.argv[1])
img = lambda n: np.asarray(Image.open(d / n).convert("RGB"), dtype=np.float32) / 255
def differs(a, b):
    return float((np.abs(img(a) - img(b)).max(axis=2) > 0.1).mean()) > 0.005
out, noisy = {}, []
for f in sorted(d.glob("*-fault-*-1.png")):
    k = f.name[:-6]; s, _, n = k.split("-")
    t = f"{s}-twin-{n}"
    if differs(f"{t}-1.png", f"{t}-2.png"): noisy.append(f"{s}/twin-{n}"); continue
    out[f"{s}/fault-{n}.x3d"] = differs(f"{k}-1.png", f"{t}-1.png") and differs(f"{k}-2.png", f"{t}-2.png")
print(json.dumps({"caught": sorted(k for k, v in out.items() if v), "not_caught": sorted(k for k, v in out.items() if not v),
                  "twins_whose_two_pictures_differ": noisy}, indent=1))
