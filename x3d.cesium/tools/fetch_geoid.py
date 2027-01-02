#!/usr/bin/env python3
"""Put NOAA's GEOID18 grid (16.7 MB, public domain) where PROJ looks for it. NAVD88 heights need it. Checks the file's SHA-256."""
import hashlib
import sys
import urllib.request
from pathlib import Path

URL = "https://raw.githubusercontent.com/OSGeo/PROJ-data/master/us_noaa/us_noaa_g2018u0.tif"
SHA = "fa9a407ac7ee3f5a3694008e4bcd09ce9cc250452f0c3b11700a4960340abce2"


def main():
    from pyproj import datadir
    out = Path(datadir.get_user_data_dir(create=True)) / "us_noaa_g2018u0.tif"
    if not (out.is_file() and hashlib.sha256(out.read_bytes()).hexdigest() == SHA):
        data = urllib.request.urlopen(URL, timeout=120).read()
        if hashlib.sha256(data).hexdigest() != SHA:
            print("the grid is not the one this bridge was checked with: nothing written", file=sys.stderr)
            return 1
        out.write_bytes(data)
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
