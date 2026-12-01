"""The driver a check run uses for a device whose simulator this computer does not have."""

from collections.abc import Awaitable, Callable
from typing import ClassVar

from pydantic import JsonValue

from cheshire_drivers.interfaces import BaseDriver

STAND_IN_INTERFACE = "IStandIn"


class StandInDriver(BaseDriver):
    """Accepts any command, does nothing and answers nothing. It advertises `IStandIn` so a server lets every command through."""

    interfaces: ClassVar[frozenset[str]] = frozenset({"IDevice", STAND_IN_INTERFACE})

    def __init__(self, name: str) -> None:
        self.name = name
        self._is_initialized = False

    @property
    def is_initialized(self) -> bool:
        return self._is_initialized

    async def initialize(self) -> None:
        self._is_initialized = True

    async def open(self) -> None:
        return None

    async def close(self) -> None:
        return None

    def __getattr__(self, command: str) -> Callable[..., Awaitable[None]]:
        if command.startswith("_"):
            raise AttributeError(command)

        async def accept(**params: JsonValue) -> None:
            return None

        return accept
