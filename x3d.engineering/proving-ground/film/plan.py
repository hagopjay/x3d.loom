"""What happens when. The camera (stage.py) and the words and charts (cut.py) both read this file, so they cannot drift apart.

A shot is (seconds, headline, second line, state), where state(u) with u from 0 to 1 gives what the set should show: a small dictionary.
Two frames with the same state are rendered once."""
FPS = 24


def lerp(a, b):
    return lambda u: a + (b - a) * u


def ease(a, b):
    return lambda u: a + (b - a) * u * u * (3 - 2 * u)


def S(**k):
    """A state from numbers and functions of u."""
    return lambda u: {n: round(v(u), 5) if callable(v) else v for n, v in k.items()}


TITLES = {
    "balls": ("Compare with an exact formula", "Rolling balls"), "wrench": ("Watch what must never change", "Spinning handle"), "dominoes": ("No formula? Find a symmetry", "Dominoes"),
    "arch": ("Trap the answer between two bounds", "Stone arch"), "crane": ("Predict the error, then cancel it", "Tower crane"), "tower": ("Find what does not depend on you", "Tower"),
    "bridge": ("Test the derivative that steers you", "Bridge"), "flood": ("Keep nature's books balanced", "Dam break"), "throw": ("Say the odds first, then count", "Robot throw"),
}
WORDS = {
    "balls": (("Cycloid", "the curve a dot on a rolling wheel draws"), ("Tautochrone", "“same time”, from any start"), ("7/5", "a rolling ball acts heavier, because it also spins")),
    "wrench": (("Moment of inertia", "how hard a shape is to spin up"), ("Angular momentum", "blue arrow: it never turns"), ("Integrator", "the rule that steps time forward")),
    "dominoes": (("Froude scaling", "4 × the size takes 2 × the time"), ("Similarity", "same shape, same friction, same motion"), ("Wave speed", "how fast the falling runs along the row")),
    "arch": (("Thrust line", "the path of the push through the stones"), ("Voussoir", "one wedge-shaped stone of an arch"), ("Hinge", "where the line touches an edge, a joint opens")),
    "crane": (("Period", "one full swing, here 8.3 seconds"), ("Input shaping", "a command that undoes its own swing"), ("Residual sway", "the swing left when the trolley has stopped")),
    "tower": (("Resonance", "small pushes in step build a large swing"), ("Tuned mass damper", "a weight that swings against the building"), ("Fixed points P, Q", "same sway for every damper")),
    "bridge": (("Topology optimisation", "the computer decides where holes go"), ("Compliance", "how much the bridge gives under its load"), ("Sensitivity", "how much one brick matters")),
    "flood": (("Bore", "a moving wall of water"), ("Shallow water equations", "Saint-Venant, 1871"), ("Conservative form", "what leaves one cell enters the next")),
    "throw": (("Standard deviation", "the usual size of an error"), ("Error propagation", "carry small errors through the formula"), ("Confidence interval", "how far luck may move the count")),
}
USED = {
    "balls": ("Game tracks", "Ball bearings", "Clocks", "Engine testing"), "wrench": ("Satellites", "Drones", "Game physics", "Robot grippers"), "dominoes": ("Game levels", "Film miniatures", "Ship models", "Wind tunnels"),
    "arch": ("Architecture", "Bridges", "Heritage repair", "Construction"), "crane": ("Construction", "Robot arms", "Ports", "Factories"), "tower": ("Skyscrapers", "Earthquake design", "Machine tools", "Wind turbines"),
    "bridge": ("CAD", "CAE", "3D printing", "Lightweight parts"), "flood": ("Flood warning", "Game water", "Harbours", "Dams"), "throw": ("Robotics", "Machine learning", "Game balance", "Quality control"),
}
FORMULA = {
    "balls": r"$T=\pi\sqrt{\dfrac{7\,r}{5\,g}}=1.187\ \mathrm{s}$", "wrench": r"$T=\dfrac{2\,K(m)}{n}=4.07\ \mathrm{s}$", "dominoes": r"$\dfrac{v_{\mathrm{big}}}{v_{\mathrm{small}}}=\sqrt{4}=2$",
    "arch": r"$\max\,\tan\alpha\;=\;\min\,\tan\alpha\;\Rightarrow\;13.4^{\circ}$", "crane": r"$\mathrm{sway}=\dfrac{L}{L_e}\,\dfrac{|A(\omega)|}{\omega}$", "tower": r"$H_P=H_Q=\sqrt{1+\dfrac{2}{\mu}}=6.4$",
    "bridge": r"$\dfrac{\partial c}{\partial x_e}=-p\,x_e^{\,p-1}\,u_e^{T}k_0u_e$", "flood": r"$s=\dfrac{h_2\,u_2}{h_2-h_1}=5.46\ \mathrm{m/s}$", "throw": r"$P=\iint_{\mathrm{hoop}}N(0,\,J\Sigma J^{T})=63.6\,\%$",
}

