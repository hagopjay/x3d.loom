"""The CesiumJS runtime in a real CesiumJS: names, state that outlives a tile, viewpoints, touch."""
import math

import numpy as np
import pytest

from x3dcesium import witness

sync = pytest.importorskip("playwright.sync_api")


@pytest.fixture(scope="module")
def page(built, chromium):
    s = witness.serve()
    s.tiles = built[0]
    with sync.sync_playwright() as p:
        try:
            b = p.chromium.launch(executable_path=chromium, args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        except sync.Error as e:
            pytest.skip(f"no Chromium: {e}")
        pg = b.new_page(viewport={"width": 800, "height": 600})
        pg.errors = []
        pg.on("pageerror", lambda e: pg.errors.append(str(e)))
        pg.goto(f"http://127.0.0.1:{s.server_port}/web/viewer.html?tileset=/tileset/tileset.json")
        pg.wait_for_function("window.__ready === true", timeout=60000)
        pg.evaluate("""() => { viewer.scene.globe.show = false; x3d.tileset.dynamicScreenSpaceError = x3d.tileset.foveatedScreenSpaceError = false;
          window.settle = async (sse) => { x3d.tileset.maximumScreenSpaceError = sse; for (let q = 0, i = 0; q < 5 && i < 600; i++) { await new Promise(requestAnimationFrame); q = x3d.tileset.tilesLoaded ? q + 1 : 0; } };
          window.features = () => { const m = new Map(); for (const t of x3d.drawn) for (let i = 0; i < t.content.featuresLength; i++) { const f = t.content.getFeature(i); m.set(x3d.identify(f).key, [f.show, f.color.toCssHexString(), t._depth]); } return Object.fromEntries(m); }; }""")
        yield pg
        assert not pg.errors
        b.close()
    s.shutdown()


def test_a_highlight_and_a_hidden_part_survive_a_change_of_level(page):
    got = page.evaluate("""async () => { x3d.highlight('H10_10', '#ff0000'); x3d.hide('H11_11');
      await settle(16); const coarse = features(); await settle(0.01); const fine = features(); x3d.reset(); await settle(0.01); return [coarse, fine, features()]; }""")
    for level, depth in ((got[0], 1), (got[1], 2)):
        assert level["P10_10/H10_10#0"] == [True, "#ff0000", depth] and level["P11_11/H11_11#0"][0] is False
        assert sum(v[1] != "#ffffff" for v in level.values()) == 1 and sum(not v[0] for v in level.values()) == 1
    assert all(v[0] and v[1] == "#ffffff" for v in got[2].values())


def test_a_viewpoint_binds_with_its_own_position_turn_and_field_of_view(page):
    got = page.evaluate("""async () => { await x3d.bindViewpoint('V0', 0); const c = viewer.camera; const d = x3d.toScene(Cesium.Cartesian3.add(c.positionWC, c.directionWC, new Cesium.Cartesian3()));
      const p = x3d.toScene(c.positionWC); return [p, d.map((v, i) => v - p[i]), c.frustum.fovy]; }""")
    assert np.allclose(got[0], [80, 60, 60], atol=1e-3)
    assert np.allclose(got[1], [0, -math.sin(0.6), -math.cos(0.6)], atol=1e-3)
    assert abs(got[2] - 0.8) < 1e-6


def test_a_click_names_the_part_and_wakes_the_sensor_of_its_plot(page):
    got = page.evaluate("""async () => { await settle(1); await x3d.flyTo('H7_7', { duration: 0, pitch: -50 }); await settle(1); window.hit = null; x3d.on('touch', (e) => { hit = { key: e.key, sensor: e.sensor?.def, guid: e.properties?.globalId, hitPoint: e.hitPoint }; });
      const at = viewer.scene.cartesianToCanvasCoordinates(x3d.toEarth(x3d.find('H7_7')[0].center)); return [at.x, at.y]; }""")
    page.mouse.click(*got)
    hit = page.evaluate("hit")
    assert hit["key"] == "P7_7/H7_7#0" and hit["sensor"] == "T7_7" and hit["guid"] == "guid-7-7"
    assert np.linalg.norm(np.array(hit["hitPoint"]) - [84, 0, -84]) < 4


def test_a_name_finds_a_def_a_path_and_a_group(page):
    n = page.evaluate("[x3d.find('Crown').length, x3d.find('P2_2').length, x3d.find('P2_2/H2_2').length, x3d.find('nobody').length, x3d.search('h13_').length]")
    assert n == [196, 3, 1, 0, 14]
