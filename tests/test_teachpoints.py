import pytest
from pydantic import TypeAdapter

from cheshire_drivers.move_parameters import AccessType
from cheshire_drivers.plate_side import PlateSide
from cheshire_drivers.teachpoints import (
    AccessConfig,
    CartesianCoordinates,
    InMemoryTeachpointStore,
    JointCoordinates,
    NullTeachpointStore,
    Teachpoint,
)


def _cartesian() -> CartesianCoordinates:
    return CartesianCoordinates(x=1.0, y=2.0, z=3.0, yaw=0.0, pitch=0.0, roll=0.0)


def _access_cfg(name: str = "my_cfg", access_type: AccessType = "vertical") -> AccessConfig:
    return AccessConfig(
        name=name,
        access_type=access_type,
        gripper_offset=10.0,
        vertical_clearance=15.0,
        horizontal_clearance=50.0,
    )


class TestTeachpointAccessParam:
    def test_access_config_propagates_all_fields(self) -> None:
        cfg = _access_cfg()
        tp = Teachpoint(
            position_id="tp1",
            coordinates=_cartesian(),
            orientation="left",
            access=cfg,
        )
        assert tp.access_type == "vertical"
        assert tp.gripper_offset == 10.0
        assert tp.vertical_clearance == 15.0
        assert tp.horizontal_clearance == 50.0

    def test_access_config_sets_config_name(self) -> None:
        cfg = _access_cfg(name="stack_access")
        tp = Teachpoint(
            position_id="tp1",
            coordinates=_cartesian(),
            orientation="left",
            access=cfg,
        )
        assert tp._access_config_name == "stack_access"

    def test_raises_when_both_access_and_access_type(self) -> None:
        cfg = _access_cfg()
        with pytest.raises(ValueError, match="pass either 'access' or individual access params"):
            Teachpoint(
                position_id="tp1",
                coordinates=_cartesian(),
                orientation="left",
                access=cfg,
                access_type="horizontal",
            )

    def test_individual_params_still_work(self) -> None:
        tp = Teachpoint(
            position_id="tp1",
            coordinates=_cartesian(),
            orientation="left",
            access_type="horizontal",
            gripper_offset=5.0,
            vertical_clearance=8.0,
            horizontal_clearance=200.0,
        )
        assert tp.access_type == "horizontal"
        assert tp.gripper_offset == 5.0
        assert tp.vertical_clearance == 8.0
        assert tp.horizontal_clearance == 200.0
        assert tp._access_config_name is None

    def test_waypoint_without_access(self) -> None:
        tp = Teachpoint(
            position_id="waypoint",
            coordinates=JointCoordinates(base=1.0, shoulder=2.0, elbow=3.0, wrist=4.0),
        )
        assert tp.access_type is None
        assert tp._access_config_name is None
        assert tp.gripper_offset == 20.0
        assert tp.vertical_clearance == 20.0
        assert tp.horizontal_clearance == 100.0


class TestInMemoryTeachpointStoreResolve:
    """`resolve(name)` is the wire-source-of-truth lookup that returns a
    fully-flattened Teachpoint (access fields inlined). For
    `InMemoryTeachpointStore` it is semantically equivalent to `get` because
    the `Teachpoint` constructor inlines the access fields at construction
    time, but the explicit `resolve` name documents the wire contract that
    a gateway uses to materialize the teachpoint payload before dispatch.
    """

    @pytest.mark.asyncio
    async def test_resolve_returns_flattened_teachpoint(self) -> None:
        cfg = _access_cfg()
        tp = Teachpoint(
            position_id="tp1",
            coordinates=_cartesian(),
            orientation="left",
            access=cfg,
        )
        store = InMemoryTeachpointStore([tp])

        resolved = await store.resolve("tp1")

        assert resolved is not None
        assert resolved.position_id == "tp1"
        assert resolved.access_type == "vertical"
        assert resolved.gripper_offset == 10.0
        assert resolved.vertical_clearance == 15.0
        assert resolved.horizontal_clearance == 50.0

    @pytest.mark.asyncio
    async def test_resolve_unknown_name_returns_none(self) -> None:
        store = InMemoryTeachpointStore([])
        assert await store.resolve("missing") is None


class TestNullTeachpointStore:
    """`NullTeachpointStore` is bound on orca-client when no local seed
    exists -- the gateway resolves teachpoint names server-side and pushes
    fully-flattened `Teachpoint` values through `pick_at_coords` /
    `place_at_coords` / `move_to_coords`, so the wire-side driver never
    needs to call `resolve` / `get`. The store fails loudly if anything
    does try a name lookup, surfacing wire-protocol drift instead of
    silently returning None.
    """

    @pytest.mark.asyncio
    async def test_get_raises_loudly(self) -> None:
        store = NullTeachpointStore()
        with pytest.raises(RuntimeError, match="NullTeachpointStore"):
            await store.get("any")

    @pytest.mark.asyncio
    async def test_resolve_raises_loudly(self) -> None:
        store = NullTeachpointStore()
        with pytest.raises(RuntimeError, match="NullTeachpointStore"):
            await store.resolve("any")

    def test_list_sync_returns_empty(self) -> None:
        store = NullTeachpointStore()
        assert store.list_sync() == []


