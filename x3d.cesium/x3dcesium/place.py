"""Where on Earth, with the kind of height said out loud.

A bare height is the silent bug of this field: near Blacksburg, sea level and the WGS84 ellipsoid are about 32 m apart, and
a wrong datum looks like a placement error. So a Place has a datum or it does not exist, and NAVD88 is taken to the
ellipsoid in both steps (GEOID18, then NAD83(2011) to ITRF2014 at an epoch), never with a geoid alone.
"""
from __future__ import annotations

import sys
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from .glbio import Refused

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "x3d.geo" / "cesium-leg"))
from x3d_to_3dtiles import enu_frame  # noqa: E402  the frame CesiumJS was held to, 2.4e-7

ELLIPSOID, NAVD88 = "WGS84-ellipsoid", "NAVD88"
GRID = "us_noaa_g2018u0.tif"


@dataclass
class Place:
    lat: float
    lon: float
    h: float                       # metres above the WGS84 ellipsoid, always
    stated_height: float
    datum: str
    epoch: float | None = None
    pipeline: str = ""

    def frame(self) -> np.ndarray:
        return enu_frame(self.lat, self.lon, self.h)

    def receipt(self):
        return asdict(self)


def place(lat, lon, height, datum, epoch=2010.0) -> Place:
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise Refused(f"latitude {lat}, longitude {lon}: out of range, swapped?")
    if datum == ELLIPSOID:
        return Place(lat, lon, height, height, datum)
    if datum == NAVD88:
        la, lo, h, pipe = navd88_to_itrf2014(lat, lon, height, epoch)
        return Place(la, lo, h, height, datum, epoch, pipe)
    raise Refused(f"height datum {datum!r}: say {ELLIPSOID} or {NAVD88}. A height without a datum is not a height.")


def navd88_to_itrf2014(lat, lon, H, epoch=2010.0):
    """(lat, lon in NAD83(2011), NAVD88 metres) -> ITRF2014 geodetic at `epoch`, and the PROJ pipeline used.

    Step 1: h = H + N, GEOID18 (NAD83(2011) ellipsoid). Step 2: the 14-parameter NAD83(2011) to ITRF2014 transformation.
    Needs pyproj and the NOAA grid us_noaa_g2018u0.tif (PROJ-data) in a PROJ data folder; refuses without it."""
    try:
        import pyproj
        from pyproj import datadir
    except ImportError:
        raise Refused("NAVD88 heights need pyproj: pip install pyproj") from None
    folders = [Path(d) for d in [*datadir.get_data_dir().split(":"), datadir.get_user_data_dir()]]
    if not any((d / GRID).is_file() for d in folders):
        raise Refused(f"NAVD88 heights need NOAA's grid {GRID} (PROJ-data) in one of {[str(d) for d in folders]}. "
                      "Without it PROJ would return the height unchanged, 32 m off, in silence.")
    step2 = pyproj.Transformer.from_crs("EPSG:6319", "EPSG:7912", always_xy=True)     # NAD83(2011) 3D -> ITRF2014 3D, time-dependent
    step1 = pyproj.Transformer.from_pipeline(f"+proj=vgridshift +grids={GRID} +multiplier=1")
    x, y, h = step1.transform(np.radians(lon), np.radians(lat), H, radians=True)
    lo, la, hh, _ = step2.transform(np.degrees(x), np.degrees(y), h, epoch)
    if not np.all(np.isfinite([la, lo, hh])) or abs(h - H) < 1:
        raise Refused(f"no GEOID18 value at {lat}, {lon}: outside the conterminous US?")
    return float(la), float(lo), float(hh), f"vgridshift {GRID}; EPSG:6319 -> EPSG:7912 @ {epoch}"