ARCH_T = 27.4                                    # seconds into the tilt test when it lets go (13.7 degrees at half a degree a second)
FILM = [
    ("arch", [
        (6.5, "Thirteen stones, no mortar. The ground is slowly leaning. Will the arch fall?", "Every simulation gives an answer. None of them tells you if the answer is right.", S(t=lerp(24.6, 27.0), cam=lerp(0, .15), line=0)),
        (5.5, "Maths said when, before the simulation ran.", "This film is about how to know. Nine experiments, nine ways to check.", S(t=lerp(27.0, 29.6), cam=lerp(.15, .28), line=0)),
    ], "open"),
    ("title", [(6.5, "", "", S(k=0))], "card"),
    ("why", [(12, "", "", S(k=0))], "card"),
    ("balls", [
        (6.5, "Four balls wait at four heights. Which one reaches the bottom first?", "The track is a cycloid. The balls roll without slipping.", S(t=0, set=0, cam=ease(0, .3))),
        (7.5, "None of them. They arrive together, after 1.187 seconds, and again on every swing.", "Christiaan Huygens proved this in 1673, looking for a perfect clock. Shown at half speed.", S(t=lerp(0, 3.75), set=0, cam=lerp(.3, .55))),
        (8.5, "Now a plain circle, the shape most of us would have built. The highest ball comes late.", "From 60 degrees it takes 1.274 seconds. The exact formula for a circle says that too.", S(t=lerp(0, 4.25), set=1, cam=lerp(.55, .8))),
        (7, "Way 1: if an exact formula exists, use it. MuJoCo came within 0.06 %.", "An engine that fails this should not be trusted with anything harder.", S(t=4.25, set=1, cam=.8)),
    ], ""),
    ("wrench", [
        (8, "A handle spins in free fall. Nothing touches it. Still, it turns over, again and again.", "Vladimir Dzhanibekov saw a nut do this in orbit in 1985. Euler's equations had it two centuries earlier.", S(t=lerp(0, 8), cam=lerp(0, .5))),
        (7, "The time between two flips follows from shape and spin alone: 4.07 seconds.", "Three of our five engines agree. Two drift. More on them later.", S(t=lerp(8, 12), cam=lerp(.5, .75))),
        (8, "Nothing pushes, so its energy may not change. These are three ways to step time.", "After 12 seconds simple Euler steps have invented 2 % energy. Runge-Kutta: nothing you could measure.", S(t=lerp(0, 8), cam=lerp(.75, 1))),
        (6.5, "Way 2: watch something that must never change. It shows errors that look fine.", "It matters for satellites and drones, and for every game where things are thrown.", S(t=8, cam=1)),
    ], ""),
    ("dominoes", [
        (7.5, "Nobody has an exact formula for a row of falling dominoes. So what do we compare with?", "The back row is four times the size of the front row. Same shape, same friction, same gravity.", S(t=lerp(0, 4.4), split=0, cam=lerp(0, 1))),
        (8.5, "Size itself. Four times bigger must mean exactly twice as slow.", "Left: the small row, slowed to half speed. Right: the big row. The same picture.", S(t=lerp(.4, 4.6), split=1, cam=lerp(0, 1))),
        (7, "Way 3: no formula? Find a symmetry. The rule says 2 times the speed; we measured 1.99.", "William Froude used this rule on model ships in the 1870s. Film makers slow down miniatures for the same reason.", S(t=4.6, split=1, cam=1)),
    ], ""),
    ("arch", [
        (8.5, "The red line is the path of the push inside the stones. It shifts as the ground leans.", "Robert Hooke, 1675: as hangs the flexible line, so but inverted will stand the rigid arch.", S(t=lerp(0, 20), cam=lerp(.1, .3), line=1)),
        (8.5, "If a line fits inside the stones, the arch stands. If any way of falling pays off, it falls.", "One gives a floor under the answer, the other a ceiling. Here they meet, at 13.4 degrees.", S(t=lerp(20, 26.7), cam=lerp(.3, .5), line=1)),
        (6, "It lets go at 13.7. It needs a moment to get moving.", "Held still half a degree below the limit it stands. Half a degree above, it falls.", S(t=lerp(26.9, 29.7), cam=lerp(.5, .6), line=0)),
        (7, "Way 4: trap the answer between two bounds. Then you need no simulation at all.", "Engineers judge stone bridges and cathedrals this way.", S(t=29.7, cam=.6, line=0)),
    ], ""),
    ("crane", [
        (8.5, "Three cranes, the same wall panel, the same 14 metres.", "Shown three times faster than real.", S(t=lerp(0, 16), cam=lerp(0, .35))),
        (8.5, "Orange just drives and stops. Its panel swings 2.2 metres each way.", "Green gets its command in two halves, half a swing apart. The second half cancels the swing of the first.", S(t=lerp(16, 32), cam=lerp(.35, .7))),
        (8, "Blue was timed for a rope that is 44 % too long. Even its error was predicted: 67 centimetres.", "Green keeps 8 millimetres. MuJoCo, Rapier and Bullet all agree with the formula.", S(t=lerp(32, 40), cam=lerp(.7, .9))),
        (6.5, "Way 5: a good model also tells you how wrong you will be when you are wrong.", "The same trick runs in cranes, robot arms, disk drives and camera drones.", S(t=40, cam=.9)),
    ], ""),
    ("tower", [
        (9.5, "Two equal towers, one earthquake. The blue one carries a swinging weight on its roof.", "The weight is 5 % of the mass that sways. Taipei 101 has one of 660 tonnes.", S(t=lerp(2, 16.2), cam=lerp(0, .4))),
        (7.5, "Now the ground is still. The orange tower keeps swaying 25 centimetres. The blue one has stopped.", "Its ten natural frequencies are known exactly, so we can check the model before we shake it.", S(t=lerp(16.2, 27.5), cam=lerp(.4, .7))),
        (8.5, "Try weak dampers and strong ones. Every curve passes through the same two points.", "Ormondroyd and Den Hartog, 1928. If your curves miss P and Q, your model is wrong.", S(t=27.5, cam=.7)),
        (6.5, "Way 6: look for something that must not depend on your choices.", "It is the cheapest test there is: change a setting, and see if the wrong thing moves.", S(t=27.5, cam=.7)),
    ], ""),
    ("bridge", [
        (10, "A solid block of steel is told: keep 11 % of yourself, and give as little as you can.", "115,200 bricks, 70 rounds. Nobody drew this shape.", S(it=lerp(0, 69), cam=lerp(0, .6), crowd=0)),
        (8, "A derivative steers it: how much does each brick matter? Get it wrong and it still looks good.", "It is just not the best any more. So we test it against plain differences: they agree to 7 digits.", S(it=69, cam=lerp(.6, 1), crowd=1)),
        (7.5, "With the same steel it is 29 % stiffer than the best plain girder bridge we tried.", "Two finite element programs, ours and scikit-fem, agree to 13 digits.", S(it=69, cam=1, crowd=1)),
        (6, "Way 7: if a derivative steers you, test the derivative.", "The X3D file is ready to look at, and a 1:100 copy is ready to print.", S(it=69, cam=1, crowd=1)),
    ], ""),
    ("flood", [
        (10, "A dam three metres deep vanishes. A wall of water runs down the valley.", "In an open channel its speed is known exactly: 5.46 metres a second.", S(t=lerp(0, 9.9), cam=lerp(0, .7))),
        (8.5, "Two programs, the same equations on paper. One balances momentum, the other balances speed.", "The orange one runs 15 % slow. As a flood warning it would tell people they have time.", S(t=9.9, cam=lerp(.7, .75))),
        (7.5, "A finer grid does not save it. It only gets more certain of the wrong number.", "4.66, 4.64, 4.63, 4.62 metres a second. The truth is 5.46.", S(t=9.9, cam=.75)),
        (6.5, "Way 8: conserve what nature conserves, cell by cell.", "Water, momentum, heat, money: what leaves one place must arrive in another.", S(t=9.9, cam=.75)),
    ], ""),
    ("throw", [
        (7.5, "The arm plans one perfect throw. Motors do the rest.", "The ball passes 1.4 centimetres from the middle of the hoop. Shown at a third of the speed.", S(t=lerp(.35, 2.35), cloud=0, cam=lerp(0, .3))),
        (8.5, "Real hands are never steady. So first the maths says the odds: 63.6 %.", "Speed varies by 1.2 %, aim by about one degree. Then the robot throws, again and again.", S(t=2.35, cloud=lerp(0, 1), cam=lerp(.3, .6))),
        (8, "Then we count: 8,000 throws, 5,087 hits. That is 63.6 %.", "Luck alone may move that count by about one point either way. Ours is well inside.", S(t=2.35, cloud=1, cam=.6)),
        (6.5, "Way 9: when luck is involved, say the odds first, and then count.", "This is how a robot earns trust: not one good video, but a promise that holds.", S(t=2.35, cloud=1, cam=.6)),
    ], ""),
    ("engines", [(13, "", "", S(k=0))], "card"),
    ("file", [(12, "", "", S(k=0))], "card"),
    ("blender", [(12, "", "", S(k=0))], "card"),
    ("wheel", [(14, "", "", S(k=0))], "card"),
    ("end", [(7, "", "", S(k=0))], "card"),
]


def frames():
    """(scene number, set, kind, shot number, u in the shot, seconds in the scene, state, headline, second line) for every frame."""
    for i, (name, shots, kind) in enumerate(FILM):
        t = 0.0
        for j, (sec, a, b, state) in enumerate(shots):
            n = round(sec * FPS)
            for k in range(n):
                yield i, name, kind, j, k / max(1, n - 1), t + k / FPS, state(k / max(1, n - 1)), a, b
            t += sec


def key(name, state):
    return name + "-" + "_".join(f"{k}{v:g}" for k, v in state.items())


if __name__ == "__main__":
    F = list(frames())
    print(len(F) / FPS, "seconds;", len({key(f[1], f[6]) for f in F if f[2] != "card"}), "pictures to render")
