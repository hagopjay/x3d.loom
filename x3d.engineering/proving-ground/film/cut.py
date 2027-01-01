"""Words, formulas and live charts beside the pictures, then the film:  python film/cut.py DATA PICTURES OUT.mp4 [frame numbers for stills]"""
import json
import math
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import plan  # noqa: E402

W, H, PW, PH = 1280, 720, 854, 480
INK, MUTE, LINE, PAPER, BAND = (25, 25, 25), (102, 102, 102), (222, 224, 228), (250, 250, 247), (255, 255, 255)
BLUE, ORANGE, GREEN, YELLOW, RED = (37, 125, 224), (244, 114, 48), (0, 184, 148), (240, 170, 20), (214, 40, 57)
SUN = (255, 204, 51)
FONTS = "/usr/share/fonts/opentype/inter/Inter-%s.otf"
X = 2                                            # the panel is drawn at twice its size and brought down, for smooth lines


@lru_cache(None)
def font(size, face="Regular"):
    return ImageFont.truetype(FONTS % face, size)


@lru_cache(None)
def formula(tex, size=20, colour="#191919"):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from io import BytesIO
    plt.rcParams["mathtext.fontset"] = "cm"
    f = plt.figure(figsize=(.1, .1))
    f.text(0, 0, tex, fontsize=size, color=colour)
    b = BytesIO()
    f.savefig(b, dpi=200, transparent=True, bbox_inches="tight", pad_inches=.03)
    plt.close(f)
    return Image.open(b).convert("RGBA")


def wrap(d, text, f, width):
    out, cur = [], ""
    for w in text.split():
        if cur and d.textlength(cur + " " + w, font=f) > width:
            out.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    return out + [cur]


class Plot:
    """A small chart in panel pixels. x0..x1 and y0..y1 are the data's limits."""

    def __init__(self, d, box, xl, yl, xname="", yname="", xt=(), yt=()):
        self.d, self.b, self.xl, self.yl = d, [v * X for v in box], xl, yl
        l, t, r_, b = self.b
        f = font(11 * X)
        for v, s in yt:
            y = self.y(v)
            d.line((l, y, r_, y), fill=LINE, width=X)
            d.text((l - 5 * X, y), s, font=f, fill=MUTE, anchor="rm")
        for v, s in xt:
            d.text((self.x(v), b + 5 * X), s, font=f, fill=MUTE, anchor="mt")
        d.line((l, b, r_, b), fill=(150, 154, 160), width=X)
        d.text((r_, b + 19 * X), xname, font=f, fill=MUTE, anchor="rt")
        d.text((l, t - 7 * X), yname, font=font(12 * X, "Medium"), fill=INK, anchor="ls")

    def x(self, v):
        return self.b[0] + (v - self.xl[0]) / (self.xl[1] - self.xl[0]) * (self.b[2] - self.b[0])

    def y(self, v):
        return self.b[3] - (v - self.yl[0]) / (self.yl[1] - self.yl[0]) * (self.b[3] - self.b[1])

    def line(self, xs, ys, c, w=2, dash=0):
        xs, ys = np.asarray(xs, float), np.clip(np.asarray(ys, float), self.yl[0], self.yl[1])
        if len(xs) < 2:
            return
        if len(xs) > 500:
            k = np.unique(np.linspace(0, len(xs) - 1, 500).astype(int))
            xs, ys = xs[k], ys[k]
        p = [(self.x(a), self.y(b)) for a, b in zip(xs, ys)]
        if dash:
            q = np.array(p)
            s = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T))]
            for a in np.arange(0, s[-1], 2 * dash * X):
                e = min(a + dash * X, s[-1])
                self.d.line([(np.interp(v, s, q[:, 0]), np.interp(v, s, q[:, 1])) for v in np.linspace(a, e, 3)], fill=c, width=w * X)
        else:
            self.d.line(p, fill=c, width=w * X, joint="curve")

    def dot(self, x, y, c, r=4):
        a, b = self.x(x), self.y(y)
        self.d.ellipse((a - (r + 1.5) * X, b - (r + 1.5) * X, a + (r + 1.5) * X, b + (r + 1.5) * X), fill=PAPER)
        self.d.ellipse((a - r * X, b - r * X, a + r * X, b + r * X), fill=c)

    def tag(self, x, y, s, c=INK, anchor="lm", size=11, dx=6, dy=0, face="Medium"):
        self.d.text((self.x(x) + dx * X, self.y(y) + dy * X), s, font=font(size * X, face), fill=c, anchor=anchor)


def legend(d, x, y, items):
    for c, s in items:
        d.line((x * X, (y + 6) * X, (x + 14) * X, (y + 6) * X), fill=c, width=3 * X)
        d.text(((x + 19) * X, (y + 6) * X), s, font=font(12 * X), fill=INK, anchor="lm")
        x += 19 + d.textlength(s, font=font(12 * X)) / X + 14


def big(d, x, y, number, words, c=INK):
    d.text((x * X, y * X), number, font=font(30 * X, "Bold"), fill=c, anchor="ls")
    w = d.textlength(number, font=font(30 * X, "Bold")) / X
    d.text(((x + w + 9) * X, y * X), words, font=font(13 * X), fill=MUTE, anchor="ls")


BOX = (58, 194, 404, 318)
D = {}


