"""Driver classes a user's own installed package registers, so a setup file can name one.

A package registers each class under a name in the `cheshire_drivers.custom_drivers` entry point group. A setup
names that name, never a module path, so a server cannot make a lab PC import code its owner did not install.
"""

import inspect
from importlib.metadata import EntryPoint, entry_points

from cheshire_drivers.interfaces import BaseDriver, ITransporterDriver

ENTRY_POINT_GROUP = "cheshire_drivers.custom_drivers"


class CustomDriverNotInstalledError(ValueError):
    """No package installed on this computer registers the name. The computer that runs the device may have it."""


def _registered() -> dict[str, list[EntryPoint]]:
    by_name: dict[str, list[EntryPoint]] = {}
    for entry in entry_points(group=ENTRY_POINT_GROUP):
        by_name.setdefault(entry.name, []).append(entry)
    return by_name


def custom_driver_class(name: str, is_arm: bool) -> type[BaseDriver] | type[ITransporterDriver]:
    """The driver class registered under `name`: an `ITransporterDriver` for an arm, a `BaseDriver` for anything else."""
    registered = _registered()
    entries = registered.get(name)
    if entries is None:
        raise CustomDriverNotInstalledError(
            f"no installed package registers a driver named {name!r} in the {ENTRY_POINT_GROUP} entry point group "
            f"(registered: {sorted(registered) or 'none'}). Install the package that holds it on the "
            f"computer that runs the device's orca-client."
        )
    if len(entries) > 1:
        targets = sorted(entry.value for entry in entries)
        raise ValueError(f"driver {name!r} is registered by more than one installed package: {', '.join(targets)}")
    entry = entries[0]
    try:
        loaded = entry.load()
    except Exception as failed:
        raise ValueError(f"driver {name!r} is registered as {entry.value}, which does not import: {failed!r}") from failed
    wanted = ITransporterDriver if is_arm else BaseDriver
    if not (isinstance(loaded, type) and issubclass(loaded, wanted)):
        described = loaded.__name__ if isinstance(loaded, type) else repr(loaded)
        raise ValueError(f"driver {name!r} is {described}, which is not a {wanted.__name__} subclass")
    if inspect.isabstract(loaded):
        missing = ", ".join(sorted(loaded.__abstractmethods__))
        raise ValueError(f"driver {name!r} is {loaded.__name__}, which is abstract: it leaves out {missing}")
    return loaded
