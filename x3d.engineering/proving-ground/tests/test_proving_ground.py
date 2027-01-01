"""python -m pytest tests -q     (about a minute; the long measurements are `python prove.py exams`, `maths` and `faults`)"""
import json
import math
import re
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from scipy.integrate import quad, solve_ivp

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from exam import engines  # noqa: E402
from exam.judge import ask, look, mark, sit  # noqa: E402
from exam.scene import Body, Exam, Scene, Shape, read, turn, write  # noqa: E402
from stations import arch, bridge, crane, dominoes, flood, tautochrone, throw, tower, wrench  # noqa: E402

SCENES = HERE / "scenes"
G = 9.81


# ------------------------------------------------------------------------------------------------------------------ the file
def test_a_question_survives_the_trip_through_x3d(tmp_path):
    for make in (wrench.scene, crane.scene, dominoes.scene, lambda: arch.scene(5.0)):
        sc = make()
        write(sc, tmp_path / "a.x3d")
        back = read(tmp_path / "a.x3d")
        assert [(e.name, e.probe, e.expected, e.tolerance, e.rule) for e in back.exams] == [(e.name, e.probe, e.expected, e.tolerance, e.rule) for e in sc.exams]
        assert (back.step, back.seconds, tuple(back.gravity), back.friction) == (sc.step, sc.seconds, tuple(sc.gravity), sc.friction)
        for a, b in zip(sc.bodies, back.bodies, strict=True):
            assert a.name == b.name and a.mass == b.mass and np.allclose(a.p, b.p, atol=0) and np.allclose(a.inertia if a.mass else 0, b.inertia if a.mass else 0, rtol=1e-15)
            assert np.allclose(a.w, b.w, atol=0) and abs(abs(np.dot(a.q, b.q)) - 1) < 1e-14
        assert len(back.joints) == len(sc.joints)


def test_awkward_words_survive(tmp_path):
    e = Exam('a "quoted" <name> & more', "passes", ["b", "y", 0], 1.0, .1, "s", 'T = "x\\y" < 2 & 3', "me & you")
    write(Scene("s", [Body("b", [Shape("sphere", [.1])], 1.0, (1, 1, 1))], [], [e]), tmp_path / "a.x3d")
    got = read(tmp_path / "a.x3d").exams[0]
    assert (got.name, got.formula, got.source) == (e.name, e.formula, e.source)


def test_every_scene_answers_its_own_exam():
    files = sorted(SCENES.glob("*.x3d"))
    assert len(files) == 11
    for f in files:
        rows = look(f)
        assert rows and all(r["pass"] for r in rows), (f.name, [r for r in rows if not r["pass"]])


def test_a_changed_recording_is_noticed(tmp_path):
    """The flood with its clock running 5 % slow."""
    slow, n = re.subn(r'cycleInterval="([^"]+)"', lambda m: f'cycleInterval="{float(m[1]) * 1.05}"', (SCENES / "flood.x3d").read_text())
    assert n == 1
    (tmp_path / "slow.x3d").write_text(slow)
    assert not all(r["pass"] for r in look(tmp_path / "slow.x3d"))


def test_a_wrong_schema_is_refused(tmp_path):
    (tmp_path / "a.x3d").write_text((SCENES / "wrench.x3d").read_text().replace("x3d-exam/1", "x3d-exam/9"))
    with pytest.raises(ValueError):
        read(tmp_path / "a.x3d")


def test_nan_never_passes():
    for rule in ("within", "below", "above"):
        assert not mark(Exam("x", "passes", [], 1.0, 9.0, "s", "", "", rule), float("nan"))


