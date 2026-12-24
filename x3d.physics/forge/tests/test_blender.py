"""The add-on in a real Blender (the bpy module). Skipped where bpy is not installed."""
import os, sys
from pathlib import Path
import numpy as np, pytest
bpy = pytest.importorskip("bpy"); HERE = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(HERE), str(HERE / "blender")]
os.environ.update(X3D_FORGE=str(HERE), X3D_FORGE_PYTHON=sys.executable)
import x3d_forge as F  # noqa: E402
from forge import cases as C, engines as E, x3d  # noqa: E402


@pytest.fixture(autouse=True)
def clean(): bpy.ops.wm.read_factory_settings(use_empty=True); F.register(); yield; F.unregister()


def close(a, b): return np.abs(np.array(a, float) - np.array(b, float)).max() < 2e-6


def test_a_scene_goes_into_blender_and_comes_back():
    sc = C.tower("soft", seconds=1, substeps=16, spare=1, feet="pinned", jumper=75.0, cut=[(.5, "D3")]); F.build(sc); bpy.context.view_layer.update(); got = F.collect(bpy.context.scene, 1, 16)
    assert [b["id"] for b in got["bodies"]] == [b["id"] for b in sc["bodies"]] and got["events"] == sc["events"] and len(got["cables"]) == 54
    for a, b in zip(got["bodies"], sc["bodies"]): assert a["shape"] == b["shape"] and close(a["size"], b["size"]) and close(a["p"], b["p"]) and min(close(a["q"], b["q"]), 1) and abs(a["mass"] - b["mass"]) < 1e-5 and a.get("ghost") == b.get("ghost")
    for a, b in zip(got["joints"], sc["joints"]): assert a["b"] == b["b"] and close(a["pa"], b["pa"]) and close(a["pb"], b["pb"])
    for a, b in zip(got["cables"], sc["cables"]): assert (a["a"], a["b"]) == (b["a"], b["b"]) and close(a["rest"], b["rest"]) and close(a["pa"], b["pa"])


def test_a_chain_from_the_ceiling_keeps_its_hook():
    sc = C.chain(seconds=1); F.build(sc); bpy.context.view_layer.update(); got = F.collect(bpy.context.scene, 1, 4); assert len(got["bodies"]) == len(sc["bodies"]) and [(j["a"], j["b"]) for j in got["joints"]] == [(j["a"], j["b"]) for j in sc["joints"]]
    s = bpy.context.scene; [s.frame_set(f) for f in range(1, 62)]; low = min(o.matrix_world.translation.z for o in s.objects if o.rigid_body); assert low > min(b["p"][1] for b in sc["bodies"]) - 2                       # Blender's own solver holds it too


def test_the_buttons_solve_and_the_keyframes_are_the_solution(tmp_path):
    s = bpy.context.scene; s.forge.seconds = 1; assert bpy.ops.forge.tower() == {"FINISHED"}; assert bpy.ops.forge.solve() == {"FINISHED"}
    sc = C.tower("soft", seconds=1, substeps=16, spare=1, feet="pinned", jumper=75.0); r = E.run("box3d", sc); k = 31; s.frame_set(k + 1); y = bpy.data.objects["jumper"].matrix_world.translation; assert np.abs(np.array(F.pv(y)) - r.pose[k, -1, :3]).max() < 2e-3
    rope = bpy.data.objects["V3"]; at = {b["id"]: i for i, b in enumerate(sc["bodies"])}; c = next(c for c in sc["cables"] if c["id"] == "V3"); A = F.world_point(bpy.data.objects[c["a"]], F.bv(c["pa"])); end = rope.matrix_world @ F.Vector((0, 0, -.5)); assert (end - bpy.data.objects[c["a"]].matrix_world @ F.bv(c["pa"])).length < 1e-4, at and A
    p = tmp_path / "t.x3d"; assert bpy.ops.forge.export_x3d(filepath=str(p)) == {"FINISHED"}; assert len(x3d.read(p)["cables"]) == 54


def test_two_boxes_and_a_rope_by_hand():
    s = bpy.context.scene; bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 5)); a = bpy.context.object; bpy.ops.rigidbody.object_add(type="PASSIVE"); a.rigid_body.collision_shape = "BOX"
    bpy.ops.mesh.primitive_cube_add(size=.4, location=(0, 0, 3)); b = bpy.context.object; bpy.ops.rigidbody.object_add(); b.rigid_body.collision_shape = "BOX"; b.rigid_body.mass = 10; b.select_set(True); a.select_set(True)
    assert bpy.ops.forge.rope() == {"FINISHED"}; s.forge.seconds = 3; assert bpy.ops.forge.solve() == {"FINISHED"}; s.frame_set(s.frame_end); hang = 3 - 98.1 / 4e4; assert abs(b.matrix_world.translation.z - hang) < 1e-3
    b.rigid_body.collision_shape = "CONVEX_HULL"
    with pytest.raises(RuntimeError, match="not supported"): bpy.ops.forge.solve()                              # said out loud, not dropped