class TestTeachpointGripperAtAndSite:
    def test_a_teachpoint_with_no_gripper_at_stated_has_the_gripper_at_column_1(self) -> None:
        tp = Teachpoint(position_id="pad_1", coordinates=_cartesian(), orientation="left")
        assert tp.gripper_at is PlateSide.COLUMN_1

    def test_a_teachpoint_reaches_its_own_name_when_it_names_no_site(self) -> None:
        tp = Teachpoint(position_id="pad_1", coordinates=_cartesian(), orientation="left")
        assert tp.reaches == "pad_1"
        assert tp.at_its_site() is tp

    def test_a_teachpoint_that_names_a_site_reaches_that_site(self) -> None:
        tp = Teachpoint(
            position_id="pad_1_landscape", coordinates=_cartesian(), orientation="left",
            gripper_at=PlateSide.ROW_LAST, site="pad_1",
        )
        assert tp.reaches == "pad_1"

    def test_the_teachpoint_a_driver_receives_is_named_for_the_site_it_reaches(self) -> None:
        tp = Teachpoint(
            position_id="pad_1_landscape", coordinates=_cartesian(), orientation="left",
            access=_access_cfg(), gripper_at=PlateSide.ROW_LAST, site="pad_1",
        )
        sent = tp.at_its_site()
        assert sent.position_id == "pad_1"
        assert sent.site is None
        assert sent.gripper_at is PlateSide.ROW_LAST
        assert sent.coordinates == tp.coordinates
        assert sent.access_config_name == "my_cfg"
        assert tp.position_id == "pad_1_landscape"

    def test_gripper_at_rides_the_driver_wire_and_site_stays_off_it(self) -> None:
        tp = Teachpoint(
            position_id="pad_1_landscape", coordinates=_cartesian(), orientation="left",
            gripper_at=PlateSide.ROW_LAST, site="pad_1",
        )
        assert tp.to_dict()["gripper_at"] == "ROW_LAST"
        assert Teachpoint.from_dict(tp.to_dict()).gripper_at is PlateSide.ROW_LAST
        assert "site" not in tp.to_dict()

    def test_a_teachpoint_on_the_wire_with_no_gripper_side_is_at_column_1(self) -> None:
        sent = Teachpoint(position_id="pad_1", coordinates=_cartesian(), orientation="left").to_dict()
        del sent["gripper_at"]
        assert Teachpoint.from_dict(sent).gripper_at is PlateSide.COLUMN_1

def _joint() -> JointCoordinates:
    return JointCoordinates(rail=0.0, base=170.0, shoulder=-20.0, elbow=240.0, wrist=-225.0)


class TestAJointSpaceTeachpointKeepsItsElbowSide:
    def test_a_joint_space_teachpoint_round_trips_its_stated_elbow_side(self) -> None:
        tp = Teachpoint(position_id="hotel_1", coordinates=_joint(), orientation="left")
        assert tp.to_dict()["orientation"] == "left"
        assert Teachpoint.from_dict(tp.to_dict()).orientation == "left"

    def test_a_joint_space_teachpoint_that_states_no_elbow_side_round_trips_with_none(self) -> None:
        tp = Teachpoint(position_id="hotel_1", coordinates=_joint())
        assert "orientation" not in tp.to_dict()
        assert Teachpoint.from_dict(tp.to_dict()).orientation is None

    def test_a_joint_space_teachpoint_keeps_its_elbow_side_through_the_pydantic_schema(self) -> None:
        adapter = TypeAdapter(Teachpoint)
        stated = adapter.validate_python(
            Teachpoint(position_id="hotel_1", coordinates=_joint(), orientation="right").to_dict()
        )
        unstated = adapter.validate_python(
            Teachpoint(position_id="hotel_1", coordinates=_joint()).to_dict()
        )
        assert stated.orientation == "right"
        assert adapter.dump_python(stated)["orientation"] == "right"
        assert unstated.orientation is None
        assert "orientation" not in adapter.dump_python(unstated)

    def test_a_cartesian_teachpoint_still_must_state_its_elbow_side(self) -> None:
        with pytest.raises(ValueError, match="must specify orientation"):
            Teachpoint(position_id="pad_1", coordinates=_cartesian())


@pytest.mark.parametrize("coordinates", [
    JointCoordinates(base=1.0, shoulder=2.0, elbow=3.0, wrist=4.0),
    CartesianCoordinates(x=1.0, y=2.0, z=3.0, yaw=0.0, pitch=90.0, roll=0.0),
])
def test_an_elbow_side_that_is_not_left_or_right_is_refused(coordinates: JointCoordinates | CartesianCoordinates) -> None:
    with pytest.raises(ValueError, match="'left' or 'right'"):
        Teachpoint(position_id="p", coordinates=coordinates, orientation="lfet")
