"""The three jaw positions one grip uses, worked out in one place."""

import pytest

from cheshire_drivers.jaw_plan import JawPlan, jaw_plan, travel_position
from cheshire_drivers.move_parameters import (
    SEED_MOVE_PARAMETERS,
    MoveParameterPatch,
    MoveParameters,
    NoJawWidthForThisGrip,
)
from cheshire_drivers.plate_side import PlateSide

CLOSED = 75.5
TRAVEL = 70.0


def _handling(**overrides: float | None) -> MoveParameters:
    return MoveParameterPatch.model_validate(overrides).apply_to(SEED_MOVE_PARAMETERS)


HANDLING = _handling(resource_width=85.0, resource_length=127.0, jaw_opening=14.0)


@pytest.mark.parametrize("gripper_at", [PlateSide.COLUMN_1, PlateSide.COLUMN_LAST])
def test_a_grip_by_a_column_side_closes_at_the_arms_closed_position(gripper_at: PlateSide) -> None:
    assert jaw_plan(CLOSED, TRAVEL, HANDLING, gripper_at) == JawPlan(grip=75.5, open=89.5, travel=70.0)


@pytest.mark.parametrize("gripper_at", [PlateSide.ROW_A, PlateSide.ROW_LAST])
def test_a_grip_by_a_row_side_closes_wider_by_the_length_less_the_width(gripper_at: PlateSide) -> None:
    # 127 - 85 = 42 wider than the closed position, and the jaws open 14 past that.
    assert jaw_plan(CLOSED, TRAVEL, HANDLING, gripper_at) == JawPlan(grip=117.5, open=131.5, travel=70.0)


def test_a_grip_by_a_row_side_on_a_labware_with_no_length_has_no_plan() -> None:
    with pytest.raises(NoJawWidthForThisGrip):
        jaw_plan(CLOSED, TRAVEL, _handling(resource_length=None), PlateSide.ROW_A)


def test_an_arm_with_no_travel_position_set_travels_at_its_closed_position() -> None:
    assert travel_position(CLOSED, None) == CLOSED


def test_an_arm_with_a_travel_position_set_travels_there() -> None:
    assert travel_position(CLOSED, TRAVEL) == TRAVEL
