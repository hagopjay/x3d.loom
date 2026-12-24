"""python -m pytest tests -q        (the Python that has build123d; OpenSCAD on the path; X3D_TRUCK = the built x3d-truck)"""
import json
import math
import os
import pathlib
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

import pytest

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from build123d import Axis, Box, Cylinder, Solid, Sphere, Torus, fillet  # noqa: E402

from supercad import carry, exact, scad  # noqa: E402
from supercad.weigh import weigh  # noqa: E402

TRUCK = os.environ.get("X3D_TRUCK") or shutil.which("x3d-truck")
needs_truck = pytest.mark.skipif(not TRUCK, reason="build truck/ and set X3D_TRUCK")
needs_scad = pytest.mark.skipif(not shutil.which("openscad"), reason="OpenSCAD is not installed")


def node(shape, name="part"):
    return exact.part_node(shape.wrapped, name)


def through(part, path):
    exact.save(exact.scene([part], "Test"), path)
    return exact.load(path)[0]


@pytest.mark.parametrize("shape, volume, area", [
    (Box(2, 3, 4), 24, 52),
    (Cylinder(3, 10), 90 * math.pi, 78 * math.pi),
    (Sphere(5), 500 / 3 * math.pi, 100 * math.pi),
    (Torus(10, 3), 2 * math.pi**2 * 90, 4 * math.pi**2 * 30),
])
def test_ruler_against_school_formulas(shape, volume, area):
    m = weigh(node(shape))
    assert m["volume"] == pytest.approx(volume, rel=1e-11)
    assert m["area"] == pytest.approx(area, rel=1e-11)