def data(name):
    if name not in D:
        D[name] = {k: v for k, v in np.load(DATA / f"{name}.npz", allow_pickle=False).items()}
    return D[name]


# ------------------------------------------------------------------------------------------------------------------ one chart for each set
def balls(d, s, j, u):
    z = data("tautochrone")
    n = list(z["names"])
    kind = "circle" if s["set"] else "cycloid"
    p = Plot(d, BOX, (0, 4.3), (-3.4, 3.4), "seconds", "Distance from the bottom, metres", [(0, "0"), (1.187, "1.187"), (3.56, "3.56")], [(-3, "-3"), (0, "0"), (3, "3")])
    for v in (1.1868, 3.5604):
        p.line([v, v], [-3.4, 3.4], RED, 1, 3)
    k = z["t"] <= s["t"] + 1e-9
    for i, (c, deg) in enumerate(zip((YELLOW, ORANGE, BLUE, GREEN), (15, 30, 45, 60))):
        x = z["P"][:, n.index(f"{kind}-ball{i}"), 0]
        p.line(z["t"][k], x[k], c)
        p.dot(z["t"][k][-1], x[k][-1], c)
    d.text((58 * X, 353 * X), "Circle" if s["set"] else "Cycloid", font=font(13 * X, "SemiBold"), fill=INK, anchor="lt")
    d.text((404 * X, 353 * X), "red: the moment the formula gives", font=font(12 * X), fill=RED, anchor="rt")


def wrench(d, s, j, u):
    if j < 2:
        z = data("wrench")
        from exam.scene import rot
        if "c" not in z:
            z["c"] = rot(z["P"][:, list(z["names"]).index("wrench"), 3:], np.array([0, 1.0, 0]))[:, 1]
        p = Plot(d, BOX, (0, 12), (-1.1, 1.1), "seconds", "Which way the handle points", [(0, "0"), (6, "6"), (12, "12")], [(-1, "down"), (0, ""), (1, "up")])
        c = np.flatnonzero(z["c"][:-1] * z["c"][1:] < 0)
        first = z["t"][c[0]]
        for i in range(3):
            v = first + 4.0745 * i
            if v < 12:
                p.line([v, v], [-1.1, 1.1], RED, 1, 3)
        k = z["t"] <= s["t"]
        p.line(z["t"][k], z["c"][k], ORANGE)
        if k.any():
            p.dot(z["t"][k][-1], z["c"][k][-1], ORANGE)
        d.text((404 * X, 353 * X), "red: one flip every 4.07 s, from the formula", font=font(12 * X), fill=RED, anchor="rt")
    else:
        z = data("energy")
        p = Plot(d, BOX, (0, 12), (-2.6, 2.6), "seconds", "Energy gained or lost, percent", [(0, "0"), (6, "6"), (12, "12")], [(-2, "-2"), (0, "0"), (2, "+2")])
        k = z["t"] <= (12 * min(1, u * 1.25) if j == 2 else 12)
        for name, c in (("mujoco_euler", ORANGE), ("mujoco", BLUE), ("mujoco_rk4", GREEN)):
            p.line(z["t"][k], 100 * z[name][k], c)
        legend(d, 30, 353, ((ORANGE, "Euler"), (BLUE, "Implicit fast"), (GREEN, "Runge-Kutta 4")))


def dominoes(d, s, j, u):
    z = data("dominoes")
    from exam.scene import rot
    if "w" not in z:
        n = list(z["names"])
        for tag in ("small", "big"):
            up = np.stack([rot(z["P"][:, n.index(f"{tag}{i}"), 3:], np.array([0, 1.0, 0]))[:, 1] for i in range(24)], 1)
            z[tag] = np.array([z["t"][np.argmax(up[:, i] < math.cos(.17))] for i in range(24)])
        z["w"] = 1
    one = j >= 1
    p = Plot(d, BOX, (0, 5), (0, 24), "seconds, small row's clock at half speed" if one else "seconds", "Dominoes fallen", [(0, "0"), (2.5, "2.5"), (5, "5")], [(0, "0"), (12, "12"), (24, "24")])
    for tag, c, f, w in (("big", BLUE, 1, 5 if one else 2), ("small", ORANGE, 2 if one else 1, 2)):
        t = z[tag] * f
        k = t <= s["t"]
        p.line(t[k], np.arange(1, 25)[k], c, w)
        if k.any():
            p.dot(t[k][-1], np.arange(1, 25)[k][-1], c)
    legend(d, 58, 353, ((ORANGE, "small row"), (BLUE, "big row, 4 × the size")))