def test_the_command_line_says_yes_and_no(tmp_path):
    run = lambda f: subprocess.run([sys.executable, "-m", "exam", str(f), "--engine", "replay", "--json", str(tmp_path / "o.json")], cwd=HERE, capture_output=True, text=True)
    assert run(SCENES / "wrench.x3d").returncode == 0 and all(r["pass"] for r in json.loads((tmp_path / "o.json").read_text()))
    sc = read(SCENES / "wrench.x3d")
    t, P = engines.mujoco(sc)
    write(replace(sc, exams=[replace(e, expected=e.expected * 1.05) for e in sc.exams]), tmp_path / "bad.x3d", P, t, "MuJoCo")
    r = run(tmp_path / "bad.x3d")
    assert r.returncode == 1 and "FAIL" in r.stdout


# ------------------------------------------------------------------------------------------------------------------ the maths, by a second road
@pytest.mark.parametrize("deg", tautochrone.STARTS)
def test_ball_times_by_integration(deg):
    """Time down a track is the integral of ds / v, with v from the height lost and 7/10 v^2 for a rolling ball."""
    for curve, want in ((tautochrone.cycloid, tautochrone.EXACT), (tautochrone.circle, tautochrone.circle_time(deg))):
        a0, top = -math.radians(deg), curve(-math.radians(deg))[1]

        def f(s, h=1e-5):                        # a = a0 (1 - s^2) takes the square root out of the start
            a = a0 * (1 - s * s)
            ds = np.linalg.norm(curve(a + h) - curve(a - h)) / (2 * h)
            return ds * abs(a0) * 2 * s / math.sqrt(10 / 7 * G * (top - curve(a)[1]))
        assert quad(f, 1e-4, 1, limit=200)[0] == pytest.approx(want, rel=5e-4)


def test_flip_time_by_integrating_euler():
    sc = wrench.scene()
    I, w0 = np.array(sc.bodies[0].inertia), np.array(sc.bodies[0].w)
    mid = int(np.argsort(I)[1])
    event = lambda t, w: w[mid]
    r = solve_ivp(lambda t, w: np.cross(I * w, w) / I, (0, 20), w0, events=event, rtol=1e-11, atol=1e-13)
    assert np.diff(r.t_events[0]) == pytest.approx(sc.exams[0].expected, rel=1e-6)


def test_dominoes_scale_exactly():
    sc = dominoes.scene()
    a, b = sc.bodies[[q.name.startswith("small") for q in sc.bodies].index(True)], sc.bodies[[q.name.startswith("big") for q in sc.bodies].index(True)]
    assert np.allclose(np.array(b.shapes[0].size) / a.shapes[0].size, 4) and b.mass / a.mass == pytest.approx(64) and b.inertia[0] / a.inertia[0] == pytest.approx(1024)


def test_both_bounds_of_the_arch_meet():
    lim = arch.limit()
    assert math.degrees(math.atan(lim["upper"])) == pytest.approx(lim["degrees"], abs=1e-6)
    assert lim["degrees"] == pytest.approx(13.3775, abs=1e-3)
    assert arch.thinnest(101) == pytest.approx(.1075, abs=3e-4)                     # Milankovitch 1907


def test_the_crane_command_moves_the_same_way_and_cancels():
    m, I, L, Leff, w = crane.pendulum()
    c = crane.commands()
    for a in c.values():
        assert crane.path(a, 0.0, 40.0)[1][-1, 0] == pytest.approx(crane.REACH, abs=1e-6) and abs(a.sum()) < 1e-9
    assert crane.left_over(c["shaped"], w, Leff) < .01 * crane.left_over(c["plain"], w, Leff)


def test_the_tower():
    w = np.sqrt(np.linalg.eigvalsh(tower.system(False)[2] / tower.M))
    assert w == pytest.approx([tower.frequency(k) for k in range(1, 11)], rel=1e-9)
    points, exact = tower.fixed_points()
    for _, h in points:
        assert h == pytest.approx([exact] * len(h), rel=1e-6)


def test_the_bridge_derivative_and_its_brick():
    assert bridge.check_derivative() < 1e-6
    pytest.importorskip("skfem")
    assert bridge.check_brick() < 1e-10


