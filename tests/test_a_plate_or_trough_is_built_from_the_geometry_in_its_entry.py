"""A plate or trough a user describes, with no PyLabRobot definition behind it, is built from the geometry in its entry."""

import pytest

from cheshire_drivers.labware_interfaces import IPlate, ITrough
from cheshire_drivers.labware_seed import PlateSeedEntry, TroughSeedEntry, WellSeedEntry, load_labware_seed
from cheshire_drivers.plr.labware_converter import PLRLabwareConverter
from pylabrobot.resources.utils import row_index_to_label

from cheshire_drivers.plr.labware_from_geometry import plate_from_geometry, trough_from_geometry


def _well(identifier: str, row: int, col: int, x: float, y: float) -> WellSeedEntry:
    return WellSeedEntry(
        identifier=identifier, row=row, col=col, position_x=x, position_y=y, position_z=2.5,
        size_x=16.0, size_y=16.0, size_z=17.4, max_volume=3400.0, bottom_type="flat", material_z_thickness=1.2,
    )


def _six_well_plate_with_a_wide_middle_gap() -> PlateSeedEntry:
    """Two rows of three wells. The gap between columns 2 and 3 is wider than between 1 and 2."""
    columns = [10.0, 30.0, 70.0]
    rows = [50.0, 20.0]
    wells = [
        _well(f"{'AB'[row]}{col + 1}", row, col, columns[col], rows[row])
        for col in range(3) for row in range(2)
    ]
    return PlateSeedEntry(
        labware_type="our_6_well", display_name="Our 6-well plate",
        num_rows=2, num_cols=3, size_x=127.76, size_y=85.48, size_z=20.0, wells=wells,
    )


def test_a_plate_keeps_the_position_of_every_well_in_its_entry() -> None:
    entry = _six_well_plate_with_a_wide_middle_gap()

    plate = plate_from_geometry(entry)("plate_1")
    plr_plate = PLRLabwareConverter().to_plr_plate(plate)

    assert isinstance(plate, IPlate)
    assert (plate.name, plate.num_rows, plate.num_cols) == ("plate_1", 2, 3)
    assert (plate.size_x, plate.size_y, plate.size_z) == (127.76, 85.48, 20.0)
    for well in entry.wells:
        location = plr_plate.get_well(well.identifier).location
        assert location is not None
        assert (location.x, location.y, location.z) == (well.position_x, well.position_y, well.position_z)


def test_a_plates_wells_keep_their_size_volume_bottom_and_wall_thickness() -> None:
    plate = plate_from_geometry(_six_well_plate_with_a_wide_middle_gap())("plate_1")

    well = plate.well("B3")
    plr_well = PLRLabwareConverter().to_plr_well(well)

    assert (well.size_x, well.size_y, well.size_z, well.max_volume) == (16.0, 16.0, 17.4, 3400.0)
    assert well.bottom_type == "flat"
    assert plr_well.material_z_thickness == 1.2


def test_two_plates_built_from_one_entry_do_not_share_wells() -> None:
    build = plate_from_geometry(_six_well_plate_with_a_wide_middle_gap())
    first, second = build("plate_1"), build("plate_2")

    first.well("A1").set_volume(500.0)

    assert second.well("A1").volume == 0.0


def test_every_built_in_plate_rebuilt_from_its_entry_has_pylabrobots_well_positions() -> None:
    """The entries were written from PyLabRobot's plates, so building one back must land every well where PyLabRobot has it."""
    plates = [entry for entry in load_labware_seed() if isinstance(entry, PlateSeedEntry)]
    assert plates

    for entry in plates:
        rebuilt = PLRLabwareConverter().to_plr_plate(plate_from_geometry(entry)("p"))
        assert (rebuilt.num_items_x, rebuilt.num_items_y) == (entry.num_cols, entry.num_rows)
        for well in entry.wells:
            location = rebuilt.get_well(well.identifier).location
            assert location is not None
            assert (location.x, location.y, location.z) == (well.position_x, well.position_y, well.position_z)


