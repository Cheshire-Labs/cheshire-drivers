"""Pick and place on a SCARA arm, built out of the arm driver's own moves.

The driver exposes primitives: go to a pose, open or close the jaws by so much,
read where the joints are, read the reachable envelope. It does not know what a
nest is, how far a skirt has to rise to clear one, or what counts as having
caught something. Those are this layer's, and every number they need arrives
already resolved on a :class:`MoveParameters`.

The controller's own PickPlate is not used. It reads a taught station index,
which is persistent controller state with a geometry of its own, and it runs the
approach out of reach of the caller, so nothing above it can vary the route per
labware. Composing the legs here puts the route and the geometry in the same
place as the parameters that describe them.
"""

from contextlib import AbstractAsyncContextManager
from math import cos, hypot, radians, sin
from typing import Awaitable, Callable, Dict, Protocol

from pylabrobot.brooks.precise_flex import Axis, ElbowOrientation, WorkEnvelope
from pylabrobot.resources import Coordinate

from cheshire_drivers.jaw_plan import JawPlan, jaw_plan, travel_position
from cheshire_drivers.move_parameters import MoveParameters, out_of_the_nest, over_the_labware
from cheshire_drivers.plate_side import PlateSide


class ArmMotion(Protocol):
    """The arm primitives a composed pick or place is built from."""

    @property
    def closed_gripper_position(self) -> float: ...

    @property
    def gripper_joint_range(self) -> tuple[float | None, float | None]: ...

    def at_speed(self, speed_pct: float | None) -> AbstractAsyncContextManager[None]: ...

    async def set_grasp_data(
        self, plate_width: float, finger_speed_pct: float, grasp_force: float
    ) -> None: ...

    # These two return an awaitable rather than being `async def`: the arm decorates
    # them for its event bus, which erases the coroutine type an `async def` would want.
    def move_to_location(
        self,
        location: Coordinate,
        direction: float,
        *,
        orientation: ElbowOrientation | None = None,
    ) -> Awaitable[None]: ...

    def move_gripper_joint_position(
        self, position: float, force_sensing: bool = False
    ) -> Awaitable[None]: ...

    async def request_joint_position(self) -> Dict[int, float]: ...


GripListener = Callable[[], Awaitable[None]]
"""Called once the jaws hold the labware (pick) or have let go of it (place)."""


class UnreachableTargetError(RuntimeError):
    """A pick or place the arm cannot complete, refused before it starts moving."""


class EmptyGripError(RuntimeError):
    """The jaws closed on nothing, so there is no labware to carry."""


def lift(location: Coordinate, mm: float) -> Coordinate:
    """The same point, raised."""
    return Coordinate(location.x, location.y, location.z + mm)


def back_off(location: Coordinate, direction: float, mm: float) -> Coordinate:
    """Straight back along the approach direction, the way a shelf is entered and left."""
    yaw = radians(direction)
    return Coordinate(location.x - mm * cos(yaw), location.y - mm * sin(yaw), location.z)


def highest_lift(handling: MoveParameters) -> float:
    """The most a pick or place rises above the grip point, for the pre-flight.

    A shelf only ever rises by `z_above`, on both legs.
    """
    if handling.access_type == "vertical":
        return max(
            handling.clearance, over_the_labware(handling), out_of_the_nest(handling)
        )
    return handling.z_above


def assert_reachable(
    envelope: WorkEnvelope,
    location: Coordinate,
    rise: float,
) -> None:
    """Refuse an unreachable target before the controller starts moving toward it.

    Reach is checked at the grip point against the yaw-free tool annulus, so this is
    a cheap refusal and the arm's per-leg kinematics still have the final say. The
    rise is checked too, because a retreat that leaves the Z travel would fail with
    the labware already in the jaws.

    Measured from the arm's own origin, so it holds only for an arm whose origin does
    not move. See `ArmPickPlace` on railed arms.
    """
    reach = hypot(location.x, location.y)
    if not envelope.inner <= reach <= envelope.outer:
        raise UnreachableTargetError(
            f"target at reach {reach:.1f} mm is outside the arm's annulus "
            f"[{envelope.inner:.1f}, {envelope.outer:.1f}]"
        )
    if not envelope.zmin <= location.z <= envelope.zmax:
        raise UnreachableTargetError(
            f"target z={location.z} is outside the arm's Z travel "
            f"[{envelope.zmin}, {envelope.zmax}]"
        )
    if location.z + rise > envelope.zmax:
        raise UnreachableTargetError(
            f"rising {rise} mm above z={location.z} reaches {location.z + rise}, past the "
            f"top of the arm's Z travel {envelope.zmax}"
        )