def arch(d, s, j, u):
    z = data("arch")
    lean = min(s["t"] * .5, float(z["fell"]) if j >= 2 else 99)
    big(d, 30, 232, f"{lean:.1f}°", "the ground leans" if j < 2 else "when it let go", INK if lean < 13.4 else RED)
    l, r_, y = 40, 396, 300
    x = lambda v: (l + (r_ - l) * v / 16) * X
    d.rounded_rectangle((x(0), (y - 7) * X, x(16), (y + 7) * X), 7 * X, fill=(232, 234, 238))
    d.rounded_rectangle((x(0), (y - 7) * X, x(min(lean, 16)), (y + 7) * X), 7 * X, fill=GREEN if lean < 13.38 else RED)
    f = font(12 * X, "Medium")
    k = max(0, min(1, (u - .2) / .5)) if j == 1 else 1 if j > 1 else 0
    if j >= 1:                                   # the two bounds close in on the answer
        lo, hi = 13.377 * (.55 + .45 * k), 13.377 + 2.6 * (1 - k)
        d.line((x(lo), (y - 22) * X, x(lo), (y + 12) * X), fill=BLUE, width=3 * X)
        d.line((x(hi), (y - 12) * X, x(hi), (y + 22) * X), fill=ORANGE, width=3 * X)
        d.text((x(lo) - 4 * X, (y - 20) * X), "it stands up to" + (" 13.4°" if k == 1 else " …"), font=f, fill=BLUE, anchor="rm")
        d.text((x(min(hi, 16)) + (0 if hi < 15.9 else 0), (y + 28) * X), "it must fall from" + (" 13.4°" if k == 1 else " …"), font=f, fill=(200, 84, 20), anchor="rt")
    for v in (0, 4, 8, 12, 16):
        d.text((x(v), (y + (46 if j >= 1 else 14)) * X), f"{v}°", font=font(11 * X), fill=MUTE, anchor="mt")


def crane(d, s, j, u):
    z = data("crane")
    n = list(z["names"])
    p = Plot(d, BOX, (0, 40), (-3, 3), "seconds", "Panel against trolley, metres", [(0, "0"), (20, "20"), (40, "40")], [(-2, "-2"), (0, "0"), (2, "2")])
    k = z["t"] <= s["t"]
    if j >= 1:
        for v, c, a in ((2.186, ORANGE, 9.5), (.675, BLUE, 14.5)):
            for g in (-1, 1):
                p.line([a, 40], [g * v] * 2, c, 1, 3)
    for tag, c in (("plain", ORANGE), ("mistuned", BLUE), ("shaped", GREEN)):
        q = z["P"][:, n.index(f"{tag}-panel"), 0] - z["P"][:, n.index(f"{tag}-trolley"), 0]
        p.line(z["t"][k], q[k], c)
    legend(d, 30, 353, ((ORANGE, "plain"), (GREEN, "two halves"), (BLUE, "wrong rope")))
    if j >= 1:
        d.text((404 * X, (188 - 18) * X), "dashed: predicted", font=font(11 * X), fill=MUTE, anchor="rt")


def tower(d, s, j, u):
    if j < 2:
        z = data("tower")
        n = list(z["names"])
        p = Plot(d, BOX, (0, 28), (-.36, .36), "seconds", "Sway of the roof, metres", [(0, "0"), (16, "16"), (28, "28")], [(-.3, "-0.3"), (0, "0"), (.3, "0.3")])
        d.rectangle((p.x(0), p.b[1], p.x(16), p.b[3]), fill=(240, 241, 238))
        p.tag(0, .32, "ground shakes", MUTE, dx=5, face="Regular")
        p.line([0, 28], [0, 0], LINE, 1)
        k = z["t"] <= s["t"]
        for tag, c in (("bare", ORANGE), ("held", BLUE)):
            q = z["P"][:, n.index(f"{tag}10"), 0] - z["P"][:, n.index("table"), 0]
            q = q - q[0]
            p.line(z["t"][k], q[k], c)
        legend(d, 58, 353, ((ORANGE, "bare"), (BLUE, "with the weight")))
    else:
        z = data("damper")
        p = Plot(d, BOX, (.6, 1.35), (0, 15), "shaking speed ÷ the tower's own", "Sway of a simple tower, times the push", [(.6, "0.6"), (1, "1"), (1.35, "1.35")], [(0, "0"), (5, "5"), (10, "10"), (15, "15")])
        shown = 4 if j == 3 else min(4, int(u * 5.2) + 1)
        for i, (c, w) in enumerate(((YELLOW, 2), (ORANGE, 2), (BLUE, 3), (GREEN, 2))):
            if i < shown:
                k = (z["g"] > .6) & (z["g"] < 1.35)
                h = np.where(z["H"][i][k] > 15, np.nan, z["H"][i][k])
                g = z["g"][k]
                for part in np.split(np.arange(len(g)), np.flatnonzero(np.isnan(h))):
                    part = part[~np.isnan(h[part])]
                    p.line(g[part], h[part], c, w)
        for v, t in zip(z["P"], "PQ"):
            p.dot(v, float(z["top"]), INK, 5)
            p.tag(v, float(z["top"]), t, INK, size=14, dx=-16 if t == "P" else 9, dy=-9, face="Bold")
        legend(d, 14, 353, ((YELLOW, "2 %"), (ORANGE, "7 %"), (BLUE, "13 %, best"), (GREEN, "40 % damping")))


