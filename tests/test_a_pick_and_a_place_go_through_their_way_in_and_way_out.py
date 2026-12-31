"""The arm goes through the way in, reaches the site, then goes through the way out, each in the order sent."""
import pytest

from pylabrobot.resources import Coordinate

from cheshire_drivers.move_parameters import SEED_MOVE_PARAMETERS
from cheshire_drivers.plr import PLRTransporterBackendWrapper
from cheshire_drivers.teachpoints import CartesianCoordinates, Teachpoint
from cheshire_drivers.transporter_models import PickAtCoordsRequest, PlaceAtCoordsRequest

from tests.arm_backend_mock import RecordingArmBackend

SITE_X = 100.0


def _at(position_id: str, x: float) -> Teachpoint:
    return Teachpoint(
        position_id=position_id,
        coordinates=CartesianCoordinates(x=x, y=200, z=50, yaw=0, pitch=0, roll=0),
        orientation="right",
        access_type="vertical",
    )


HUB, MID, NEAR = _at("hub", 300.0), _at("mid", 200.0), _at("near", 150.0)


def _moves(backend: RecordingArmBackend) -> list[tuple[int, Coordinate]]:
    """Each move the arm made to a location, with where it falls among the arm's calls."""
    moves: list[tuple[int, Coordinate]] = []
    for index, (name, args) in enumerate(backend.calls):
        if name == "move_to_location":
            location = args[0]
            assert isinstance(location, Coordinate)
            moves.append((index, location))
    return moves


def _waypoint_xs(backend: RecordingArmBackend) -> list[float]:
    """The x of each move away from the site, in the order the arm made them."""
    return [location.x for _, location in _moves(backend) if location.x != SITE_X]


def _moves_before_and_after_the_site(backend: RecordingArmBackend) -> tuple[int, int]:
    moves = _moves(backend)
    at_site = [index for index, location in moves if location.x == SITE_X]
    before = [index for index, _ in moves if index < at_site[0]]
    after = [index for index, _ in moves if index > at_site[-1]]
    return len(before), len(after)


@pytest.mark.asyncio
async def test_a_pick_through_saved_gateways_goes_in_outermost_first_and_back_out_the_same_way() -> None:
    backend = RecordingArmBackend(has_rail=False)

    await PLRTransporterBackendWrapper(backend).pick_at_coords(PickAtCoordsRequest(
        teachpoint=_at("site", SITE_X), way_in=[HUB, MID, NEAR], way_out=[NEAR, MID, HUB],
        handling=SEED_MOVE_PARAMETERS,
    ))

    assert _waypoint_xs(backend) == [300.0, 200.0, 150.0, 150.0, 200.0, 300.0]
    assert _moves_before_and_after_the_site(backend) == (3, 3)


@pytest.mark.asyncio
async def test_a_place_through_saved_gateways_goes_in_outermost_first_and_back_out_the_same_way() -> None:
    backend = RecordingArmBackend(has_rail=False)

    await PLRTransporterBackendWrapper(backend).place_at_coords(PlaceAtCoordsRequest(
        teachpoint=_at("site", SITE_X), way_in=[HUB, MID, NEAR], way_out=[NEAR, MID, HUB],
        handling=SEED_MOVE_PARAMETERS,
    ))

    assert _waypoint_xs(backend) == [300.0, 200.0, 150.0, 150.0, 200.0, 300.0]


@pytest.mark.asyncio
async def test_a_way_out_that_differs_from_the_way_in_is_followed_as_sent() -> None:
    backend = RecordingArmBackend(has_rail=False)
    other = _at("other", 250.0)

    await PLRTransporterBackendWrapper(backend).pick_at_coords(PickAtCoordsRequest(
        teachpoint=_at("site", SITE_X), way_in=[HUB, NEAR], way_out=[other],
        handling=SEED_MOVE_PARAMETERS,
    ))

    assert _waypoint_xs(backend) == [300.0, 150.0, 250.0]


@pytest.mark.asyncio
async def test_a_pick_with_no_way_out_stays_over_the_site() -> None:
    backend = RecordingArmBackend(has_rail=False)

    await PLRTransporterBackendWrapper(backend).pick_at_coords(PickAtCoordsRequest(
        teachpoint=_at("site", SITE_X), way_in=[HUB], handling=SEED_MOVE_PARAMETERS,
    ))

    assert _waypoint_xs(backend) == [300.0]