class ArmPickPlace:
    """One arm's pick and place, sequenced from its moves.

    Single station frame only. A railed arm's reach origin travels with the rail, so
    every coordinate here, and the annulus `assert_reachable` checks against, would
    have to carry the rail position too. Railed arms are refused at the wrapper that
    builds this, and adding one means carrying the rail through both.
    """

    def __init__(self, backend: ArmMotion, travel_gripper_position: float | None = None) -> None:
        self._arm = backend
        self._travel_gripper_position = travel_gripper_position

    def travel_position(self) -> float:
        """Where this arm's jaws go when it holds nothing. UnreachableTargetError if that is off the gripper axis."""
        travel = travel_position(self._arm.closed_gripper_position, self._travel_gripper_position)
        self._refuse_a_travel_position_off_the_axis(travel)
        return travel

    def plan_for(self, handling: MoveParameters, gripper_at: PlateSide) -> JawPlan:
        """This arm's jaw plan for a grip with the gripper at ``gripper_at``.

        Raises:
            NoJawWidthForThisGrip: a grip by a row side on a labware with no `resource_length`.
            UnreachableTargetError: the jaws cannot reach this grip, or the travel position is off the gripper axis.
        """
        jaws = jaw_plan(self._arm.closed_gripper_position, self.travel_position(), handling, gripper_at)
        self._refuse_a_grip_the_jaws_cannot_make(jaws)
        return jaws

    async def pick(
        self,
        location: Coordinate,
        direction: float,
        handling: MoveParameters,
        jaws: JawPlan,
        orientation: ElbowOrientation | None = None,
        envelope: WorkEnvelope | None = None,
        finger_speed_pct: float = 50.0,
        grasp_force: float = 10.0,
        on_grip: GripListener | None = None,
    ) -> None:
        """Go to the site, open over it, reach in, close on the labware, and lift it clear of what held it.

        The arm carries the labware with the jaws at `jaws.grip`.

        `finger_speed_pct` and `grasp_force` go out verbatim as the controller's
        GraspData, which the vendor documents as feeding its own PickPlate. This
        sequence does not use PickPlate, and the close commands `jaws.grip` either
        way, so neither changes where the fingers stop.

        Raises:
            UnreachableTargetError: if the target or the retreat leaves the envelope, the jaws cannot
                reach this grip, or the travel position is off the gripper axis.
            EmptyGripError: if the jaws close without the labware holding them apart.
                The arm is backed out of the site and the jaws go to `jaws.travel` first.
        """
        if envelope is not None:
            assert_reachable(envelope, location, highest_lift(handling))
        self._refuse_a_grip_the_jaws_cannot_make(jaws)
        self._refuse_a_travel_position_off_the_axis(jaws.travel)
        async with self._arm.at_speed(handling.speed):
            await self._arm.set_grasp_data(
                plate_width=handling.resource_width + jaws.grip - self._arm.closed_gripper_position,
                finger_speed_pct=finger_speed_pct,
                grasp_force=grasp_force,
            )
            await self._reach_in(
                location, direction, handling, orientation, over_the_labware(handling),
                at_the_entry=lambda: self._open_to(jaws.open),
            )
            try:
                await self._grip(jaws.grip, handling.plate_present_margin)
            except EmptyGripError:
                await self._back_out(
                    location, direction, handling, orientation, over_the_labware(handling)
                )
                # A grip read as empty can still hold a labware, so a move that closes the jaws is force limited.
                await self._arm.move_gripper_joint_position(jaws.travel, force_sensing=jaws.travel < jaws.grip)
                raise
            if on_grip is not None:
                await on_grip()
            await self._back_out(
                location, direction, handling, orientation, out_of_the_nest(handling)
            )

    async def place(
        self,
        location: Coordinate,
        direction: float,
        handling: MoveParameters,
        orientation: ElbowOrientation | None = None,
        envelope: WorkEnvelope | None = None,
        on_grip: GripListener | None = None,
    ) -> None:
        """Reach in with the labware, let go, lift the fingers off it, then move the jaws to the travel position.

        Takes no jaw plan: the release opens off wherever the labware is holding the jaws.
        The jaws go to the travel position only once the arm has backed out, clear of the labware.
        """
        if envelope is not None:
            assert_reachable(envelope, location, highest_lift(handling))
        travel = self.travel_position()
        async with self._arm.at_speed(handling.speed):
            await self._reach_in(
                location, direction, handling, orientation, out_of_the_nest(handling)
            )
            await self._release(handling.jaw_opening)
            if on_grip is not None:
                await on_grip()
            await self._back_out(
                location, direction, handling, orientation, over_the_labware(handling)
            )
            await self._arm.move_gripper_joint_position(travel, force_sensing=False)

    async def _move_to(
        self,
        location: Coordinate,
        direction: float,
        orientation: ElbowOrientation | None,
    ) -> None:
        await self._arm.move_to_location(location, direction, orientation=orientation)

    async def _reach_in(
        self,
        location: Coordinate,
        direction: float,
        handling: MoveParameters,
        orientation: ElbowOrientation | None,
        entry_lift: float,
        at_the_entry: Callable[[], Awaitable[None]] | None = None,
    ) -> None:
        """Travel from clear air onto the labware, by the route the site allows.

        `at_the_entry` runs once the arm has reached the site's entry point and before it goes in.
        A pick opens its jaws there, so the arm travels to the site with them at the travel position.

        A vertical site is entered from directly above, no lower than `entry_lift`:
        the arm cannot descend onto a labware from under the top of it, whatever the
        site says, so `clearance` is the site's floor rather than the answer. A tight
        nest raising it still wins. A horizontal site is a shelf, where `clearance` is
        a standoff along the approach and not a height: stand off, come in level, then
        close the gap.
        """
        if handling.access_type == "vertical":
            await self._move_to(
                lift(location, max(handling.clearance, entry_lift)), direction, orientation
            )
            if at_the_entry is not None:
                await at_the_entry()
            await self._move_to(location, direction, orientation)
            return
        standoff = back_off(location, direction, handling.clearance)
        await self._move_to(lift(standoff, handling.z_above), direction, orientation)
        if at_the_entry is not None:
            await at_the_entry()
        await self._move_to(standoff, direction, orientation)
        await self._move_to(location, direction, orientation)

    async def _back_out(
        self,
        location: Coordinate,
        direction: float,
        handling: MoveParameters,
        orientation: ElbowOrientation | None,
        rise: float,
    ) -> None:
        """Travel from the labware back to clear air, retracing `_reach_in`.

        A vertical site is left by rising clear of it, no lower than `clearance`,
        the same floor `_reach_in` puts under the way down: the site's floor is a
        property of the site, not of which direction the arm happens to be going.
        Honouring it on the way in and not on the way out would also put the
        pre-flight `highest_lift` check above a Z the retreat never reaches.

        A shelf is left by rising only the little the site declares, enough for the
        lip, and then withdrawing level: there is nothing to traverse over inside a
        hotel, and a full lift would meet the shelf above.
        """
        if handling.access_type == "vertical":
            await self._move_to(
                lift(location, max(handling.clearance, rise)), direction, orientation
            )
            return
        raised = lift(location, handling.z_above)
        await self._move_to(raised, direction, orientation)
        await self._move_to(
            back_off(raised, direction, handling.clearance), direction, orientation
        )

    def _refuse_a_grip_the_jaws_cannot_make(self, jaws: JawPlan) -> None:
        grip_wider_by = jaws.grip - self._arm.closed_gripper_position
        # A grip at the calibrated position opens as far as the axis allows; one off it must fit the axis.
        floor, ceiling = self._arm.gripper_joint_range
        if grip_wider_by < 0 and floor is not None and jaws.grip < floor:
            raise UnreachableTargetError(
                f"this grip holds the labware with the jaws at {jaws.grip:.1f}, below the end of the gripper "
                f"axis ({floor:.1f}). The jaws do not close far enough to hold it by that side."
            )
        if grip_wider_by > 0 and ceiling is not None and jaws.open > ceiling:
            raise UnreachableTargetError(
                f"this grip needs the jaws open to {jaws.open:.1f} to pass over the labware, past the end of "
                f"the gripper axis ({ceiling:.1f}). The jaws do not open wide enough to hold it by that side."
            )

    def _refuse_a_travel_position_off_the_axis(self, travel: float) -> None:
        floor, ceiling = self._arm.gripper_joint_range
        if (floor is not None and travel < floor) or (ceiling is not None and travel > ceiling):
            raise UnreachableTargetError(
                f"the arm's travel_gripper_position is {travel:.1f}, outside the gripper axis "
                f"({floor} to {ceiling}). Set travel_gripper_position in the arm's setup to a value on the axis."
            )

    async def _grip(self, closed: float, plate_present_margin: float) -> None:
        """Close to the grip position ``closed`` and check something is in the jaws.

        The commanded position is where a held labware wants the fingers. Commanding
        tighter and letting the labware stop them holds a standing position error,
        which the controller reads as an overheating motor rather than as a grip.
        """
        await self._arm.move_gripper_joint_position(closed, force_sensing=True)
        joints = await self._arm.request_joint_position()
        if joints[Axis.GRIPPER] < closed + plate_present_margin:
            raise EmptyGripError(
                f"the gripper closed to {joints[Axis.GRIPPER]:.1f} with nothing in it: a held "
                f"resource keeps the jaws more than {plate_present_margin:.1f} above the grip "
                f"position ({closed:.1f}). If something IS in the jaws, that pair is wrong for "
                f"this labware - the width of the face being gripped is what decides both."
            )

    async def _release(self, jaw_opening: float) -> None:
        """Open a step off the labware, rather than sweeping the fingers to the stop."""
        joints = await self._arm.request_joint_position()
        await self._open_to(joints[Axis.GRIPPER] + jaw_opening)

    async def _open_to(self, position: float) -> None:
        """Open the jaws, never past the end of the gripper axis.

        A release opens off wherever a held labware left the jaws, which is already
        part of the way to the stop, so the step off it can reach the end. The driver
        holds its own targets inside the axis as well; sending one it can see is out
        of range would be asking it to correct a mistake this layer could avoid.
        """
        _, ceiling = self._arm.gripper_joint_range
        if ceiling is not None:
            position = min(position, ceiling)
        await self._arm.move_gripper_joint_position(position, force_sensing=False)