def test_a_plate_whose_wells_do_not_fill_its_grid_is_refused() -> None:
    entry = _six_well_plate_with_a_wide_middle_gap()
    missing_one = entry.model_copy(update={"wells": entry.wells[:-1]})

    with pytest.raises(ValueError, match="our_6_well"):
        plate_from_geometry(missing_one)


def test_a_trough_is_built_at_the_size_volume_and_bottom_in_its_entry() -> None:
    entry = TroughSeedEntry(
        labware_type="our_reservoir", display_name="Our 300 mL reservoir",
        size_x=127.0, size_y=85.0, size_z=44.0, max_volume=300000.0, bottom_type="V", material_z_thickness=1.5,
    )

    trough = trough_from_geometry(entry)("reservoir_1")
    plr_trough = PLRLabwareConverter().to_plr_trough(trough)
    assert plr_trough.material_z_thickness == 1.5

    assert isinstance(trough, ITrough)
    assert trough.name == "reservoir_1"
    assert (trough.size_x, trough.size_y, trough.size_z, trough.max_volume) == (127.0, 85.0, 44.0, 300000.0)
    assert plr_trough.bottom_type.value == "V"


def test_a_plate_with_two_wells_of_one_identifier_is_refused() -> None:
    entry = _six_well_plate_with_a_wide_middle_gap()
    renamed = [well.model_copy(update={"identifier": "A1"}) if well.identifier == "B1" else well for well in entry.wells]

    with pytest.raises(ValueError, match="our_6_well.*'B1'"):
        plate_from_geometry(entry.model_copy(update={"wells": renamed}))


def test_a_plate_with_a_well_named_for_the_wrong_row_and_column_is_refused() -> None:
    entry = _six_well_plate_with_a_wide_middle_gap()
    renamed = [well.model_copy(update={"identifier": "C9"}) if well.identifier == "B3" else well for well in entry.wells]

    with pytest.raises(ValueError, match="our_6_well.*'C9'.*'B3'"):
        plate_from_geometry(entry.model_copy(update={"wells": renamed}))


def test_a_plate_with_a_well_bottom_pylabrobot_does_not_know_is_refused() -> None:
    entry = _six_well_plate_with_a_wide_middle_gap()
    round_bottomed = [well.model_copy(update={"bottom_type": "round"}) for well in entry.wells]

    with pytest.raises(ValueError, match="our_6_well.*'round'"):
        plate_from_geometry(entry.model_copy(update={"wells": round_bottomed}))


def test_a_plate_with_more_than_twenty_six_rows_names_its_wells_as_pylabrobot_does() -> None:
    wells = [
        WellSeedEntry(
            identifier=f"{row_index_to_label(row)}1", row=row, col=0, position_x=1.0, position_y=float(row), position_z=1.0,
            size_x=1.0, size_y=1.0, size_z=5.0, max_volume=10.0, bottom_type="flat", material_z_thickness=0.5,
        )
        for row in range(28)
    ]
    entry = PlateSeedEntry(
        labware_type="tall_plate", display_name="Tall plate",
        num_rows=28, num_cols=1, size_x=10.0, size_y=40.0, size_z=10.0, wells=wells,
    )

    plate = plate_from_geometry(entry)("tall_1")

    assert PLRLabwareConverter().to_plr_plate(plate).get_well("AB1").location is not None


def test_a_trough_with_a_bottom_pylabrobot_does_not_know_is_refused() -> None:
    entry = TroughSeedEntry(
        labware_type="our_reservoir", display_name="Our reservoir",
        size_x=127.0, size_y=85.0, size_z=44.0, max_volume=300000.0, bottom_type="round",
    )

    with pytest.raises(ValueError, match="our_reservoir.*'round'"):
        trough_from_geometry(entry)


def test_a_well_starts_holding_the_volume_its_entry_gives() -> None:
    base = _six_well_plate_with_a_wide_middle_gap()
    entry = base.model_copy(update={"wells": [base.wells[0].model_copy(update={"volume": 250.0}), *base.wells[1:]]})

    plate = plate_from_geometry(entry)("plate_1")

    assert plate.well(entry.wells[0].identifier).volume == 250.0
    assert plate.well(entry.wells[1].identifier).volume == 0.0
