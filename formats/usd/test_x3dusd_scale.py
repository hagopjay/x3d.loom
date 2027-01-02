"""X3D -> USD -> X3D keeps a Transform's scale. to_x3d read the matrix as translation and rotation only, so a scaled
part came back at its unscaled size, with a wrong rotation."""
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

pytest.importorskip("pxr.Usd")
sys.path.insert(0, str(Path(__file__).parent))
import x3dusd  # noqa: E402


def box(t):
    return (f'<X3D profile="Interchange" version="4.0"><head/><Scene><Transform DEF="T" {t}><Shape><Appearance><Material diffuseColor="0.5 0.5 0.5"/></Appearance>'
            '<IndexedTriangleSet solid="true" index="0 1 2 0 2 3"><Coordinate point="0 0 0 1 0 0 1 1 0 0 1 0"/></IndexedTriangleSet></Shape></Transform></Scene></X3D>')


@pytest.mark.parametrize("t", ['translation="1 2 3" rotation="0 1 0 0.7" scale="2 3 0.5"', 'scale="2 2 2"', 'rotation="1 0 0 3.141592653589793" scale="1 4 1"',
                               'translation="1 0 0" rotation="0 0 1 1.1" scale="-1 1 2"', 'translation="5 0 0" rotation="0 0 1 0.3"'])
def test_matrix_survives(tmp_path, t):
    (tmp_path / "a.x3d").write_text(box(t))
    x3dusd.to_usd(tmp_path / "a.x3d", tmp_path / "a.usda")
    x3dusd.to_x3d(tmp_path / "a.usda", tmp_path / "b.x3d")
    a, b = (ET.parse(tmp_path / f).getroot().find(".//Transform").attrib for f in ("a.x3d", "b.x3d"))
    ma, mb = x3dusd.aa_mat(a), x3dusd.aa_mat(b)
    assert max(abs(ma[i][j] - mb[i][j]) for i in range(4) for j in range(4)) < 1e-9
    assert ("scale" in b) == ("scale" in a)
