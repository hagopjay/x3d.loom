"""Station 3, a symmetry. Nobody has an exact formula for falling dominoes, but nature gives a rule that needs none.

Make everything k times larger with the same gravity and friction, and the same motion happens sqrt(k) times slower (Froude, 1870s). The wave
in the big row must run at sqrt(k) times the speed of the small one. An engine with a hidden length or time in it breaks this rule."""
import math

from exam.scene import Body, Exam, Scene, Shape, box_mass

BIG, COUNT = 4, 24
H, T, W, GAP = .5, .075, .25, .20               # the small domino, metres; GAP is the free space between two


def row(tag, k, z, colours, n=COUNT):
    size = [T * k, H * k, W * k]
    m, I = box_mass(size, 600)
    out = []
    for i in range(n):
        v = math.sqrt(9.81 * H * k) * .35 if i == 0 else 0      # the first one gets a push that also scales by sqrt(k)
        out.append(Body(f"{tag}{i}", [Shape("box", size)], m, I, (i * (T + GAP) * k, H * k / 2, z), v=(v * .5, 0, 0), w=(0, 0, -v / (H * k)), colour=colours[i % len(colours)]))
    return out


def scene(step=.0005, big=BIG):
    floor = Body("floor", [Shape("box", [60, .2, 30], (12, -.1, 0))], colour="0.84 0.86 0.89")
    b = [floor] + row("small", 1, 3.0, ("0.96 0.45 0.19", "0.98 0.75 0.14")) + row("big", big, -1.5, ("0.15 0.49 0.88", "0 0.72 0.58"))
    a, z = 6, COUNT - 5
    e = [Exam("how much faster the big wave runs", "pace_ratio", [f"small{a}", f"small{z}", f"big{a}", f"big{z}", 10], math.sqrt(big), .02 * math.sqrt(big), "times", "v_big / v_small = sqrt(k)", "Froude, 1870s: same shape, same gravity, same friction")]
    return Scene("domino-scale", b, [], e, (0, -9.81, 0), .35, step, 6.0, ((9, 5, 17), (10, 1, 0)), "Two rows of dominoes, one four times the size of the other.")
