"""Converts IPlate/IWell/ITrough/ITube to PLR objects for PLR-backed devices.

Used by PLR device wrappers (e.g., liquid handler) when they need
native PLR objects for coordinate calculations and backend operations.

Each input is an adapter (PLRPlateAdapter, or the matching well / trough /
tube / tip-rack adapter) wrapping an existing PLR object. The wrapped object
is returned directly so parent chains, trackers, and callbacks survive.
A plate described by a catalog entry is built with `plate_from_geometry` first.
"""

from typing import Protocol, runtime_checkable

from pylabrobot.resources.plate import Plate
from pylabrobot.resources.well import Well
from pylabrobot.resources.trough import Trough
from pylabrobot.resources.tube import Tube
from pylabrobot.resources.tip_rack import TipRack

from cheshire_drivers.labware_interfaces import IPlate, ITube, IWell
from cheshire_drivers.plr.labware import PLRPlateAdapter, PLRWellAdapter, PLRTroughAdapter, PLRTipRackAdapter, PLRTubeAdapter


@runtime_checkable
class _HasWellGeometry(Protocol):
    """Minimal well protocol for geometry extraction."""
    identifier: str
    position_x: float
    position_y: float
    position_z: float
    size_x: float
    size_y: float
    size_z: float
    max_volume: float
    volume: float
    bottom_type: str

    @property
    def row(self) -> int: ...
    @property
    def col(self) -> int: ...


@runtime_checkable
class _HasPlateGeometry(Protocol):
    """Minimal plate protocol for geometry extraction.

    `name` is read-only so frozen Pydantic models (e.g. `PlateSeedEntry`)
    can satisfy the protocol via an aliasing property. Mutable attributes
    (PLR's `Plate.name`) satisfy the read-only requirement implicitly.
    """
    num_rows: int
    num_cols: int
    size_x: float
    size_y: float
    size_z: float

    @property
    def name(self) -> str: ...

    def well(self, identifier: str) -> _HasWellGeometry: ...


class PLRLabwareConverter:
    """Converts IPlate/IWell/ITrough/ITube to PLR objects for PLR-backed devices."""

    def to_plr_plate(self, plate: IPlate | PLRPlateAdapter) -> Plate:
        """The PLR Plate behind a plate adapter, with its parent chain, trackers and callbacks."""
        if isinstance(plate, PLRPlateAdapter):
            return plate._plate
        raise TypeError(f"Cannot convert {type(plate).__name__!r} to a PLR Plate: only PLRPlateAdapter is supported.")

    def to_plr_well(self, well: IWell | PLRWellAdapter) -> Well:
        """The PLR Well behind a well adapter."""
        if isinstance(well, PLRWellAdapter):
            return well._well
        raise TypeError(f"Cannot convert {type(well).__name__!r} to a PLR Well: only PLRWellAdapter is supported.")

    def to_plr_tube(self, tube: ITube | PLRTubeAdapter) -> Tube:
        """The PLR Tube behind an ITube. Only ``PLRTubeAdapter`` is supported."""
        if isinstance(tube, PLRTubeAdapter):
            return tube._container
        raise TypeError(f"Cannot convert {type(tube).__name__!r} to a PLR Tube: only PLRTubeAdapter is supported.")

    def to_plr_trough(self, trough: object) -> Trough:
        """Convert an ITrough to a PLR Trough.

        V1 requires PLR-typed troughs (wrap with ``PLRTroughAdapter``).
        Non-PLR troughs raise so a topology error surfaces at first
        dispatch rather than silently producing an empty trough.
        """
        if isinstance(trough, PLRTroughAdapter):
            return trough._container
        raise NotImplementedError(
            f"Cannot convert {type(trough).__name__!r} to a PLR Trough: only "
            f"PLRTroughAdapter is supported in V1. Wrap your trough with "
            f"PLRTroughAdapter at topology construction, or use one of the "
            f"PLR-backed troughs from cheshire_drivers.plr.troughs.",
        )

    def to_plr_tip_rack(self, rack: object) -> TipRack:
        """Convert an ITipRack to a PLR TipRack.

        V1 requires PLR-typed tip racks (wrap with ``PLRTipRackAdapter``).
        Non-PLR tip racks raise so a topology error surfaces at first
        dispatch rather than silently producing an empty rack.
        """
        if isinstance(rack, PLRTipRackAdapter):
            return rack._rack
        raise NotImplementedError(
            f"Cannot convert {type(rack).__name__!r} to a PLR TipRack: only "
            f"PLRTipRackAdapter is supported in V1. Wrap your tip rack with "
            f"PLRTipRackAdapter at topology construction, or use one of the "
            f"PLR-backed tip racks from cheshire_drivers.plr.tip_racks.",
        )
