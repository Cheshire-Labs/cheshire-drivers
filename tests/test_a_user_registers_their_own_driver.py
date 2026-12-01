"""A user writes a driver, registers it from their own package, and names it in the device's setup file."""

from pathlib import Path

import pytest
from pydantic import JsonValue, ValidationError

from cheshire_drivers.command_executor import CommandExecutor
from cheshire_drivers.command_executor.advertise import connect_info
from cheshire_drivers.command_executor.device_registry import DeviceDrivers, DeviceRegistry
from cheshire_drivers.command_table import COMMANDS
from cheshire_drivers.custom_drivers import CustomDriverNotInstalledError, custom_driver_class
from cheshire_drivers.device_setup import DeviceSetup
from cheshire_drivers.driver_lookup import (
    DriverRequest,
    build_check_run_simulator,
    build_real_driver,
    build_sim_driver,
    check_device_setup,
    check_run_simulator_interfaces,
    driver_interfaces,
    names_a_custom_driver,
    real_driver_class,
    sim_driver_class,
)
from cheshire_drivers.gateway_protocol import AssignedDevice, CommandMessage
from cheshire_drivers.interfaces import BaseDriver
from cheshire_drivers.sims import SimShakerDriver, SimTransporterDriver
from cheshire_drivers.stand_in_driver import StandInDriver

_USER_PACKAGE = '''
from pydantic import BaseModel

from cheshire_drivers.interfaces import BaseDriver
from cheshire_drivers.sims import SimShakerDriver, SimTransporterDriver
from cheshire_drivers.stand_in_driver import StandInDriver


class Reading(BaseModel):
    celsius: float


class _Heater(BaseDriver):
    def __init__(self) -> None:
        self._ready = False
        self.target: float | None = None

    @property
    def is_initialized(self) -> bool:
        return self._ready

    async def initialize(self) -> None:
        self._ready = True

    async def open(self) -> None:
        return None

    async def close(self) -> None:
        return None

    async def heat(self, celsius: float) -> None:
        self.target = celsius

    async def temperature(self) -> Reading:
        return Reading(celsius=22.0 if self.target is None else self.target)


class HeaterDriver(_Heater):
    def __init__(self, host: str, port: int | None = None, name: str = "") -> None:
        super().__init__()
        self.host, self.port, self.name = host, port, name


class SimHeaterDriver(_Heater):
    def __init__(self, name: str) -> None:
        super().__init__()
        self.name = name


class BenchShakerDriver(SimShakerDriver):
    def __init__(self) -> None:
        super().__init__("bench_shaker")


class BenchArmDriver(SimTransporterDriver):
    def __init__(self, host: str) -> None:
        super().__init__("bench_arm")
        self.host = host


class NotADriver:
    pass


class LeftOutCloseDriver(BaseDriver):
    @property
    def is_initialized(self) -> bool:
        return True

    async def initialize(self) -> None:
        return None

    async def open(self) -> None:
        return None


class PlainShakerDriver(_Heater):
    def __init__(self, name: str = "") -> None:
        super().__init__()


class KeywordConnectionHeaterDriver(_Heater):
    def __init__(self, name: str, **connection: str | int) -> None:
        super().__init__()
        self.connection = connection
'''

_ENTRY_POINTS = """
[cheshire_drivers.custom_drivers]
bench_heater = bench_devices:HeaterDriver
bench_heater_sim = bench_devices:SimHeaterDriver
bench_shaker = bench_devices:BenchShakerDriver
bench_arm = bench_devices:BenchArmDriver
not_a_driver = bench_devices:NotADriver
no_such_class = bench_devices:Missing
bench_heater_again = bench_devices:HeaterDriver
left_out_close = bench_devices:LeftOutCloseDriver
plain_shaker = bench_devices:PlainShakerDriver
keyword_heater = bench_devices:KeywordConnectionHeaterDriver
broken_import = broken_devices:Anything
"""

_HEATER: dict[str, JsonValue] = {
    "client": "lab_pc",
    "real": {"type": "custom", "driver": "bench_heater", "connection": {"type": "tcp", "host": "10.0.0.7"}},
    "sim": {"driver": "bench_heater_sim"},
}


