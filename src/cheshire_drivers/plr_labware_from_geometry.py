"""Build a PyLabRobot plate or trough from the geometry in its catalog entry.

For labware a user describes, which has no PyLabRobot definition. Outside the `plr` package so a
driver wrapper can import it.
"""

from typing import Callable

from cheshire_drivers._plr_compat import ensure_plr_stubs

ensure_plr_stubs()

from pylabrobot.resources.coordinate import Coordinate
from pylabrobot.resources.plate import Plate
from pylabrobot.resources.trough import Trough, TroughBottomType
from pylabrobot.resources.utils import row_index_to_label
from pylabrobot.resources.well import Well, WellBottomType

from cheshire_drivers.labware_seed import PlateSeedEntry, TroughSeedEntry, WellSeedEntry


def _well(plate_name: str, entry: WellSeedEntry) -> Well:
    well = Well(
        name=f"{plate_name}_well_{entry.identifier}",
        size_x=entry.size_x,
        size_y=entry.size_y,
        size_z=entry.size_z,
        material_z_thickness=entry.material_z_thickness,
        bottom_type=entry.bottom_type,
        max_volume=entry.max_volume,
    )
    well.location = Coordinate(entry.position_x, entry.position_y, entry.position_z)
    if entry.volume > 0:
        well.set_volume(entry.volume)
    return well


def _refuse_a_well_that_is_misnamed_or_has_an_unknown_bottom(labware_type: str, well: WellSeedEntry) -> None:
    expected = f"{row_index_to_label(well.row)}{well.col + 1}"
    if well.identifier != expected:
        raise ValueError(
            f"Plate {labware_type!r} names the well at row {well.row} column {well.col} "
            f"{well.identifier!r}, but it must be named {expected!r}"
        )
    if well.bottom_type not in {bottom.value for bottom in WellBottomType}:
        raise ValueError(
            f"Plate {labware_type!r} gives well {well.identifier!r} the bottom_type {well.bottom_type!r}, "
            f"which PyLabRobot does not know"
        )


def plr_plate_from_geometry(entry: PlateSeedEntry) -> Callable[[str], Plate]:
    """A factory for the PyLabRobot plate an entry describes, with every well where the entry puts it."""
    expected = {(row, col) for row in range(entry.num_rows) for col in range(entry.num_cols)}
    given = [(well.row, well.col) for well in entry.wells]
    if len(given) != len(expected) or set(given) != expected:
        raise ValueError(
            f"Plate {entry.labware_type!r} says it has {entry.num_rows} rows and {entry.num_cols} columns, "
            f"but its wells do not fill that grid once each"
        )
    for well in entry.wells:
        _refuse_a_well_that_is_misnamed_or_has_an_unknown_bottom(entry.labware_type, well)
    # PyLabRobot reads the grid's shape from the well identifiers.
    # The order sets which well an index or a column returns: one column after another.
    in_column_order = sorted(entry.wells, key=lambda well: (well.col, well.row))

    def build(name: str) -> Plate:
        return Plate(
            name=name,
            size_x=entry.size_x,
            size_y=entry.size_y,
            size_z=entry.size_z,
            ordered_items={well.identifier: _well(name, well) for well in in_column_order},
            model=entry.labware_type,
        )
    return build


def plr_trough_from_geometry(entry: TroughSeedEntry) -> Callable[[str], Trough]:
    """A factory for the PyLabRobot trough an entry describes."""
    if entry.bottom_type not in {bottom.value for bottom in TroughBottomType}:
        raise ValueError(
            f"Trough {entry.labware_type!r} has the bottom_type {entry.bottom_type!r}, which PyLabRobot does not know"
        )

    def build(name: str) -> Trough:
        return Trough(
            name=name,
            size_x=entry.size_x,
            size_y=entry.size_y,
            size_z=entry.size_z,
            max_volume=entry.max_volume,
            material_z_thickness=entry.material_z_thickness,
            bottom_type=entry.bottom_type,
            model=entry.labware_type,
        )
    return build
