"""The sizes of the gearbox that decide whether it goes together, in one place, and who can make it how well.

FIRST is the design as it was first drawn. NOW is what the fit check (`stack.py`) made of it. Both are kept, so that the
check can always be seen to fail the one and pass the other.
"""
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from supercad.gear import Planetary


@dataclass(frozen=True)
class Sizes:
    """All in mm. Radii unless it says otherwise."""
    thin: float = 0.2                                # each tooth is this much slimmer than half a pitch
    house_hole: float = 5.7                          # the input shaft's hole in the housing
    shaft: float = 5.5
    flat: float = 4.5                                # from the shaft's middle to its flat
    shaft_hole: float = 5.9                          # where the shaft runs through carrier and drum
    pin: float = 4.0
    pin_hole: float = 4.0                            # the pins' seats in the carrier
    bore: float = 4.15                               # the planets turn on the pins
    crank_hole: float = 11.0                         # diameter, as the OpenSCAD program counts
    crank_flat: float = 4.5
    crank_bolt: float = 6.0                          # diameter
    knob_bolt: float = 6.4                           # diameter
    knob_nut: float = 10.2                           # across flats of the pocket


FIRST = Sizes()
NOW = Sizes(thin=0.35, house_hole=5.85, pin_hole=4.2, bore=4.25, crank_hole=11.7, crank_flat=4.85, crank_bolt=6.4, knob_nut=10.4)

# How wrong a part may come out: plus or minus this much on a size, by the size (up to 6, 30, 100 mm).
# Hubs: https://hubs.com/manufacturing-standards (v2.1, January 2024). Fuse X1: https://formlabs.com/white-papers/fuse-x1-dimensional-accuracy-and-repeatability/
SHOPS = {
    "Desktop filament printer": (0.5, 0.5, 0.5),     # Hubs, prototyping FDM: 0.5 %, at least 0.5 mm
    "Powder printer (MJF, SLS)": (0.3, 0.3, 0.3),    # Hubs: 0.3 %, at least 0.3 mm
    "Powder printer, measured (Fuse X1)": (0.26, 0.26, 0.33),      # Formlabs, flat directions, at Cpk 1.33
    "Resin printer, industrial": (0.13, 0.13, 0.19),               # Hubs, industrial SLA: 0.2 %, at least 0.13 mm
    "CNC mill, plastic": (0.1, 0.2, 0.3),            # ISO 2768-m, as Hubs lists it
    "CNC mill, metal": (0.05, 0.1, 0.15),            # ISO 2768-f, as Hubs lists it
}


def planetary(size: Sizes = NOW) -> Planetary:
    return Planetary(thin=size.thin)
