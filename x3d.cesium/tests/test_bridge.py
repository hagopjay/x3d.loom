import json
import shutil

import numpy as np
import pytest

from x3dcesium import gate, lod, place, plant, scene, witness
from x3dcesium.__main__ import build
from x3dcesium.glbio import Refused

AT = (37.2284, -80.4234, 592.4)


def test_the_town_passes_its_gate_with_several_levels(built):
    _, r, src = built
    assert r["gate"]["pass"], r["gate"]["findings"]
    assert len(src.occurrences) == 14 * 14 * 3 and r["depth"] >= 2 and not r["dropped"]


def test_a_use_is_told_apart_by_path_and_occurrence(built):
    _, _, src = built
    keys = [o.key for o in src.occurrences]
    assert len(set(keys)) == len(keys)
    assert sum(k[1] == "Crown" for k in keys) == 196


def test_metadata_becomes_columns_and_blank_columns_are_left_out(built):
    tiles, _, _ = built
    from x3dcesium.glbio import split
    for path in (tiles / "tiles").glob("*.glb"):
        g, buf = split(path.read_bytes())
        ext = g["extensions"]["EXT_structural_metadata"]
        table, cls = ext["propertyTables"][0], next(iter(ext["schema"]["classes"].values()))
        assert set(table["properties"]) == set(cls["properties"])
        for name, p in table["properties"].items():                              # a zero-length buffer view is what CesiumJS cannot read
            for v in p.values():
                assert g["bufferViews"][v]["byteLength"] > 0, (path.name, name)


@pytest.mark.parametrize("fault,seen", [("swap-ids", True), ("drop-instance", True), ("coarse-swap", True), ("height+33", False), ("lat-lon-swap", False), ("z-up", False)])
def test_the_gate_catches_what_it_claims_and_no_more(built, tmp_path, fault, seen):
    tiles, _, src = built
    shutil.copytree(tiles, tmp_path / "t")
    plant.apply(fault, tmp_path / "t")
    r = gate.check(src, tmp_path / "t")
    assert r["pass"] != seen, r["findings"]


def test_declared_error_halves_and_is_never_below_the_measured_one(built):
    _, r, _ = built
    coarse = r["gate"]["coarse_tiles"]
    assert len(coarse) >= 4 and all(0 < lv["measured_m"] <= lv["declared_m"] * 1.001 for lv in coarse)
    declared = {lv["tile"].count("-"): lv["declared_m"] for lv in coarse}
    assert all(abs(declared[d] / declared[d + 1] - 2) < 1e-3 for d in declared if d + 1 in declared)


def test_deviation_sees_a_part_that_went_missing():
    a = np.array([[[0, 0, 0], [1, 0, 0], [0, 1, 0]], [[9, 0, 0], [10, 0, 0], [9, 1, 0]]], float)
    assert lod.deviation(a, a) < 1e-9
    assert lod.deviation(a, a[:1]) > 8 and lod.deviation(a[:1], a) > 8           # a one-sided measure would call one of these perfect


def test_a_height_without_a_datum_is_refused(tmp_path):
    (tmp_path / "a.x3d").write_text('<X3D profile="Interchange" version="4.0"><Scene><Shape><Box/></Shape></Scene></X3D>')
    with pytest.raises(Refused, match="datum"):
        build(tmp_path / "a.x3d", tmp_path / "o", AT)
    with pytest.raises(Refused, match="place"):
        build(tmp_path / "a.x3d", tmp_path / "o")
    with pytest.raises(Refused):
        place.place(*AT, "sea level")


def test_two_independent_frames_agree(built):
    tiles, _, _ = built
    root = np.array(json.loads((tiles / "tileset.json").read_text())["root"]["transform"]).reshape(4, 4).T
    swap = np.array([[1, 0, 0, 0], [0, 0, -1, 0], [0, 1, 0, 0], [0, 0, 0, 1.0]])
    assert np.abs(root @ swap - witness.frame(*AT)).max() < 1e-6


def test_scene_reader_refuses_what_is_not_a_scene(tmp_path):
    (tmp_path / "x.glb").write_bytes(b"not a glb")
    with pytest.raises(Refused):
        scene.read(tmp_path / "x.glb")
