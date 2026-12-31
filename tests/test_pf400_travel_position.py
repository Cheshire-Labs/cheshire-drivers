"""A PF400's travel position: the gripper-axis value its jaws go to whenever it holds nothing."""

import pytest

from cheshire_drivers.plr.pf400_arm import arm_setup
from cheshire_drivers.plr.transporter import precise_flex_from_setup


def test_an_arm_setup_with_no_travel_position_travels_at_its_closed_position() -> None:
    arm = arm_setup({"closed_gripper_position": 72.0})

    assert arm.travel_position() == 72.0


def test_an_arm_setup_names_its_travel_position() -> None:
    assert arm_setup({"travel_gripper_position": 68.0}).travel_position() == 68.0


def test_an_arm_setup_refuses_a_travel_position_that_is_not_a_number() -> None:
    with pytest.raises(ValueError, match="travel_gripper_position"):
        arm_setup({"travel_gripper_position": float("inf")})


def test_a_preciseflex_built_from_its_setup_travels_where_the_setup_says() -> None:
    driver = precise_flex_from_setup("127.0.0.1", 10100, {"travel_gripper_position": 68.0})

    assert driver._pick_place.travel_position() == 68.0