@pytest.fixture(autouse=True)
def installed_user_package(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A package installed the way pip installs one: a module and a dist-info folder that lists its entry points."""
    (tmp_path / "bench_devices.py").write_text(_USER_PACKAGE)
    dist_info = tmp_path / "bench_devices-1.0.dist-info"
    dist_info.mkdir()
    (dist_info / "METADATA").write_text("Metadata-Version: 2.1\nName: bench-devices\nVersion: 1.0\n")
    (dist_info / "entry_points.txt").write_text(_ENTRY_POINTS)
    (tmp_path / "broken_devices.py").write_text("Anything = undefined_name\n")
    monkeypatch.syspath_prepend(str(tmp_path))


def _setup(**fields: JsonValue) -> DeviceSetup:
    return DeviceSetup.model_validate(fields)


def _request(name: str, kind: str, setup: DeviceSetup) -> DriverRequest:
    return DriverRequest(name=name, kind=kind, setup=setup)


def test_a_setup_names_a_users_real_driver_and_it_is_built_with_the_connection_and_the_device_name() -> None:
    driver = build_real_driver(_request("heater_1", "heater", _setup(**_HEATER)))

    assert type(driver).__name__ == "HeaterDriver"
    assert driver is not None
    assert (vars(driver)["host"], vars(driver)["port"], vars(driver)["name"]) == ("10.0.0.7", None, "heater_1")


def test_a_setup_names_a_users_simulator_and_it_is_built_with_the_device_name() -> None:
    driver = build_sim_driver(_request("heater_1", "heater", _setup(**_HEATER)))

    assert type(driver).__name__ == "SimHeaterDriver"
    assert vars(driver)["name"] == "heater_1"


def test_a_kind_orca_does_not_ship_loads_once_its_setup_names_a_driver_and_a_simulator() -> None:
    check_device_setup("heater_1", "heater", _setup(**_HEATER))


def test_a_kind_orca_does_not_ship_is_refused_without_a_simulator_and_told_where_to_name_one() -> None:
    setup = _setup(client="lab_pc", real=_HEATER["real"])

    with pytest.raises(ValueError, match=r"heater_1.*no simulator for kind 'heater'.*sim\.driver"):
        check_device_setup("heater_1", "heater", setup)


def test_a_users_driver_for_a_kind_orca_ships_keeps_that_kinds_simulator() -> None:
    setup = _setup(client="lab_pc", real={"type": "custom", "driver": "bench_shaker"})

    check_device_setup("shaker_1", "shaker", setup)
    assert sim_driver_class("shaker", setup) is SimShakerDriver
    assert driver_interfaces("shaker", setup) == frozenset({"IShaker"})


def test_a_users_arm_is_built_for_a_transporter() -> None:
    setup = _setup(client="lab_pc", real={"type": "custom", "driver": "bench_arm", "connection": {"type": "tcp", "host": "10.0.0.8"}})

    check_device_setup("arm_1", "transporter", setup)
    driver = build_real_driver(_request("arm_1", "transporter", setup))

    assert isinstance(driver, SimTransporterDriver) and type(driver).__name__ == "BenchArmDriver"
    assert driver_interfaces("transporter", setup) == frozenset({"ITransporter", "IHomeable"})


def test_a_driver_that_is_not_an_arm_is_refused_for_a_transporter() -> None:
    setup = _setup(client="lab_pc", real={"type": "custom", "driver": "bench_shaker"})

    with pytest.raises(ValueError, match=r"arm_1.*bench_shaker.*ITransporterDriver"):
        check_device_setup("arm_1", "transporter", setup)


def test_an_arm_driver_is_refused_for_a_device_that_is_not_an_arm() -> None:
    setup = _setup(client="lab_pc", real={"type": "custom", "driver": "bench_arm", "connection": {"type": "tcp", "host": "10.0.0.8"}})

    with pytest.raises(ValueError, match=r"heater_1.*bench_arm.*BaseDriver"):
        check_device_setup("heater_1", "heater", setup)


def test_a_name_this_computer_has_no_package_for_loads_because_the_devices_own_computer_may_have_it() -> None:
    setup = _setup(client="lab_pc", real={"type": "custom", "driver": "on_the_lab_pc"}, sim={"driver": "on_the_lab_pc_sim"})

    check_device_setup("heater_1", "heater", setup)


def test_building_a_driver_no_installed_package_registers_is_refused_listing_the_names_that_are() -> None:
    setup = _setup(client="lab_pc", real={"type": "custom", "driver": "bench_heatre"}, sim={"driver": "bench_heater_sim"})

    with pytest.raises(CustomDriverNotInstalledError, match=r"(?s)bench_heatre.*cheshire_drivers\.custom_drivers.*bench_heater"):
        build_real_driver(_request("heater_1", "heater", setup))


def test_building_a_simulator_no_installed_package_registers_is_refused_naming_the_device() -> None:
    setup = _setup(client="lab_pc", sim={"driver": "on_the_lab_pc_sim"})

    with pytest.raises(CustomDriverNotInstalledError, match=r"heater_1.*on_the_lab_pc_sim"):
        build_sim_driver(_request("heater_1", "heater", setup))


def test_a_check_run_stands_in_for_a_simulator_this_computer_does_not_have() -> None:
    setup = _setup(client="lab_pc", sim={"driver": "on_the_lab_pc_sim"})

    simulator = build_check_run_simulator(_request("heater_1", "heater", setup))

    assert isinstance(simulator, StandInDriver)
    assert check_run_simulator_interfaces("heater", setup) == StandInDriver.interfaces


def test_a_check_run_uses_the_users_simulator_when_this_computer_has_it() -> None:
    setup = _setup(**_HEATER)

    assert type(build_check_run_simulator(_request("heater_1", "heater", setup))).__name__ == "SimHeaterDriver"
    assert check_run_simulator_interfaces("heater", setup) == frozenset({"IDevice"})


@pytest.mark.asyncio
async def test_the_stand_in_accepts_any_command_and_answers_nothing() -> None:
    device = AssignedDevice(name="heater_1", kind="heater", setup=_setup(client="lab_pc", sim={"driver": "on_the_lab_pc_sim"}))
    stand_in = build_check_run_simulator(DriverRequest.for_device(device))
    registry = DeviceRegistry({"CHECK_RUN": "SIM"})

    async def build(assigned: AssignedDevice) -> DeviceDrivers:
        return DeviceDrivers(live=None, sim=stand_in)

    assert await registry.apply([device], build) == {}
    executor = CommandExecutor(registry)

    brought_up = await executor.execute(
        CommandMessage(command_id="c1", device_name="heater_1", command="initialize", params={}, effective_mode="CHECK_RUN"),
    )
    heated = await executor.execute(
        CommandMessage(command_id="c2", device_name="heater_1", command="heat", params={"celsius": 40.0}, effective_mode="CHECK_RUN"),
    )

    assert brought_up.success and heated.success
    assert heated.result == {}


def test_a_registered_class_that_is_not_a_driver_is_refused() -> None:
    setup = _setup(client="lab_pc", real={"type": "custom", "driver": "not_a_driver"}, sim={"driver": "bench_heater_sim"})

    with pytest.raises(ValueError, match=r"heater_1.*not_a_driver.*NotADriver.*BaseDriver"):
        check_device_setup("heater_1", "heater", setup)


def test_a_registered_name_whose_class_does_not_import_is_refused_naming_it() -> None:
    setup = _setup(client="lab_pc", real={"type": "custom", "driver": "no_such_class"}, sim={"driver": "bench_heater_sim"})

    with pytest.raises(ValueError, match=r"heater_1.*no_such_class.*bench_devices:Missing"):
        check_device_setup("heater_1", "heater", setup)


def test_a_connection_field_a_users_driver_does_not_take_is_refused_naming_the_field() -> None:
    real: dict[str, JsonValue] = {"type": "custom", "driver": "bench_heater", "connection": {"type": "usb", "serial_number": "A1"}}
    setup = _setup(client="lab_pc", real=real, sim={"driver": "bench_heater_sim"})

    with pytest.raises(ValueError, match=r"heater_1.*bench_heater.*does not take.*serial_number"):
        check_device_setup("heater_1", "heater", setup)


def test_a_connection_value_a_users_driver_needs_is_refused_when_left_out() -> None:
    setup = _setup(client="lab_pc", real={"type": "custom", "driver": "bench_heater"}, sim={"driver": "bench_heater_sim"})

    with pytest.raises(ValueError, match=r"heater_1.*bench_heater.*host"):
        check_device_setup("heater_1", "heater", setup)


def test_a_user_driver_setup_must_name_the_driver() -> None:
    with pytest.raises(ValidationError, match="'custom' driver needs a driver"):
        _setup(client="lab_pc", real={"type": "custom"})


@pytest.mark.parametrize(
    "real",
    [{"type": "plr", "backend": "STAR", "driver": "bench_heater"}, {"type": "custom", "driver": "bench_heater", "backend": "STAR"}],
)
def test_a_setup_names_a_shipped_backend_or_a_users_driver_and_never_both(real: dict[str, JsonValue]) -> None:
    with pytest.raises(ValidationError, match="driver does not read"):
        _setup(client="lab_pc", real=real)


@pytest.mark.parametrize(
    "sim",
    [
        {"driver": "bench_heater_sim", "use_vendor_sim": True, "simulator_config": "flex.json"},
        {"driver": "bench_heater_sim", "channels": 8},
    ],
)
def test_a_users_simulator_takes_no_setting_of_a_shipped_simulator(sim: dict[str, JsonValue]) -> None:
    with pytest.raises(ValidationError, match="a user's simulator does not read"):
        _setup(client="lab_pc", sim=sim)


def test_faults_on_a_users_simulator_are_refused_because_it_cannot_inject_them() -> None:
    sim: dict[str, JsonValue] = {"driver": "bench_heater_sim", "faults": [{"kind": "raise", "method": "heat"}]}

    with pytest.raises(ValueError, match=r"heater_1.*faults"):
        check_device_setup("heater_1", "heater", _setup(client="lab_pc", real=_HEATER["real"], sim=sim))


def test_the_server_reads_a_users_driver_class_without_building_it() -> None:
    setup = _setup(**_HEATER)

    assert setup.real is not None
    assert real_driver_class("heater", setup.real).__name__ == "HeaterDriver"
    assert sim_driver_class("heater", setup).__name__ == "SimHeaterDriver"


def test_only_a_setup_that_names_a_users_driver_or_simulator_says_so() -> None:
    assert names_a_custom_driver(_setup(**_HEATER))
    assert names_a_custom_driver(_setup(sim={"driver": "bench_heater_sim"}))
    assert not names_a_custom_driver(DeviceSetup())
    assert not names_a_custom_driver(_setup(client="lab_pc", real={"type": "human"}))


def test_a_driver_that_declares_no_interface_has_the_commands_every_device_has() -> None:
    setup = _setup(**_HEATER)

    assert driver_interfaces("heater", setup) == frozenset({"IDevice"})
    assert COMMANDS.find({"IDevice"}, "initialize") is not None
    assert COMMANDS.find({"IDevice"}, "is_initialized") is not None
    assert COMMANDS.find({"IDevice"}, "heat") is None


def test_the_server_is_told_a_users_own_commands_so_it_lets_them_through() -> None:
    driver = build_sim_driver(_request("heater_1", "heater", _setup(**_HEATER)))
    assert isinstance(driver, BaseDriver)

    told = connect_info("heater_1", "heater", driver)

    assert told.type == "heater"
    assert told.interfaces == frozenset({"IDevice"})
    assert {"heat", "temperature"} <= told.capabilities
    assert "initialize" not in told.capabilities


@pytest.mark.asyncio
async def test_a_users_own_commands_run_on_the_simulator_in_sim_and_on_the_real_driver_in_live() -> None:
    device = AssignedDevice(name="heater_1", kind="heater", setup=_setup(**_HEATER))
    request = DriverRequest.for_device(device)
    live, sim = build_real_driver(request), build_sim_driver(request)
    registry = DeviceRegistry()

    async def build(assigned: AssignedDevice) -> DeviceDrivers:
        return DeviceDrivers(live=live, sim=sim)

    assert await registry.apply([device], build) == {}
    assert [info.name for info in registry.connect_info_list()] == ["heater_1"]
    executor = CommandExecutor(registry)

    heated = await executor.execute(
        CommandMessage(command_id="c1", device_name="heater_1", command="heat", params={"celsius": 40.0}, effective_mode="SIM"),
    )
    read = await executor.execute(
        CommandMessage(command_id="c2", device_name="heater_1", command="temperature", params={}, effective_mode="SIM"),
    )

    assert heated.success and read.success
    assert read.result == {"celsius": 40.0}
    assert live is not None
    assert vars(sim)["target"] == 40.0 and vars(live)["target"] is None

    await executor.execute(
        CommandMessage(command_id="c3", device_name="heater_1", command="heat", params={"celsius": 55.0}, effective_mode="LIVE"),
    )

    assert vars(live)["target"] == 55.0 and vars(sim)["target"] == 40.0


def test_a_simulator_registered_under_the_real_drivers_name_is_refused_at_validation() -> None:
    with pytest.raises(ValidationError, match=r"bench_heater.*real"):
        _setup(client="lab_pc", real=_HEATER["real"], sim={"driver": "bench_heater"})


def test_a_simulator_that_is_the_real_drivers_class_under_another_name_is_refused_on_load() -> None:
    setup = _setup(client="lab_pc", real=_HEATER["real"], sim={"driver": "bench_heater_again"})

    with pytest.raises(ValueError, match=r"heater_1.*bench_heater_again.*HeaterDriver.*real"):
        check_device_setup("heater_1", "heater", setup)


def test_a_simulator_that_is_the_real_drivers_class_is_not_built() -> None:
    setup = _setup(client="lab_pc", real=_HEATER["real"], sim={"driver": "bench_heater_again"})

    with pytest.raises(ValueError, match=r"heater_1.*bench_heater_again.*HeaterDriver.*real"):
        build_sim_driver(_request("heater_1", "heater", setup))


def test_a_real_driver_and_simulator_with_different_interfaces_are_refused_naming_both_sets() -> None:
    setup = _setup(client="lab_pc", real={"type": "custom", "driver": "plain_shaker"})

    with pytest.raises(ValueError, match=r"shaker_1.*plain_shaker.*IDevice.*SimShakerDriver.*IShaker"):
        check_device_setup("shaker_1", "shaker", setup)


def test_a_driver_class_with_abstract_methods_left_out_is_refused_naming_them() -> None:
    with pytest.raises(ValueError, match=r"left_out_close.*abstract.*close"):
        custom_driver_class("left_out_close", is_arm=False)


def test_a_registered_package_that_fails_to_import_for_any_reason_is_refused_naming_the_driver() -> None:
    setup = _setup(client="lab_pc", real={"type": "custom", "driver": "broken_import"}, sim={"driver": "bench_heater_sim"})

    with pytest.raises(ValueError, match=r"heater_1.*broken_import.*broken_devices:Anything.*undefined_name"):
        check_device_setup("heater_1", "heater", setup)


def test_two_installed_packages_registering_one_name_are_refused_listing_both_targets(tmp_path: Path) -> None:
    other = tmp_path / "other_devices-1.0.dist-info"
    other.mkdir()
    (other / "METADATA").write_text("Metadata-Version: 2.1\nName: other-devices\nVersion: 1.0\n")
    (other / "entry_points.txt").write_text("[cheshire_drivers.custom_drivers]\nbench_heater = other_devices:HeaterDriver\n")

    with pytest.raises(ValueError, match=r"bench_heater.*bench_devices:HeaterDriver.*other_devices:HeaterDriver"):
        custom_driver_class("bench_heater", is_arm=False)


@pytest.mark.parametrize("section", ["real", "sim"])
def test_an_empty_driver_name_is_refused(section: str) -> None:
    fields: dict[str, JsonValue] = {"type": "custom", "driver": ""} if section == "real" else {"driver": ""}

    with pytest.raises(ValidationError, match="driver"):
        _setup(client="lab_pc", **{section: fields})


def test_a_driver_whose_constructor_takes_keyword_connection_fields_accepts_any_connection_field() -> None:
    real: dict[str, JsonValue] = {
        "type": "custom", "driver": "keyword_heater", "connection": {"type": "tcp", "host": "10.0.0.7"},
    }
    setup = _setup(client="lab_pc", real=real, sim={"driver": "bench_heater_sim"})

    check_device_setup("heater_1", "heater", setup)
