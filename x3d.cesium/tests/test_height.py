"""Heights against what NOAA's National Geodetic Survey publishes, not against PROJ itself.

  BLA1, the CORS antenna in Blacksburg (PID DI2234): its position in both frames, epoch 2010.0
    https://www.ngs.noaa.gov/corsdata/coord/coord_14/bla1_14.coord.txt
  BBDC21 and BBDL27, OPUS shared solutions in Virginia: ellipsoid and GEOID18 orthometric height of one mark
    https://www.ngs.noaa.gov/OPUS/getDatasheet.jsp?PID=BBDC21   ...PID=BBDL27
"""
import math

import pytest

from x3dcesium import place
from x3dcesium.glbio import Refused

pyproj = pytest.importorskip("pyproj")


def dms(d, m, s):
    return math.copysign(abs(d) + m / 60 + s / 3600, d)


def grid():
    try:
        place.navd88_to_itrf2014(37.2284, -80.4234, 625.0)
    except Refused:
        pytest.skip("no GEOID18 grid: python3 tools/fetch_geoid.py")


BLA1_NAD83 = (dms(37, 12, 40.82686), dms(-80, 25, 13.80810), 607.026)
BLA1_ITRF = (dms(37, 12, 40.85467), dms(-80, 25, 13.82816), 605.716)


@pytest.mark.parametrize("lat,lon,ellipsoid,ortho", [(dms(38, 12, 6.87818), dms(-77, 22, 28.78435), 35.291, 67.860),
                                                     (dms(37, 10, 51.85319), dms(-76, 47, 16.22882), -16.371, 18.843)])
def test_the_geoid_step_gives_the_ellipsoid_height_ngs_publishes(lat, lon, ellipsoid, ortho):
    grid()
    h = place.navd88_to_itrf2014(lat, lon, ortho)[2]
    back = pyproj.Transformer.from_crs("EPSG:7912", "EPSG:6319", always_xy=True)
    la, lo, _, _ = place.navd88_to_itrf2014(lat, lon, ortho)
    assert abs(back.transform(lo, la, h, 2010.0)[2] - ellipsoid) < 0.002


def test_the_frame_step_lands_on_the_blacksburg_antenna():
    grid()
    lat, lon, h = BLA1_NAD83
    geoid = place.navd88_to_itrf2014(lat, lon, h)[2] - pyproj.Transformer.from_crs("EPSG:6319", "EPSG:7912", always_xy=True).transform(lon, lat, h, 2010.0)[2]
    la, lo, hh, _ = place.navd88_to_itrf2014(lat, lon, h - geoid, 2010.0)        # its NAVD88 height, by GEOID18
    north, east = (la - BLA1_ITRF[0]) * 111_000, (lo - BLA1_ITRF[1]) * 111_320 * math.cos(math.radians(lat))
    assert math.hypot(north, east) < 0.03 and abs(hh - BLA1_ITRF[2]) < 0.03, (north, east, hh - BLA1_ITRF[2])


def test_the_sign_is_the_one_that_sinks_blacksburg():
    """The geoid is some 31 m under the ellipsoid there: an ellipsoid height is a smaller number than a height above sea level."""
    grid()
    h = place.navd88_to_itrf2014(37.2284, -80.4234, 625.0)[2]
    assert -34 < h - 625.0 < -31
