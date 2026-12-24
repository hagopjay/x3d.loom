"""python -m pytest tests -q     (about 20 s; the measurements themselves are bench.py and study.py)"""
import copy, json, sys, xml.etree.ElementTree as ET
from pathlib import Path
import numpy as np, pytest
HERE = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(HERE))
from forge import cases as C, engines as E, fea, x3d  # noqa: E402


@pytest.fixture(scope="module")
def jump(): sc = C.tower("soft", seconds=1.5, substeps=8, spare=1, feet="pinned", jumper=75.0, cut=[(1.0, "D3")]); return sc, E.run("box3d", sc)


def test_a_scene_survives_x3d_to_the_last_bit(jump, tmp_path):
    sc, r = jump; x3d.write(sc, tmp_path / "a.x3d", r, engine="Box3D"); back = x3d.read(tmp_path / "a.x3d"); again = E.run("box3d", back)
    norm = lambda s: json.loads(json.dumps(s)); assert norm(back) == norm(sc); assert again.hash == r.hash
    text = (tmp_path / "a.x3d").read_text(); (tmp_path / "b.x3d").write_text(text.replace('\\&quot;rest\\&quot;:', '\\&quot;rest\\&quot;:1', 1)); assert norm(x3d.read(tmp_path / "b.x3d")) != norm(sc)      # one changed digit shows


def test_the_x3d_plays_what_was_solved(jump, tmp_path):
    sc, r = jump; x3d.write(sc, tmp_path / "a.x3d", r); root = ET.parse(tmp_path / "a.x3d").getroot(); get = lambda n: np.array(next(e for e in root.iter() if e.get("DEF") == n).get("keyValue").split(), float)
    p = get("jumper-p").reshape(-1, 3); assert np.abs(p - r.pose[::2, -1, :3]).max() < 1e-4
    s = get("D3-s").reshape(-1, 3); t = np.arange(len(s)) * 2 * sc["h"]; assert (s[t < .99, 1] > .1).all() and (s[t > 1.02, 1] < .001).all()                         # the cut rope goes when it is cut
    names = {e.get("DEF") for e in root.iter()}; assert all(e.get("fromNode") in names and e.get("toNode") in names for e in root.iter("ROUTE"))


def test_a_cut_rope_pulls_nothing(jump):
    sc, r = jump; T = r.tension(); k = [c["id"] for c in sc["cables"]].index("D3"); assert T[50, k] > 100 and T[-1, k] == 0


def test_engines_that_share_no_code_agree_on_the_jump(jump):
    sc, _ = jump; sc = {**copy.deepcopy(sc), "events": [], "steps": 45, "substeps": 16}; a, b = (E.run(e, sc).tension()[:, -3:].max() for e in ("box3d", "mujoco")); assert abs(a / b - 1) < .02


def test_textbook_answers():
    assert fea.cantilever()["error_pct"] < 1; assert fea.hole()["error_pct"] < .5; assert fea.buckling()["error_pct"] < .01


def test_colour_ramp_ends(): assert np.allclose(x3d.colour(0), x3d.RAMP[0][1]) and np.allclose(x3d.colour(2), x3d.RAMP[-1][1])


def test_a_grip_holds_then_slides_at_its_limit():
    import subprocess
    r = json.loads(subprocess.run(["node", str(HERE / "tests/grip.mjs")], capture_output=True, text=True, check=True).stdout)
    assert abs(r["held"]["load"] - 784.8) < 1 and r["held"]["slid"] < 1e-3; assert abs(r["slips"]["slid"] / r["slips_exact_m"] - 1) < .01 and abs(r["slips"]["load"] - 700) < 1
    s = r["chain_strong"]; assert s["slid_mm"] < 10 and abs(s["top_load_N"] / s["from_motion_N"] - 1) < .01                       # the engine's own number against the motion
    assert r["chain_weak"]["slid_mm"] > 500 and r["chain_weak"]["top_load_N"] < 5501
