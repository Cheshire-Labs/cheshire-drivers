from dataclasses import dataclass
from enum import Enum
from typing_extensions import Self


class PlateSide(str, Enum):
    """One of a plate's four sides, named from its A1 well.

    ROW_A and COLUMN_1 meet at A1. ROW_LAST and COLUMN_LAST are the sides opposite them.
    A teachpoint's ``gripper_at`` is the side the gripper is on when a plate sits its site's reference way.
    """

    ROW_A = "ROW_A"
    ROW_LAST = "ROW_LAST"
    COLUMN_1 = "COLUMN_1"
    COLUMN_LAST = "COLUMN_LAST"

    @property
    def opposite(self) -> Self:
        return type(self)(_OPPOSITE[self.value])

    @property
    def is_a_row_side(self) -> bool:
        """Whether a gripper at this side has the plate's length, not its width, between its jaws."""
        return self.value in ("ROW_A", "ROW_LAST")

    def on_the_axis_of(self, other: Self) -> bool:
        """Whether a gripper on this side and one on ``other`` close on the same pair of plate edges."""
        return other in (self, self.opposite)

    def held_when_picked(self, *, turned: bool) -> Self:
        """The plate side a gripper at this side of a site holds, for a plate sitting turned or not."""
        return self.opposite if turned else self

    def lands_turned_through(self, gripper_at: Self) -> bool:
        """Whether a plate held by this side lands turned when placed through a teachpoint with ``gripper_at``."""
        if not self.on_the_axis_of(gripper_at):
            raise CannotPlaceAcrossAxes(self, gripper_at)
        return self is not gripper_at


DEFAULT_GRIPPER_AT = PlateSide.COLUMN_1
"""The gripper side a teachpoint has when it names none."""


class CannotPlaceAcrossAxes(ValueError):
    """A plate held by a long side cannot be set down through a teachpoint that holds a short side, or the reverse."""

    def __init__(self, held_by: PlateSide, gripper_at: PlateSide) -> None:
        super().__init__(
            f"a plate held by its {held_by.value} side cannot be placed through a teachpoint whose gripper is at "
            f"{gripper_at.value}: nothing turns a plate a quarter turn, so it needs a regrip first"
        )
        self.held_by = held_by
        self.gripper_at = gripper_at


@dataclass(frozen=True)
class PlateOrientation:
    """Which way round a plate is: at a site, turned or not; in a gripper, the plate side the gripper holds.

    ``turned`` is against the site's reference way. ``held_by`` is set only while a gripper holds the plate.
    """

    turned: bool = False
    held_by: PlateSide | None = None

    def __post_init__(self) -> None:
        if self.turned and self.held_by is not None:
            raise ValueError("a plate is turned at a site or held by a side in a gripper, never both")

    @classmethod
    def at_a_site(cls, *, turned: bool) -> Self:
        return cls(turned=turned)

    @classmethod
    def in_a_gripper(cls, held_by: PlateSide) -> Self:
        return cls(held_by=held_by)

    def picked_through(self, gripper_at: PlateSide) -> Self:
        """How the plate is held once it is picked from its site through a teachpoint with ``gripper_at``."""
        if self.held_by is not None:
            raise ValueError("the plate is already in a gripper")
        return type(self).in_a_gripper(gripper_at.held_when_picked(turned=self.turned))

    def placed_through(self, gripper_at: PlateSide) -> Self:
        """How the plate sits once it is placed through a teachpoint with ``gripper_at``.

        Raises CannotPlaceAcrossAxes when the gripper holds the plate on the other axis.
        """
        if self.held_by is None:
            raise ValueError("the plate is not in a gripper")
        return type(self).at_a_site(turned=self.held_by.lands_turned_through(gripper_at))

    def can_be_placed_through(self, gripper_at: PlateSide) -> bool:
        return self.held_by is not None and self.held_by.on_the_axis_of(gripper_at)

    def as_held(self) -> Self:
        """This orientation for a plate now in a gripper that nothing said how it was picked: as if through COLUMN_1."""
        return self if self.held_by is not None else self.picked_through(DEFAULT_GRIPPER_AT)

    def as_seated(self) -> Self:
        """This orientation for a plate now at a site that nothing said how it was placed: as if through COLUMN_1.

        A plate held by a long side has no such placement, so it sits the reference way.
        """
        if self.held_by is None:
            return self
        if self.can_be_placed_through(DEFAULT_GRIPPER_AT):
            return self.placed_through(DEFAULT_GRIPPER_AT)
        return type(self)()

    def as_text(self) -> str:
        """One word for a record: REFERENCE, TURNED, or the plate side a gripper holds."""
        if self.held_by is not None:
            return self.held_by.value
        return _TURNED if self.turned else _REFERENCE

    @classmethod
    def from_text(cls, text: str) -> Self:
        if text == _REFERENCE:
            return cls()
        if text == _TURNED:
            return cls(turned=True)
        return cls(held_by=PlateSide(text))

    def described(self) -> str:
        if self.held_by is not None:
            return f"held by its {self.held_by.value} side"
        return "turned" if self.turned else "the reference way"


_REFERENCE = "REFERENCE"
_TURNED = "TURNED"
_OPPOSITE = {"ROW_A": "ROW_LAST", "ROW_LAST": "ROW_A", "COLUMN_1": "COLUMN_LAST", "COLUMN_LAST": "COLUMN_1"}
