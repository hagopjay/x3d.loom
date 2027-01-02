import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

TREE = '<Transform DEF="Tree"><Shape DEF="Trunk"><Appearance DEF="Bark"><PhysicalMaterial baseColor="0.3 0.2 0.1"/></Appearance><Box size="0.4 2 0.4"/></Shape>' \
       '<Transform translation="0 2 0"><Shape DEF="Crown"><Appearance DEF="Leaf"><PhysicalMaterial baseColor="0.1 0.5 0.2"/></Appearance><Sphere radius="1.2"/></Shape></Transform></Transform>'


def town(n=14, step=12.0):
    """n x n plots, each a touch group: USE'd trees, every third one mirrored, and a house with metadata and a name of its own."""
    b = []
    for i in range(n):
        for j in range(n):
            s = ' scale="-1 1 1"' if (i + j) % 3 == 0 else ""
            tree = TREE if not b else '<Transform USE="Tree"/>'
            b.append(f'<Transform DEF="P{i}_{j}" translation="{i * step} 0 {-j * step}"{s}><TouchSensor DEF="T{i}_{j}" description="plot {i} {j}"/>'
                     f'<Transform translation="3 1 0">{tree}</Transform><Shape DEF="H{i}_{j}"><MetadataSet name="IFC" containerField="metadata">'
                     f'<MetadataString name="GlobalId" value=\'"guid-{i}-{j}"\' containerField="value"/></MetadataSet>'
                     f'<Appearance><PhysicalMaterial baseColor="0.8 0.6 0.5"/></Appearance><Box size="{2 + i % 3} {3 + j % 4} 3"/></Shape></Transform>')
    return ('<X3D profile="Immersive" version="4.0"><Scene><Viewpoint DEF="V0" description="Over the plots" position="80 60 60" orientation="-1 0 0 0.6" fieldOfView="0.8"/>'
            + "".join(b) + "</Scene></X3D>")


@pytest.fixture(scope="session")
def chromium():
    for c in (os.environ.get("CHROMIUM"), "/usr/bin/google-chrome", "/usr/bin/chromium"):
        if c and Path(c).exists():
            return c
    return None                                                                  # Playwright's own, when it is installed


@pytest.fixture(scope="session")
def built(tmp_path_factory):
    from x3dcesium import scene
    from x3dcesium.__main__ import build
    d = tmp_path_factory.mktemp("town")
    (d / "town.x3d").write_text(town())
    receipt = build(d / "town.x3d", d / "tiles", (37.2284, -80.4234, 592.4), "WGS84-ellipsoid", max_cost=6000)
    return d / "tiles", receipt, scene.read(d / "town.x3d")
