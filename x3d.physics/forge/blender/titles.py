#!/usr/bin/env python3
"""python blender/titles.py FRAMES_DIR OUT.mp4: puts the live rope loads on the rendered frames and encodes the film."""
import subprocess, sys
from pathlib import Path
HERE = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(HERE))
import matplotlib  # noqa: E402  (only for its font file)
from PIL import Image, ImageDraw, ImageFont  # noqa: E402
from forge import engines as E, scene as S, x3d  # noqa: E402

D, out = Path(sys.argv[1]), sys.argv[2]; sc = S.load(HERE / "scenes/trampoline-cut.json"); r = E.run("box3d", sc); T = r.tension(); full = 1.3 * T[0].max(); names = [c["id"] for c in sc["cables"]]; cuts = [(e["t"], e["cut"]) for e in sc["events"]]
where = Path(matplotlib.get_data_path()) / "fonts/ttf"; f = lambda s, b=False: ImageFont.truetype(str(where / ("DejaVuSans-Bold.ttf" if b else "DejaVuSans.ttf")), s); INK, DIM = (240, 243, 247), (150, 160, 175); hold = 0


def draw(im, k):
    d = ImageDraw.Draw(im); t = 2 * k * sc["h"]; row = T[min(2 * k, len(T) - 1)]; n = sum(a <= t + 1e-9 for a, _ in cuts); w = int(row.argmax()); last = [c for a, c in cuts if a <= t + 1e-9]
    d.text((40, 36), "Tensegrity trampoline", font=f(20, True), fill=INK); d.text((40, 64), "75 kg jumper, ropes cut one by one.\nSolved in Box3D, rendered in Blender.", font=f(12), fill=DIM)
    d.text((40, 330), f"{row[w]:,.0f} N", font=f(30, True), fill=INK); d.text((40, 368), f"hardest rope now ({names[w]})", font=f(12), fill=DIM)
    d.text((620, 330), f"{len(names) - n} ropes", font=f(30, True), fill=INK); d.text((620, 368), (f"left after {n} cut{'s' if n != 1 else ''}" if n else "nothing cut yet") + (f", last {last[-1]}" if last else ""), font=f(12), fill=DIM)
    for x in range(180): d.line([(40 + x, 412), (40 + x, 420)], fill=tuple(round(255 * c) for c in x3d.colour(x / 179)))
    d.text((40, 425), "slack", font=f(11), fill=DIM); q = f"{full:,.0f} N"; d.text((220 - d.textlength(q, font=f(11)), 425), q, font=f(11), fill=DIM); return im


if len(sys.argv) > 3: k = int(sys.argv[3]); draw(Image.open(D / f"f{k:04d}.jpg").convert("RGB"), k).save(out); sys.exit()
F = sorted(D.glob("f*.jpg")); p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "854x480", "-r", "30", "-i", "-", "-c:v", "libx264", "-crf", "17", "-preset", "slow", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
for q in F: p.stdin.write(draw(Image.open(q).convert("RGB"), int(q.stem[1:])).tobytes())
p.stdin.close(); sys.exit(p.wait())
