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
import shapely

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from build123d import Axis, Box, Cylinder, Solid, Sphere, Torus, fillet  # noqa: E402

from design import SHOPS, planetary  # noqa: E402
from supercad import carry, exact, fits, p21, scad, tolerance  # noqa: E402
from supercad.tolerance import WHOLE, Rule  # noqa: E402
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


# ---------------------------------------------------------------- tolerances that travel
def block(hole=10.2, zone=0.1):
    """A block with one hole, and its rules: the hole's size, its place and a general zone."""
    s = (Box(30, 30, 10) - Cylinder(hole / 2, 10)).solids()[0].wrapped
    skin = fits.Skin("block", s)
    f = f"block_f{next(x for x in skin.features.values() if x.kind == 'hole').faces[0]}"
    return s, [Rule("General", "geometric", "ProfileOfSurface", [WHOLE], zone=zone), Rule("DatumA", "datum", "DatumFeature", [f], letter="A"),
               Rule("Bore", "dimension", "SizeDiameter", [f], nominal=hole, allowed=[-0.05, 0.15]),
               Rule("Place", "geometric", "Position", [f], zone=0.2, zoneShape="Diameter", datums=["A"])]


def test_rules_travel_through_x3d_and_step(tmp_path):
    s, rules = block()
    part = tolerance.write_rules(exact.part_node(s, "block"), rules)
    exact.save(exact.scene([part], "Block"), tmp_path / "a.x3d")
    back = next(ET.parse(tmp_path / "a.x3d").getroot().iter("CADPart"))
    assert tolerance.read_rules(back) == rules
    on = [m.get("value") for f in back.iter("CADFace") for m in f.iter("MetadataString") if m.get("name") == "toleranceRules"]
    assert len(on) == 7 and sum("Bore" in x for x in on) == 1
    tolerance.x3d_to_step(tmp_path / "a.x3d", tmp_path / "a.step")
    (name, solid, got), = tolerance.read_step(tmp_path / "a.step")[0]
    size = next(r for r in got if r.rule == "dimension")
    assert (size.kind, size.nominal, size.allowed) == ("SizeDiameter", pytest.approx(10.2), pytest.approx([-0.05, 0.15]))
    assert fits.Skin("b", solid).features and exact.face_facts(exact.as_face(exact.explore(solid, exact.TopAbs_FACE)[int(size.faces[0].rsplit("_f", 1)[1])]))[0] == "cylinder"
    assert {r.kind for r in got} >= {"Position", "ProfileOfSurface"}


def test_two_parts_with_a_datum_a_each_keep_their_own(tmp_path):
    """Left alone, the kernel takes them for one datum, and measures every part in the file from the first part's face."""
    s, rules = block()
    t, more = block(hole=8)
    named = lambda r: tolerance.replace(r, faces=[f.replace("block", "other") for f in r.faces])
    tolerance.write_step([("block", s, rules), ("other", t, [named(r) for r in more])], tmp_path / "two.step")
    f = p21.File(tmp_path / "two.step")
    assert sorted((d["letter"], d["on"]) for d in f.datums()) == [("A", [("cylindrical", 4.0)]), ("A", [("cylindrical", 5.1)])]
    parts, _ = tolerance.read_step(tmp_path / "two.step")
    for name, solid, got in parts:
        start, place = (next(r for r in got if r.kind == k) for k in ("DatumFeature", "Position"))
        assert start.letter == "A" and place.datums == ["A"] and start.faces[0].startswith(name) and len(got) == 4


@pytest.mark.parametrize("fit", ["H7", "g6", "JS5"])
def test_a_fit_grade_is_not_loosened_on_the_way(tmp_path, fit):
    """The kernel writes H7 as H9. The number has to be right in the text of the file."""
    s, rules = block()
    rules[2] = Rule("Bore", "dimension", "SizeDiameter", rules[1].faces, nominal=10.2, fit=fit)
    tolerance.write_step([("block", s, rules)], tmp_path / "a.step")
    text = (tmp_path / "a.step").read_text()
    assert p21.File(tmp_path / "a.step").dimensions() and next(r for r in tolerance.read_step(tmp_path / "a.step")[0][0][2] if r.rule == "dimension").fit == fit
    assert f"'{fit.rstrip('0123456789')}'" in text