def bridge(d, s, j, u):
    z = data("bridge")
    if j < 2:
        i = int(round(s["it"]))
        p = Plot(d, BOX, (0, 69), (0, 60), "round", "How much it gives under the crowd", [(0, "1"), (35, "35"), (69, "70")], [(0, "0"), (20, "20"), (40, "40"), (60, "60")])
        p.line([0, 69], [float(z["girder"])] * 2, MUTE, 1, 4)
        p.tag(69, float(z["girder"]), "best plain girder", MUTE, "rb", dx=0, dy=-14, face="Regular")
        c = np.minimum(z["c"], 60)
        p.line(np.arange(i + 1), c[:i + 1], BLUE)
        p.dot(i, c[i], BLUE)
        d.text((58 * X, 353 * X), "Grey, half-full bricks still count as weak here.", font=font(12 * X), fill=MUTE, anchor="lt")
    else:
        for k, (name, v, c) in enumerate((("Best plain girder", 10.96, (154, 163, 176)), ("Grown bridge", 8.48, BLUE))):
            y = 208 + 62 * k
            d.text((30 * X, y * X), name, font=font(13 * X, "Medium"), fill=INK, anchor="ls")
            d.rounded_rectangle((30 * X, (y + 8) * X, (30 + 300 * v / 10.96) * X, (y + 30) * X), 4 * X, fill=c)
            d.text(((38 + 300 * v / 10.96) * X, (y + 19) * X), f"{v:.2f}", font=font(15 * X, "Bold"), fill=INK, anchor="lm")
        d.text((30 * X, 330 * X), "How much each gives under the same crowd, with the same steel.", font=font(12 * X), fill=MUTE, anchor="lt")
        d.text((30 * X, 348 * X), "Shorter is stiffer.", font=font(12 * X), fill=MUTE, anchor="lt")


def flood(d, s, j, u):
    z = data("flood")
    if j < 2:
        t = min(4.0, s["t"] * .8 if j == 0 else 4.0)
        k = min(40, int(round(t * 10)))
        p = Plot(d, BOX, (-28, 28), (0, 3.4), "metres from the dam", f"Depth in the open channel after {k / 10:.1f} s", [(-25, "-25"), (0, "dam"), (25, "25")], [(0, "0"), (1, "1"), (2, "2"), (3, "3 m")])
        if j == 1:
            p.line(z["x"], z["wrong"][k], ORANGE, 3)
        p.line(z["x"], z["right"][k], BLUE, 5)
        p.line(z["x"], z["exact"][k], INK, 1, 4)
        legend(d, 24, 353, ((INK, "exact"), (BLUE, "momentum"), *(((ORANGE, "speed"),) if j == 1 else ())))
    else:
        p = Plot(d, BOX, (-.4, 3.4), (4.4, 5.7), "cells in the channel", "Speed of the wall of water, m/s", [(i, str(200 * 2 ** i)) for i in range(4)], [(4.5, "4.5"), (5, "5.0"), (5.5, "5.5")])
        p.line([-.4, 3.4], [5.462, 5.462], RED, 1, 4)
        n = 4 if j == 3 else min(4, int(u * 6) + 1)
        for v, c in (((5.468, 5.463, 5.464, 5.463), BLUE), ((4.665, 4.643, 4.630, 4.623), ORANGE)):
            p.line(range(n), v[:n], c)
            for i in range(n):
                p.dot(i, v[i], c)
        legend(d, 24, 353, ((RED, "exact"), (BLUE, "momentum"), (ORANGE, "speed")))