def test_weights_left_out_of_the_points_are_caught():
    """X3D wants every control point already multiplied by its weight. Forget it and a cylinder bulges between its ribs,
    while the file still passes its schema."""
    p = node(Cylinder(3, 10))
    right = weigh(p)["volume"]
    for s in p.iter("NurbsTrimmedSurface"):
        c, w = s.find("CoordinateDouble"), [float(v) for v in s.get("weight", "").split()]
        if w:
            v = [float(x) for x in c.get("point").split()]
            c.set("point", " ".join(repr(x / w[i // 3]) for i, x in enumerate(v)))
    assert abs(weigh(p)["volume"] / right - 1) > 0.01


def rounded():
    b = Box(30, 20, 10) - Cylinder(4, 20)
    return fillet(b.edges().filter_by(Axis.Z).filter_by(lambda e: e.length > 9 and e.geom_type.name == "LINE"), 3)


def test_round_trip_is_a_closed_solid(tmp_path):
    s = rounded()
    back = through(node(s), tmp_path / "a.x3d")
    m = exact.measure(back.shape)
    assert m["valid"] and m["faces"] == len(s.faces()) and back.said["free_edges"] == 0
    assert m["volume"] == pytest.approx(30 * 20 * 10 - (4 - math.pi) * 9 * 10 - math.pi * 160, rel=1e-9)


def test_a_missing_face_is_noticed(tmp_path):
    p = node(rounded())
    p.remove(p.findall("CADFace")[2])
    assert through(p, tmp_path / "a.x3d").said["free_edges"] > 0


@needs_scad
def test_openscad_circles_are_round():
    shape, said = scad.solidify("$fn=24; difference(){cylinder(d=20,h=10);translate([0,0,-1])cylinder(d=8,h=12);}")
    assert not said["faceted_operations"]
    assert weigh(exact.part_node(shape, "ring"))["volume"] == pytest.approx(math.pi * (100 - 16) * 10, rel=1e-10)


@needs_scad
def test_openscad_moves_land_where_openscad_puts_them():
    """Mirrored, turned, scaled and moved: the exact solid's box is the box of OpenSCAD's own mesh."""
    body = "translate([5,-2,7]) mirror([1,1,0]) rotate([20,35,50]) scale(1.5) difference(){cube([10,6,4]);translate([2,2,-1])cylinder(d=2,h=9,$fn=40);}"
    shape, said = scad.solidify(body)
    m = weigh(exact.part_node(shape, "moved"))
    assert m["volume"] == pytest.approx(1.5**3 * (240 - 4 * math.pi), rel=1e-6)
    pts = [[float(v) for v in ln.split()[1:]] for ln in scad.run(body, "stl").splitlines() if ln.strip().startswith("vertex")]
    box = Solid(exact.explore(shape, exact.TopAbs_SOLID)[0]).bounding_box()
    for i, (lo, hi) in enumerate(zip(tuple(box.min), tuple(box.max), strict=True)):
        assert min(p[i] for p in pts) == pytest.approx(lo, abs=2e-4)
        assert max(p[i] for p in pts) == pytest.approx(hi, abs=2e-4)


@needs_scad
def test_a_recipe_travels_and_refuses(tmp_path):
    exact.save(scad.to_x3d((HERE / "parts" / "knob.scad").read_text(), "Knob")[0], tmp_path / "knob.x3d")
    assert "grooves = 8;" in scad.with_values(scad.to_scad(tmp_path / "knob.x3d"), {"grooves": 8})
    with pytest.raises(ValueError):
        scad.rebuild(tmp_path / "knob.x3d", grooves=99)


def gearbox_copy():
    return HERE / "scenes" / "gearbox.x3d"


def test_edits_from_outside_never_touch_the_curves(tmp_path):
    out = tmp_path / "b.x3d"
    said = carry.apply(gearbox_copy(), {"parts": {"drum": {"translation": [0, 0, 5], "look": {"baseColor": [1, 0, 0]}}, "ghost": {}}, "refused": []}, out)
    row = said["parts"]["drum"]
    assert row["shape_untouched"] and row["volume_before"] == row["volume_after"]
    assert [r["part"] for r in said["refused"]] == ["ghost"]
    root = ET.parse(out).getroot()
    lift = next(n for n in root.iter("PositionInterpolator") if n.get("DEF") == "Lift_drum").get("keyValue").split()
    assert float(lift[2]) == 5 and float(lift[5]) == 109            # the exploded view starts from the new place


@needs_scad
def test_a_slider_from_outside_recuts_the_part(tmp_path):
    out = tmp_path / "b.x3d"
    said = carry.apply(gearbox_copy(), {"parts": {"knob": {"recipe": {"d": 30}}, "crank": {"recipe": {"arm": 5000}}, "nut": {"recipe": {"d": 3}}}}, out)
    assert said["parts"]["knob"]["volume_after"] > said["parts"]["knob"]["volume_before"]
    assert {r["part"] for r in said["refused"]} == {"crank", "nut"}
    knob = next(p for p in exact.load(out) if p.name == "knob")
    assert exact.measure(knob.shape)["valid"] and knob.said["free_edges"] == 0


@needs_truck
def test_gears_cut_by_monstertruck_match_the_formula(tmp_path):
    rows = subprocess.run([TRUCK, "train", tmp_path, "15", "12", "3", "1", "0.1", "8"], check=True, capture_output=True, text=True).stdout
    for r in map(json.loads, rows.splitlines()):
        part = next(ET.parse(tmp_path / f"{r['part']}.x3d").getroot().iter("CADPart"))
        assert weigh(part)["volume"] == pytest.approx(r["formula_volume"], rel=1e-10)
        back = exact.load(tmp_path / f"{r['part']}.x3d")[0]
        assert exact.measure(back.shape)["valid"] and back.said["free_edges"] == 0


@needs_truck
def test_monstertruck_reads_what_opencascade_wrote(tmp_path):
    exact.save(exact.scene([exact.part_node(rounded().wrapped, "plate", split=True)], "Plate"), tmp_path / "p.x3d")
    r = json.loads(subprocess.run([TRUCK, "measure", tmp_path / "p.x3d", "0.005"], check=True, capture_output=True, text=True).stdout)
    assert r["closed"] and r["volume"] == pytest.approx(weigh(node(rounded()))["volume"], rel=1e-3)


@needs_truck
def test_impossible_gears_are_refused(tmp_path):
    assert subprocess.run([TRUCK, "train", tmp_path, "19", "18", "3", "1", "0.1", "8"], capture_output=True).returncode != 0
