"""Where an arm's jaws stand on one grip, in the arm's gripper-axis units.

The arm's driver moves its jaws to these numbers, and a path planner checks paths at them.
"""

from dataclasses import dataclass

from cheshire_drivers.move_parameters import MoveParameters, jaw_separation
from cheshire_drivers.plate_side import PlateSide


@dataclass(frozen=True)
class JawPlan:
    grip: float
    """Jaws holding the labware on this grip."""
    open: float
    """Jaws passing over the labware before a pick."""
    travel: float
    """Jaws on every move with nothing held."""


def travel_position(closed_gripper_position: float, travel_gripper_position: float | None) -> float:
    """Where an arm's jaws go whenever it holds nothing: its travel setting, or its closed position when unset."""
    return closed_gripper_position if travel_gripper_position is None else travel_gripper_position


def jaw_plan(
    closed_gripper_position: float,
    travel_gripper_position: float,
    handling: MoveParameters,
    gripper_at: PlateSide,
) -> JawPlan:
    """The jaw positions for a grip with the gripper at ``gripper_at``.

    An arm's closed gripper position is set for a grip by a column side. A grip by a row side
    holds the jaws wider by the labware's length less its width.

    Raises:
        NoJawWidthForThisGrip: a grip by a row side on a labware with no `resource_length`.
    """
    grip = closed_gripper_position + jaw_separation(handling, gripper_at) - handling.resource_width
    return JawPlan(grip=grip, open=grip + handling.jaw_opening, travel=travel_gripper_position)