def test_the_dam_break_by_its_jump_conditions():
    x = np.linspace(-50, 50, 2001)
    h, u, (hm, um, s) = flood.stoker(3, .25, x, 4.0)
    assert s * (hm - .25) == pytest.approx(hm * um, rel=1e-9)                                            # mass
    assert s * hm * um == pytest.approx(hm * um * um + G / 2 * (hm * hm - .0625), rel=1e-9)              # momentum
    assert um + 2 * math.sqrt(G * hm) == pytest.approx(2 * math.sqrt(3 * G), rel=1e-9)                   # what the falling wave carries


def test_the_right_form_converges_and_the_wrong_one_does_not():
    right, wrong = [], []
    for n in (200, 400, 800):
        x, h, _ = flood.run1(3, .25, n)
        _, b, _ = flood.run1(3, .25, n, form="wrong")
        _, _, (hm, _, s) = flood.stoker(3, .25, x, 4.0)
        right.append(flood.front(x, h, hm, .25) / 4 / s - 1)
        wrong.append(flood.front(x, b, hm, .25) / 4 / s - 1)
    assert max(map(abs, right)) < .005 and max(wrong) < -.14 and wrong[2] < wrong[0]


def test_the_odds_of_the_throw_by_plain_sampling():
    """A million throws through the exact parabola, no engine: the linear plan holds."""
    o = throw.landing(throw.velocity(np.random.default_rng(1).normal(size=(10 ** 6, 3)) * throw.NOISE))[0]
    assert (np.hypot(*o.T) < throw.HOOP - throw.BALL).mean() == pytest.approx(throw.predict()["chance"], abs=.003)


# ------------------------------------------------------------------------------------------------------------------ the engines
@pytest.mark.parametrize("name", ["tautochrone", "wrench", "crane", "arch-stands", "arch-falls", "throw"])
def test_mujoco_passes(name):
    rows = sit(SCENES / f"{name}.x3d")
    assert all(r["pass"] for r in rows), rows


@pytest.mark.parametrize("engine,package", [("rapier", "rapier3d"), ("bullet", "pybullet")])
def test_other_engines_agree_on_the_crane(engine, package):
    pytest.importorskip(package)
    assert all(r["pass"] for r in sit(SCENES / "crane.x3d", engine))


def test_free_fall_in_mujoco():
    sc = Scene("drop", [Body("b", [Shape("sphere", [.1])], 1.0, (.004,) * 3, (0, 1, 0), q=turn((0, 0, 1), .3))], [], [Exam("lands", "passes", ["b", "y", 0], math.sqrt(2 / G), .002, "s", "sqrt(2h/g)", "")], (0, -G, 0), .5, .0005, 1.0)
    (e, got), = ask(sc, *engines.mujoco(sc))
    assert mark(e, got)


# ------------------------------------------------------------------------------------------------------------------ faults must show
def test_a_wrong_inertia_and_a_wrong_track_are_caught():
    sc = read(SCENES / "wrench.x3d")
    b = sc.bodies[0]
    bad = replace(sc, bodies=[replace(b, inertia=(b.inertia[0] * 1.1, *b.inertia[1:]))])
    assert not any(mark(e, g) for e, g in ask(bad, *engines.mujoco(bad)))
    sc = read(SCENES / "tautochrone.x3d")
    e = replace(sc.exams[3], args=["circle-ball3", "x", "0"])          # the ball on the circle, held to the cycloid's time
    (e, got), = ask(replace(sc, exams=[e]), *engines.mujoco(sc))
    assert not mark(e, got)


def test_the_recorded_verdicts_hold():
    faults = json.loads((HERE / "results/faults.json").read_text())
    assert len(faults) == 9 and all(f["caught"] for f in faults)
    rows = json.loads((HERE / "results/exams.json").read_text())
    assert all(r["pass"] for r in rows if r["engine"] in ("mujoco", "replay"))
