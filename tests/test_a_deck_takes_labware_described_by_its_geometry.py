"""A liquid handler deck takes a plate or trough that has no PyLabRobot definition, when the request carries its geometry."""

import pytest

from cheshire_drivers.labware_seed import PlateSeedEntry, TroughSeedEntry, WellSeedEntry
from cheshire_drivers.liquid_handler_models import (
    AddDeckLabwareRequest,
    DeckLayoutConfig,
    DeckResourceConfig,
    GetDeckStateRequest,
    ReconcileDeckOccupancyRequest,
)
from cheshire_drivers.plr.liquid_handler import ChatterboxLiquidHandlerDriver
from cheshire_drivers.sims import SimLiquidHandlerDriver

_CARRIER = DeckResourceConfig(name="plt_car", catalog_ref="PLT_CAR_L5AC_A00", rail=7)


def _well(identifier: str, row: int, col: int, x: float, y: float) -> WellSeedEntry:
    return WellSeedEntry(
        identifier=identifier, row=row, col=col, position_x=x, position_y=y, position_z=2.5,
        size_x=16.0, size_y=16.0, size_z=17.4, max_volume=3400.0, bottom_type="flat", material_z_thickness=1.2,
    )


OUR_PLATE = PlateSeedEntry(
    labware_type="our_6_well", display_name="Our 6-well plate",
    num_rows=2, num_cols=3, size_x=127.76, size_y=85.48, size_z=20.0,
    wells=[
        _well(f"{'AB'[row]}{col + 1}", row, col, [10.0, 30.0, 70.0][col], [50.0, 20.0][row])
        for col in range(3) for row in range(2)
    ],
)
OUR_TROUGH = TroughSeedEntry(
    labware_type="our_reservoir", display_name="Our 300 mL reservoir",
    size_x=127.0, size_y=85.0, size_z=44.0, max_volume=300000.0, bottom_type="V",
)


async def _hamilton_deck() -> ChatterboxLiquidHandlerDriver:
    driver = ChatterboxLiquidHandlerDriver()
    await driver.configure_deck(DeckLayoutConfig(deck_type="STARLet", resources=[_CARRIER]))
    await driver.initialize()
    return driver


async def _types_on_the_deck(driver: ChatterboxLiquidHandlerDriver | SimLiquidHandlerDriver) -> dict[str, str]:
    state = await driver.get_deck_state(GetDeckStateRequest())
    return {item.name: item.type for item in state.labware}


@pytest.mark.asyncio
async def test_a_pylabrobot_deck_builds_a_described_plate_from_the_geometry_on_the_request() -> None:
    driver = await _hamilton_deck()

    await driver.add_deck_labware(
        AddDeckLabwareRequest(name="culture_1", catalog_ref="our_6_well", at="plt_car-0", definition=OUR_PLATE)
    )

    assert (await _types_on_the_deck(driver))["culture_1"] == "Plate"


@pytest.mark.asyncio
async def test_a_pylabrobot_deck_builds_a_described_trough_from_the_geometry_on_the_request() -> None:
    driver = await _hamilton_deck()

    await driver.add_deck_labware(
        AddDeckLabwareRequest(name="buffer_1", catalog_ref="our_reservoir", at="plt_car-1", definition=OUR_TROUGH)
    )

    assert (await _types_on_the_deck(driver))["buffer_1"] == "Trough"


@pytest.mark.asyncio
async def test_a_deck_rebuilt_from_its_occupancy_builds_a_described_plate_too() -> None:
    driver = await _hamilton_deck()

    await driver.reconcile_deck_occupancy(ReconcileDeckOccupancyRequest(resources=[
        DeckResourceConfig(name="culture_1", catalog_ref="our_6_well", parent_id="plt_car", site_index=0, definition=OUR_PLATE),
    ]))

    assert (await _types_on_the_deck(driver))["culture_1"] == "Plate"


@pytest.mark.asyncio
async def test_a_name_pylabrobot_does_not_have_and_no_geometry_is_still_refused() -> None:
    driver = await _hamilton_deck()

    with pytest.raises(ValueError, match="Unknown catalog reference: 'our_6_well'"):
        await driver.add_deck_labware(AddDeckLabwareRequest(name="culture_1", catalog_ref="our_6_well", at="plt_car-0"))


@pytest.mark.asyncio
async def test_the_plain_simulator_knows_a_described_plate_is_a_plate() -> None:
    driver = SimLiquidHandlerDriver("lh")
    await driver.configure_deck(DeckLayoutConfig(deck_type="STARLet", resources=[_CARRIER]))

    await driver.add_deck_labware(
        AddDeckLabwareRequest(name="culture_1", catalog_ref="our_6_well", at="plt_car-0", definition=OUR_PLATE)
    )

    assert (await _types_on_the_deck(driver))["culture_1"] == "Plate"