def throw(d, s, j, u):
    z = data("throw")
    o = z["land"]
    r_ = .225 - .09
    if j == 0:
        big(d, 30, 250, "1.4 cm", "from the middle of the hoop")
        d.text((30 * X, 282 * X), "The hoop leaves the ball 13.5 cm of room each way.", font=font(13 * X), fill=MUTE, anchor="ls")
        big(d, 30, 330, "561 Nm", "the hardest any motor works")
        return
    n = int(360 * max(0, s["cloud"] - .1) / .9) if j == 1 else int(360 + (8000 - 360) * min(1, u * 1.6)) if j == 2 else 8000
    cx, cy, k = 108, 268, 230
    q = np.hypot(*o[:n].T) < r_
    for a, c in ((~q, ORANGE), (q, GREEN)):
        pts = o[:n][a]
        for x, y in pts[:: max(1, n // 2200)]:
            a_, b = (cx + y * k) * X, (cy - x * k) * X
            if 14 * X < a_ < 214 * X and 182 * X < b < 366 * X:
                d.ellipse((a_ - X, b - X, a_ + X, b + X), fill=c)
    w, v = np.linalg.eigh(z["C"])
    a = np.linspace(0, 2 * np.pi, 80)
    for m in (1, 2):
        e = (v @ (np.sqrt(w)[:, None] * m * np.stack([np.cos(a), np.sin(a)]))).T
        d.line([((cx + y * k) * X, (cy - x * k) * X) for x, y in e], fill=INK, width=X)
    d.ellipse(((cx - r_ * k) * X, (cy - r_ * k) * X, (cx + r_ * k) * X, (cy + r_ * k) * X), outline=RED, width=2 * X)
    d.text((228 * X, 200 * X), "said before", font=font(13 * X), fill=MUTE, anchor="ls")
    d.text((228 * X, 230 * X), "63.6 %", font=font(28 * X, "Bold"), fill=INK, anchor="ls")
    d.text((228 * X, 262 * X), f"counted, {n:,} throws", font=font(13 * X), fill=MUTE, anchor="ls")
    d.text((228 * X, 292 * X), f"{100 * q.mean():.1f} %" if n else "", font=font(28 * X, "Bold"), fill=GREEN, anchor="ls")
    d.text((228 * X, 322 * X), "red: room in the hoop", font=font(12 * X), fill=RED, anchor="ls")
    d.text((228 * X, 340 * X), "black: 1 and 2 standard", font=font(12 * X), fill=INK, anchor="ls")
    d.text((228 * X, 355 * X), "deviations, predicted", font=font(12 * X), fill=INK, anchor="ls")


ORDER = list(plan.TITLES)


def panel(name, s, j, u):
    im = Image.new("RGB", ((W - PW) * X, PH * X), PAPER)
    d = ImageDraw.Draw(im)
    way, what = plan.TITLES[name]
    d.text((24 * X, 20 * X), f"WAY {ORDER.index(name) + 1} OF 9", font=font(12 * X, "Bold"), fill=BLUE, anchor="lt")
    lines = wrap(d, way, font(22 * X, "Bold"), 380 * X)
    for i, t in enumerate(lines[:2]):
        d.text((24 * X, (39 + 27 * i) * X), t, font=font(22 * X, "Bold"), fill=INK, anchor="lt")
    f = formula(plan.FORMULA[name], 20)
    top = 39 + 27 * len(lines) + 6
    room = 170 - 12 - top
    k = min(1.0, room * X / f.height, 370 * X / f.width)
    f = f.resize((max(1, int(f.width * k)), max(1, int(f.height * k))), Image.LANCZOS)
    im.paste(f, (24 * X, int((top + (room - f.height / X) / 2) * X)), f)
    globals()[name](d, s, j, u)
    y = 384
    d.line((24 * X, (y - 7) * X, 402 * X, (y - 7) * X), fill=LINE, width=X)
    for a, b in plan.WORDS[name]:
        d.text((24 * X, y * X), a, font=font(14 * X, "SemiBold"), fill=INK, anchor="lt")
        w = d.textlength(a, font=font(14 * X, "SemiBold")) / X
        rest = wrap(d, b, font(14 * X), (374 - w - 8) * X)
        d.text(((32 + w) * X, y * X), rest[0], font=font(14 * X), fill=MUTE, anchor="lt")
        if len(rest) > 1:
            y += 17
            d.text(((32 + w) * X, y * X), rest[1], font=font(14 * X), fill=MUTE, anchor="lt")
        y += 23
    return im.resize((W - PW, PH), Image.LANCZOS)


@lru_cache(8)
def band(name, a, b, finished):
    im = Image.new("RGB", (W, H - PH), BAND)
    d = ImageDraw.Draw(im)
    y = 22
    for t in wrap(d, a, font(29, "SemiBold"), 1226):
        d.text((27, y), t, font=font(29, "SemiBold"), fill=INK, anchor="lt")
        y += 38
    y += 8
    for t in wrap(d, b, font(20), 1226):
        d.text((27, y), t, font=font(20), fill=MUTE, anchor="lt")
        y += 27
    if name:
        x = 27
        d.text((x, 172), "Used in", font=font(15), fill=MUTE, anchor="lm")
        x += 70
        for t in plan.USED[name]:
            w = d.textlength(t, font=font(15, "Medium"))
            d.rounded_rectangle((x, 158, x + w + 24, 186), 14, fill=(232, 240, 252))
            d.text((x + 12, 172), t, font=font(15, "Medium"), fill=(20, 80, 160), anchor="lm")
            x += w + 34
        now = ORDER.index(name)
        for i, n in enumerate(ORDER):
            x = 27 + i * 137
            done = i < now or (i == now and finished)
            d.rounded_rectangle((x, 201, x + 125, 207), 3, fill=GREEN if done else BLUE if i == now else (226, 228, 232))
            d.text((x, 213), plan.TITLES[n][1], font=font(13, "SemiBold" if i == now else "Regular"), fill=INK if i == now else MUTE, anchor="lt")
    return im


@lru_cache(4)
def picture(k):
    f = PICS / f"{k}.jpg"
    if f.stat().st_size < 100:                   # two halves side by side
        im = Image.new("RGB", (PW, PH), (255, 255, 255))
        for x, side in ((0, "l"), (429, "r")):
            im.paste(Image.open(PICS / f"{k}.{side}.jpg").convert("RGB").crop((0, 0, 425, PH)), (x, 0))
        return im
    return Image.open(f).convert("RGB")


# ------------------------------------------------------------------------------------------------------------------ cards without a picture
def show(u, a, b=.06):
    return max(0.0, min(1.0, (u - a) / b))


def fade(bg, c, k):
    return tuple(int(p + (q - p) * k) for p, q in zip(bg, c))


def title(d, im, u):
    d.rectangle((0, 0, W, H), fill=SUN)
    d.text((90, 210), "Nine ways to know", font=font(82, "Bold"), fill=INK, anchor="ls")
    d.text((90, 306), "a simulation is right", font=font(82, "Bold"), fill=INK, anchor="ls")
    d.text((94, 380), "Physics and engineering in X3D and Blender", font=font(30), fill=INK, anchor="ls")
    for i, n in enumerate(ORDER):
        k = show(u, .25 + .05 * i)
        x, y = 94 + (i % 3) * 370, 470 + (i // 3) * 62
        d.text((x, y), str(i + 1), font=font(30, "Bold"), fill=fade(SUN, INK, k), anchor="ls")
        d.text((x + 34, y), plan.TITLES[n][1], font=font(24, "Medium"), fill=fade(SUN, INK, k), anchor="ls")


def why(d, im, u):
    d.rectangle((0, 0, W, H), fill=PAPER)
    d.text((60, 84), "Why this matters now", font=font(42, "Bold"), fill=INK, anchor="ls")
    d.text((60, 118), "Robots, games and buildings are now tried out in simulators first. A wrong simulator teaches wrong lessons.", font=font(19), fill=MUTE, anchor="ls")
    for x, at_, n, c, lines, src in (
            (60, .06, "40 of 44", RED, ("times that a robot failed to put things", "into containers, the physics engine had made", "up a contact that was not there."), "SIMUGUARD, October 2026, five tasks in PhysX 5.3"),
            (660, .36, "0 of 3", ORANGE, ("engines were faithful in every test when", "Isaac Sim, Genesis and Newton were held", "against measurements of real objects."), "GAUGE, August 2026, 22 kinds of task")):
        k = show(u, at_)
        d.rounded_rectangle((x, 170, x + 560, 500), 14, fill=fade(PAPER, (255, 255, 255), k), outline=fade(PAPER, LINE, k), width=2)
        d.text((x + 32, 268), n, font=font(74, "Bold"), fill=fade(PAPER, c, k), anchor="ls")
        for i, t in enumerate(lines):
            d.text((x + 34, 328 + 34 * i), t, font=font(23), fill=fade(PAPER, INK, k), anchor="ls")
        d.text((x + 34, 470), src, font=font(17), fill=fade(PAPER, MUTE, k), anchor="ls")
    k = show(u, .66)
    d.text((60, 580), "Nobody can check everything. But you can know nine good ways to check,", font=font(27, "SemiBold"), fill=fade(PAPER, INK, k), anchor="ls")
    d.text((60, 618), "and let the file carry them wherever it goes.", font=font(27, "SemiBold"), fill=fade(PAPER, INK, k), anchor="ls")


def rows():
    r = json.loads((HERE.parent / "results" / "exams.json").read_text())
    out = []
    for name, files in (("Rolling balls", ["tautochrone"]), ("Spinning handle", ["wrench"]), ("Dominoes", ["dominoes"]), ("Stone arch", ["arch-stands", "arch-falls"]), ("Tower crane", ["crane"]), ("Robot throw", ["throw"])):
        cells = []
        for e in ("mujoco", "kamino", "rapier", "bullet", "blender"):
            q = [x["pass"] for x in r if x["engine"] == e and x["file"].removesuffix(".x3d") in files]
            cells.append(None if None in q or not q else (sum(q), len(q)))
        out.append((name, cells))
    return out


def engines(d, im, u):
    d.rectangle((0, 0, W, H), fill=PAPER)
    d.text((60, 84), "Five engines sat the same exams", font=font(42, "Bold"), fill=INK, anchor="ls")
    d.text((60, 118), "Each reads the question from the X3D file. Right answers out of questions asked.", font=font(19), fill=MUTE, anchor="ls")
    cols = ["MuJoCo 4.2", "Newton 1.9", "Rapier 0.36", "Bullet 3.2", "Blender 5.3"]
    x0, dx, y0, dy = 330, 186, 176, 47
    for i, c in enumerate(cols):
        d.text((x0 + dx * i + 60, y0 - 12), c, font=font(19, "SemiBold"), fill=INK, anchor="ms")
    for r_, (name, cells) in enumerate(rows()):
        y = y0 + dy * r_
        k = show(u, .03 + .05 * r_)
        d.line((60, y, 1220, y), fill=LINE)
        d.text((60, y + 24), name, font=font(20, "Medium"), fill=fade(PAPER, INK, k), anchor="lm")
        for i, c in enumerate(cells):
            x = x0 + dx * i + 60
            if c is None:
                d.text((x, y + 24), "not tried", font=font(16), fill=fade(PAPER, MUTE, k), anchor="mm")
                continue
            ok = c[0] == c[1]
            d.rounded_rectangle((x - 44, y + 7, x + 44, y + 41), 8, fill=fade(PAPER, (214, 243, 235) if ok else (253, 222, 208), k))
            d.text((x, y + 24), f"{c[0]} of {c[1]}", font=font(18, "Bold"), fill=fade(PAPER, (0, 110, 88) if ok else (176, 60, 12), k), anchor="mm")
    notes = (("Rapier", "feels bumps where 240 flat pieces make a smooth curve. On one flat piece it is exact."),
             ("Newton's Kamino", "holds the arch as well as MuJoCo, but drifts on the spinning handle. Probably single-precision rounding."),
             ("Bullet, and Blender which uses it,", "let the arch fall too early. Everything else they get right."))
    for i, (a, b) in enumerate(notes):
        k = show(u, .42 + .14 * i)
        y = 512 + 50 * i
        d.text((60, y), a, font=font(20, "SemiBold"), fill=fade(PAPER, INK, k), anchor="ls")
        w = d.textlength(a + " ", font=font(20, "SemiBold"))
        d.text((60 + w, y), b, font=font(20), fill=fade(PAPER, INK, k), anchor="ls")
    d.text((60, 676), "No engine is best at everything. That is why the exam travels with the file.", font=font(22, "SemiBold"), fill=fade(PAPER, BLUE, show(u, .82)), anchor="ls")


CODE = (("<RigidBodyCollection gravity=\"0 -9.81 0\">", 0), ("  <MetadataSet name=\"exam\" reference=\"x3d-exam/1\">", 1), ("    <MetadataSet name=\"time between flips\">", 1),
        ("      <MetadataString name=\"probe\"     value='\"flips\" \"wrench\" \"y\" \"1\"'/>", 1), ("      <MetadataDouble name=\"expected\"  reference=\"s\" value=\"4.0745\"/>", 2), ("      <MetadataDouble name=\"tolerance\" reference=\"s\" value=\"0.0407\"/>", 2),
        ("      <MetadataString name=\"formula\"   value='\"T = 2 K(m) / n\"'/>", 3), ("      <MetadataString name=\"source\"    value='\"Landau and Lifshitz\"'/>", 3), ("  <RigidBody DEF=\"wrench-body\" mass=\"18.56\" inertia=\"…\"", 0), ("             angularVelocity=\"0 7 0.02\"> … </RigidBody>", 0), ("</RigidBodyCollection>", 0))
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"


def file(d, im, u):
    d.rectangle((0, 0, W, H), fill=PAPER)
    d.text((60, 84), "The question and its answer live in the X3D file", font=font(42, "Bold"), fill=INK, anchor="ls")
    d.rounded_rectangle((60, 120, 1220, 520), 14, fill=(28, 32, 42))
    f = ImageFont.truetype(MONO, 20)
    on = 1 if u < .33 else 2 if u < .6 else 3
    tint = {1: (120, 190, 255), 2: (110, 230, 190), 3: (255, 190, 120)}
    for i, (t, g) in enumerate(CODE):
        c = tint[g] if g and g <= on else (120, 126, 140) if g else (214, 218, 226)
        d.text((88, 146 + 32.5 * i), t, font=f, fill=c, anchor="lt")
    for i, (t, g) in enumerate((("What to measure", 1), ("What must come out, and how close", 2), ("Why we believe it", 3))):
        k = show(u, (.04, .33, .6)[i])
        x = (60, 300, 720)[i]
        d.ellipse((x, 551, x + 14, 565), fill=fade(PAPER, {1: BLUE, 2: GREEN, 3: ORANGE}[g], k))
        d.text((x + 24, 558), t, font=font(20, "SemiBold"), fill=fade(PAPER, INK, k), anchor="lm")
    d.text((60, 640), "Any viewer still plays the scene. Any engine can open it and sit the exam:", font=font(21), fill=INK, anchor="ls")
    d.text((60, 676), "python -m exam scenes/wrench.x3d --engine rapier", font=ImageFont.truetype(MONO, 20), fill=BLUE, anchor="ls")


def blender(d, im, u):
    d.rectangle((0, 0, W, H), fill=PAPER)
    d.text((60, 84), "Through Blender and back", font=font(42, "Bold"), fill=INK, anchor="ls")
    d.text((60, 118), "Our add-on opens each file in Blender 5.3 and saves it again. Then the copy sits the exam.", font=font(19), fill=MUTE, anchor="ls")
    for i, (a, b) in enumerate((("X3D", "question, answer, motion"), ("Blender 5.3", "objects, keyframes, rigid bodies"), ("X3D copy", "is the motion still right?"))):
        k, x = show(u, .02 + .08 * i), 60 + 410 * i
        d.rounded_rectangle((x, 156, x + 340, 266), 14, fill=fade(PAPER, (SUN, (255, 224, 205), (207, 240, 231))[i], k))
        d.text((x + 24, 204), a, font=font(28, "Bold"), fill=fade(PAPER, INK, k), anchor="ls")
        d.text((x + 24, 238), b, font=font(18), fill=fade(PAPER, INK, k), anchor="ls")
        if i:
            c = fade(PAPER, INK, k)
            d.line((x - 56, 211, x - 18, 211), fill=c, width=4)
            d.polygon([(x - 26, 201), (x - 10, 211), (x - 26, 221)], fill=c)
    k = show(u, .3)
    d.text((60, 338), "On the first trip, the flood came back 39 % too slow.", font=font(28, "SemiBold"), fill=fade(PAPER, RED, k), anchor="ls")
    for i, t in enumerate(("Our file had two clocks, one of 4 seconds and one of 8. Blender has a single timeline, so one ran at the wrong pace.", "The exam caught it before anyone had looked at a picture.")):
        d.text((60, 376 + 32 * i), t, font=font(21), fill=fade(PAPER, INK, show(u, .36 + .05 * i)), anchor="ls")
    y, k = 500, show(u, .62)
    for x, big_, c, t in ((60, "3.32", RED, "metres a second, first copy"), (440, "5.46", GREEN, "after the fix"), (820, "5.46", INK, "exact")):
        d.text((x, y), big_, font=font(54, "Bold"), fill=fade(PAPER, c, k), anchor="ls")
        d.text((x, y + 32), t, font=font(19), fill=fade(PAPER, MUTE, k), anchor="ls")
    d.text((60, 640), TRIP, font=font(21, "SemiBold"), fill=fade(PAPER, INK, show(u, .78)), anchor="ls")


TRIP = "Now ten of the eleven copies pass. The ball track, 1,920 pieces, was too slow to save and is still open."


def wheel(d, im, u):
    d.rectangle((0, 0, W, H), fill=PAPER)
    d.text((60, 84), "The flywheel", font=font(42, "Bold"), fill=INK, anchor="ls")
    steps = (("Say the answer first", "maths, before any run"), ("Let engines answer", "five of them, one file"), ("Plant a fault", "9 of 9 were caught"), ("Keep it as a test", "inside the X3D file"), ("Change something", "Blender, engine, design"))
    cx, cy, R = 330, 410, 205
    n = len(steps)
    at = lambda a, r=R: (cx + r * math.sin(a), cy - r * math.cos(a))
    run = u * 2 * math.pi * 1.6
    d.ellipse((cx - R, cy - R, cx + R, cy + R), outline=(214, 218, 226), width=16)
    d.arc((cx - R, cy - R, cx + R, cy + R), math.degrees(run) - 90 - 70, math.degrees(run) - 90, fill=BLUE, width=16)
    for i, (a, b) in enumerate(steps):
        g = 2 * math.pi * i / n
        x, y = at(g)
        lit = run >= g
        d.ellipse((x - 27, y - 27, x + 27, y + 27), fill=PAPER)
        d.ellipse((x - 23, y - 23, x + 23, y + 23), fill=GREEN if lit else (190, 195, 204))
        d.text((x, y), str(i + 1), font=font(23, "Bold"), fill=(255, 255, 255), anchor="mm")
        k = show(run / (2 * math.pi), i / n - .001, .03)
        yy = 190 + 76 * i
        d.text((650, yy), str(i + 1), font=font(26, "Bold"), fill=fade(PAPER, GREEN, k), anchor="ls")
        d.text((688, yy), a, font=font(26, "SemiBold"), fill=fade(PAPER, INK, k), anchor="ls")
        d.text((688, yy + 27), b, font=font(18), fill=fade(PAPER, MUTE, k), anchor="ls")
    d.text((cx, cy - 6), "each turn", font=font(22), fill=MUTE, anchor="ms")
    d.text((cx, cy + 22), "adds a test", font=font(22, "SemiBold"), fill=INK, anchor="ms")
    k = show(u, .7)
    d.text((650, 612), "The tenth experiment is cheaper than the first,", font=font(23, "SemiBold"), fill=fade(PAPER, BLUE, k), anchor="ls")
    d.text((650, 644), "because the first nine keep checking it.", font=font(23, "SemiBold"), fill=fade(PAPER, BLUE, k), anchor="ls")


def end(d, im, u):
    d.rectangle((0, 0, W, H), fill=SUN)
    d.text((90, 210), "A picture can look right.", font=font(60, "Bold"), fill=INK, anchor="ls")
    d.text((90, 288), "Only a check can be right.", font=font(60, "Bold"), fill=INK, anchor="ls")
    for i, t in enumerate(("Study models, not for construction. No engineer has signed them.", "Masts, columns, ropes, houses and people are scenery added in Blender.", "The arch, wrench, balls, dominoes, cranes, towers and robot move as their X3D files say.", "Solved on one 4-core computer. MuJoCo 4.2, Newton 1.9, Rapier 0.36, Bullet 3.2, Blender 5.3.")):
        d.text((94, 400 + 38 * i), t, font=font(21), fill=INK, anchor="ls")


def draw(f):
    i, name, kind, j, u, t, s, a, b = f
    if kind == "card":
        im = Image.new("RGB", (W, H), PAPER)
        globals()[name](ImageDraw.Draw(im), im, u)
        return im
    im = Image.new("RGB", (W, H), BAND)
    if kind == "open":                           # the opening has no panel: the picture fills the width
        im.paste(picture(plan.key(name, s)).resize((W, 719), Image.BICUBIC).crop((0, 70, W, 70 + 530)), (0, 0))
        d = ImageDraw.Draw(im)
        d.rectangle((0, 530, W, H), fill=BAND)
        for k, line in enumerate(wrap(d, a, font(33, "SemiBold"), 1220)):
            d.text((30, 556 + 42 * k), line, font=font(33, "SemiBold"), fill=INK, anchor="lt")
        d.text((30, 650), b, font=font(22), fill=MUTE, anchor="lt")
        lean = s["t"] * .5
        if lean < 13.75:
            d.rounded_rectangle((1096, 24, 1256, 84), 10, fill=(255, 255, 255))
            d.text((1176, 54), f"{lean:.1f}°", font=font(34, "Bold"), fill=INK, anchor="mm")
        return im
    im.paste(picture(plan.key(name, s)), (0, 0))
    if name == "dominoes" and s["split"]:
        d = ImageDraw.Draw(im)
        for x, t_ in ((14, "small row, half speed"), (443, "big row, full speed")):
            d.rounded_rectangle((x, 14, x + 24 + d.textlength(t_, font=font(16, "SemiBold")), 44), 7, fill=(255, 255, 255))
            d.text((x + 12, 29), t_, font=font(16, "SemiBold"), fill=INK, anchor="lm")
    im.paste(panel(name, s, j, u), (PW, 0))
    im.paste(band(name, a, b, a.startswith("Way")), (0, PH))
    return im


if __name__ == "__main__":
    DATA, PICS, OUT = map(Path, sys.argv[1:4])
    F = list(plan.frames())
    if len(sys.argv) > 4:
        for n in map(int, sys.argv[4:]):
            draw(F[n]).save(OUT.with_name(f"cut{n:05d}.png"))
        sys.exit()
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(plan.FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
                          "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(OUT)], stdin=subprocess.PIPE)
    for f in F:
        p.stdin.write(draw(f).tobytes())
    p.stdin.close()
    sys.exit(p.wait())
else:
    DATA = PICS = OUT = None