def pin_and_hole(allowed_pin=0.0, zone=0.1):
    s, rules = block(zone=zone)
    pin = Cylinder(5, 10).solids()[0].wrapped
    m = fits.Machine({"block": s, "pin": pin}, "block")
    own = fits.allowances("block", m.skins["block"], rules) | fits.allowances("pin", m.skins["pin"], [Rule("G", "geometric", "ProfileOfSurface", [WHOLE], zone=2 * allowed_pin)])
    return m, {k: v[0] for k, v in own.items()}


def test_a_pin_in_a_hole_as_a_child_would_reckon_it():
    m, grow = pin_and_hole(0.02)
    assert m.room(m.gap)[0] == pytest.approx(0.1, abs=1e-6)                                    # (10.2 - 10) / 2
    assert m.room(m.gap - m.shrink(grow))[0] == pytest.approx(0.1 - 0.05 / 2 - 0.02, abs=1e-6)     # hole 0.05 small, pin 0.02 proud


def test_a_pin_too_fat_is_blamed_and_mended():
    m, grow = pin_and_hole(0.2)
    j = m.judge(grow, 0.02)
    assert j["room"] == pytest.approx(-0.125, abs=1e-6)
    assert {p for p, _ in j["rings"][0]["blame"]} == {"block", "pin"}
    cut = m.mend(grow, 0.02, lambda part, feature: None if part == "pin" else (f"{part}: {feature}", 1.0))
    assert len(cut) == 1 and next(iter(cut.values())) == pytest.approx(0.145, abs=1e-3)


def test_a_fat_gear_is_the_same_gear_moved_outwards():
    g = planetary().sun
    thin, fat = (shapely.Polygon(x.outline(steps=200)) for x in (g, g.fatter(0.15)))
    grown = thin.buffer(0.15, quad_segs=64)
    assert fat.symmetric_difference(grown).area / thin.length < 0.004                          # mm, on average round the outline


@needs_scad
def test_rules_follow_their_faces_when_a_part_is_cut_again(tmp_path):
    out = tmp_path / "c.x3d"
    said = carry.apply(gearbox_copy(), {"parts": {"knob": {"recipe": {"grooves": 8, "bolt": 6.6}}}}, out)
    assert "rules_that_lost_their_face" not in said["parts"]["knob"]
    knob = next(p for p in ET.parse(out).getroot().iter("CADPart") if p.get("name") == "knob")
    bore = next(r for r in tolerance.read_rules(knob) if r.id == "Axis")
    assert bore.nominal == pytest.approx(6.6) and bore.allowed == [-0.3, 0.3]
    face = next(f for f in knob.findall("CADFace") if f.get("DEF") == bore.faces[0])
    assert next(m.get("value") for m in face.iter("MetadataString") if m.get("name") == "kind") == '"cylinder"'


@needs_truck
def test_a_part_that_was_drawn_can_still_be_turned_into_x3d(tmp_path):
    """The kernel's change to NURBS crashed on this part once it carried a drawing mesh."""
    subprocess.run([TRUCK, "build", tmp_path], check=True, capture_output=True)
    s = exact.load(tmp_path / "carrier.x3d")[0].shape
    Solid(s).tessellate(0.02, 0.12)
    assert tolerance.Names(s, "carrier").find("carrier_f0") is not None


def test_the_kept_answers_agree_with_each_other():
    now, first, built = (json.loads((HERE / "results" / f).read_text()) for f in ("fits.json", "fits-first.json", "worst.json"))
    assert now["as_the_file_says"]["goes_together"] and not first["as_the_file_says"]["goes_together"]
    assert set(now["shops"]) == set(SHOPS) and all(t["agree"] for t in built["tries"]) and all(now["spoiled_rules_caught"].values())
