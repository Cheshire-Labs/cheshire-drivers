"""An arm's setup file can state the narrowest and widest labware its gripper holds."""

import pytest
from pydantic import ValidationError

from cheshire_drivers.device_setup import DeviceSetup, GripRange
from cheshire_drivers.driver_lookup import check_device_setup


def test_an_arms_setup_states_its_grip_range_in_mm() -> None:
    setup = DeviceSetup.model_validate({"grip_range": {"min_mm": 8, "max_mm": 30}})

    assert setup.grip_range == GripRange(min_mm=8.0, max_mm=30.0)
    check_device_setup("arm", "transporter", setup)


def test_a_setup_that_states_no_grip_range_has_none() -> None:
    assert DeviceSetup().grip_range is None


@pytest.mark.parametrize("width, holds", [(7.9, False), (8.0, True), (12.0, True), (30.0, True), (30.1, False)])
def test_a_grip_range_holds_a_width_from_its_minimum_to_its_maximum(width: float, holds: bool) -> None:
    assert GripRange(min_mm=8.0, max_mm=30.0).holds(width) is holds


@pytest.mark.parametrize("grip_range", [
    {"min_mm": 30, "max_mm": 8},
    {"min_mm": -1, "max_mm": 30},
    {"min_mm": 8},
    {"min_mm": 8, "max_mm": 30, "units": "inches"},
])
def test_a_grip_range_that_makes_no_sense_is_refused(grip_range: dict[str, float | str]) -> None:
    with pytest.raises(ValidationError):
        DeviceSetup.model_validate({"grip_range": grip_range})


def test_a_grip_range_on_a_device_that_is_not_an_arm_is_refused_and_names_the_device() -> None:
    setup = DeviceSetup.model_validate({"grip_range": {"min_mm": 8, "max_mm": 30}})

    with pytest.raises(ValueError, match="'shaker_1'.*only an arm.*grip_range"):
        check_device_setup("shaker_1", "shaker", setup)
