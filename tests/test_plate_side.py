import pytest

from cheshire_drivers.plate_side import CannotPlaceAcrossAxes, PlateOrientation, PlateSide

ROW_A, ROW_LAST, COLUMN_1, COLUMN_LAST = PlateSide.ROW_A, PlateSide.ROW_LAST, PlateSide.COLUMN_1, PlateSide.COLUMN_LAST


@pytest.mark.parametrize("gripper_at", list(PlateSide))
def test_a_plate_sitting_the_reference_way_is_held_by_the_side_the_gripper_is_at(gripper_at: PlateSide) -> None:
    assert gripper_at.held_when_picked(turned=False) is gripper_at


@pytest.mark.parametrize(
    ("gripper_at", "held_by"),
    [(ROW_A, ROW_LAST), (ROW_LAST, ROW_A), (COLUMN_1, COLUMN_LAST), (COLUMN_LAST, COLUMN_1)],
)
def test_a_turned_plate_is_held_by_the_opposite_side(gripper_at: PlateSide, held_by: PlateSide) -> None:
    assert gripper_at.held_when_picked(turned=True) is held_by


@pytest.mark.parametrize(
    ("held_by", "gripper_at", "lands_turned"),
    [(COLUMN_1, COLUMN_1, False), (COLUMN_1, COLUMN_LAST, True), (ROW_LAST, ROW_LAST, False), (ROW_LAST, ROW_A, True)],
)
def test_a_plate_lands_the_reference_way_through_the_side_it_is_held_by_and_turned_through_the_opposite_one(
    held_by: PlateSide, gripper_at: PlateSide, lands_turned: bool,
) -> None:
    assert held_by.lands_turned_through(gripper_at) is lands_turned


@pytest.mark.parametrize(
    ("held_by", "gripper_at"),
    [(COLUMN_1, ROW_A), (COLUMN_LAST, ROW_LAST), (ROW_A, COLUMN_1), (ROW_LAST, COLUMN_LAST)],
)
def test_a_plate_held_on_one_axis_cannot_be_placed_through_a_teachpoint_on_the_other(
    held_by: PlateSide, gripper_at: PlateSide,
) -> None:
    assert not held_by.on_the_axis_of(gripper_at)
    with pytest.raises(CannotPlaceAcrossAxes, match="needs a regrip first"):
        held_by.lands_turned_through(gripper_at)


@pytest.mark.parametrize("turned", [False, True])
@pytest.mark.parametrize("gripper_at", list(PlateSide))
def test_a_plate_put_back_through_the_teachpoint_it_was_picked_through_sits_as_it_did(
    gripper_at: PlateSide, turned: bool,
) -> None:
    assert gripper_at.held_when_picked(turned=turned).lands_turned_through(gripper_at) is turned


@pytest.mark.parametrize(
    ("side", "is_a_row_side"),
    [(PlateSide.ROW_A, True), (PlateSide.ROW_LAST, True), (PlateSide.COLUMN_1, False), (PlateSide.COLUMN_LAST, False)],
)
def test_a_gripper_at_a_row_side_has_the_plates_length_between_its_jaws(side: PlateSide, is_a_row_side: bool) -> None:
    assert side.is_a_row_side is is_a_row_side


REFERENCE, TURNED = PlateOrientation.at_a_site(turned=False), PlateOrientation.at_a_site(turned=True)


def test_a_plate_picked_through_one_side_and_placed_through_the_opposite_one_lands_turned() -> None:
    held = REFERENCE.picked_through(COLUMN_1)
    assert held == PlateOrientation.in_a_gripper(COLUMN_1)
    assert held.placed_through(COLUMN_LAST) == TURNED
    assert held.placed_through(COLUMN_1) == REFERENCE


def test_a_turned_plate_picked_and_placed_through_opposite_sides_lands_the_reference_way() -> None:
    assert TURNED.picked_through(COLUMN_1).placed_through(COLUMN_LAST) == REFERENCE


def test_a_held_plate_says_whether_a_teachpoint_can_set_it_down() -> None:
    held = REFERENCE.picked_through(COLUMN_1)
    assert held.can_be_placed_through(COLUMN_LAST)
    assert not held.can_be_placed_through(ROW_A)
    with pytest.raises(CannotPlaceAcrossAxes):
        held.placed_through(ROW_A)


def test_a_plate_is_never_both_turned_at_a_site_and_held_by_a_side() -> None:
    with pytest.raises(ValueError, match="never both"):
        PlateOrientation(turned=True, held_by=COLUMN_1)


def test_a_seated_plate_cannot_be_placed_and_a_held_plate_cannot_be_picked() -> None:
    with pytest.raises(ValueError, match="not in a gripper"):
        REFERENCE.placed_through(COLUMN_1)
    with pytest.raises(ValueError, match="already in a gripper"):
        PlateOrientation.in_a_gripper(COLUMN_1).picked_through(COLUMN_1)


@pytest.mark.parametrize(
    ("orientation", "text"),
    [(REFERENCE, "REFERENCE"), (TURNED, "TURNED"), (PlateOrientation.in_a_gripper(ROW_LAST), "ROW_LAST")],
)
def test_an_orientation_is_recorded_as_one_word_and_read_back(orientation: PlateOrientation, text: str) -> None:
    assert orientation.as_text() == text
    assert PlateOrientation.from_text(text) == orientation


def test_a_word_that_is_no_orientation_is_refused() -> None:
    with pytest.raises(ValueError):
        PlateOrientation.from_text("NW")


def test_a_mover_with_no_teachpoints_keeps_which_way_a_plate_sits() -> None:
    """A deck gripper or a stacker says nothing about sides: the plate comes down as it went up."""
    assert REFERENCE.as_held().as_seated() == REFERENCE
    assert TURNED.as_held().as_seated() == TURNED


def test_a_plate_held_by_a_long_side_with_nothing_said_about_its_place_sits_the_reference_way() -> None:
    assert PlateOrientation.in_a_gripper(ROW_A).as_seated() == REFERENCE


def test_an_orientation_already_right_for_where_the_plate_is_does_not_change() -> None:
    held = PlateOrientation.in_a_gripper(ROW_LAST)
    assert held.as_held() is held
    assert TURNED.as_seated() is TURNED
