"""Build a plate or trough from the geometry in its catalog entry, behind the labware interfaces.

For labware a user describes, which has no PyLabRobot definition. Built-in labware builds
PyLabRobot's own definition.
"""

from typing import Callable

from cheshire_drivers.labware_seed import PlateSeedEntry, TroughSeedEntry
from cheshire_drivers.plr.labware import PLRPlateAdapter, PLRTroughAdapter
from cheshire_drivers.plr_labware_from_geometry import plr_plate_from_geometry, plr_trough_from_geometry


def plate_from_geometry(entry: PlateSeedEntry) -> Callable[[str], PLRPlateAdapter]:
    """A factory for the plate an entry describes, with every well where the entry puts it."""
    build = plr_plate_from_geometry(entry)
    return lambda name: PLRPlateAdapter(build(name))


def trough_from_geometry(entry: TroughSeedEntry) -> Callable[[str], PLRTroughAdapter]:
    """A factory for the trough an entry describes."""
    build = plr_trough_from_geometry(entry)
    return lambda name: PLRTroughAdapter(build(name))
