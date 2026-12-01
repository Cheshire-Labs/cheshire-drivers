# Cheshire Drivers

Shared driver layer for Cheshire Labs lab automation. This package provides driver interfaces, PyLabRobot (PLR) wrappers, and simulation drivers for lab automation equipment.

## Installation

```bash
pip install -e .
```

**Use a dedicated virtual environment.** This installs a pinned commit of
[our PyLabRobot fork](https://github.com/Cheshire-Labs/pylabrobot) under the
name `pylabrobot`, so it replaces an upstream PyLabRobot in the same
environment, and a later `pip install pylabrobot` breaks the Opentrons Flex
imports here. The fork carries the Flex backend, which upstream does not have.

## Usage

```python
from cheshire_drivers import (
    # Interfaces
    BaseDriver,
    IShakerDriver,
    ISealerDriver,
    ICentrifugeDriver,
    ITransporterDriver,
    IReaderDriver,
    IDelidderDriver,
    IStorageDriver,
    IPlateWasherDriver,
    ILiquidHandlerDriver,

    # PLR Wrappers
    PLRShakerBackendWrapper,
    PLRSealerBackendWrapper,
    PLRCentrifugeBackendWrapper,
    PLRTransporterBackendWrapper,

    # Simulation Drivers
    SimShakerDriver,
    SimSealerDriver,
    SimCentrifugeDriver,
    SimTransporterDriver,
    SimStorageDriver,
    SimPlateWasherDriver,
    SimLiquidHandlerDriver,
    SimDelidderDriver,
    SimReaderDriver,

    # Teachpoints
    Teachpoint,
    CartesianCoordinates,
    JointCoordinates,
    TeachpointsRegistry,
    AccessConfig,

    # Specialized Drivers
    VenusProtocolDriver,
    SimulationVenusProtocolDriver,
)
```

## Components

### Interfaces

Abstract base classes defining the contract for each device type:

| Interface | Description |
|-----------|-------------|
| `BaseDriver` | Base class for all drivers |
| `IShakerDriver` | Shaker devices |
| `ISealerDriver` | Plate sealers |
| `ICentrifugeDriver` | Centrifuges |
| `ITransporterDriver` | Robotic arms/transporters |
| `IReaderDriver` | Plate readers |
| `IDelidderDriver` | Delidding devices |
| `IStorageDriver` | Storage devices |
| `IPlateWasherDriver` | Plate washers |
| `ILiquidHandlerDriver` | Liquid handlers |

### PLR Wrappers

Adapters that wrap PyLabRobot backends to implement our interfaces:

| Wrapper | PLR Backend Type |
|---------|------------------|
| `PLRShakerBackendWrapper` | `ShakerBackend` |
| `PLRSealerBackendWrapper` | `SealerBackend` |
| `PLRCentrifugeBackendWrapper` | `CentrifugeBackend` |
| `PLRTransporterBackendWrapper` | `PreciseFlex` (imported as `PLRArmBackend`) |

### Simulation Drivers

Mock implementations for testing without hardware:

| Driver | Description |
|--------|-------------|
| `SimShakerDriver` | Simulated shaker |
| `SimSealerDriver` | Simulated sealer |
| `SimCentrifugeDriver` | Simulated centrifuge |
| `SimTransporterDriver` | Simulated robotic arm |
| `SimStorageDriver` | Simulated storage |
| `SimPlateWasherDriver` | Simulated plate washer |
| `SimLiquidHandlerDriver` | Simulated liquid handler |
| `SimDelidderDriver` | Simulated delidder |
| `SimReaderDriver` | Simulated plate reader |

A device with a real driver is simulated by a simulator built for that driver, with the same interfaces: `SimSTARLiquidHandlerDriver`, `SimOT2LiquidHandlerDriver`, `SimFlexLiquidHandlerDriver`, `SimPLRLiquidHandlerDriver`, and a `Chatterbox*` variant of each for a handler that models its deck. Sim, a check run and live accept the same commands.

### Teachpoints

Position management for robotic arms:

| Class | Description |
|-------|-------------|
| `Teachpoint` | Named position with coordinates and access parameters |
| `CartesianCoordinates` | X, Y, Z, yaw, pitch, roll coordinates |
| `JointCoordinates` | Joint-based coordinates |
| `TeachpointsRegistry` | Registry for managing teachpoints |
| `AccessConfig` | Reusable access configuration (vertical/horizontal approach) |

### Specialized Drivers

| Driver | Description |
|--------|-------------|
| `VenusProtocolDriver` | Runs Hamilton Venus protocols |
| `SimulationVenusProtocolDriver` | Simulated Venus driver |
| `NullPlatePadDriver` | Placeholder for locations without active devices |

## Write your own driver

You can run an instrument Orca does not ship. Write a driver class, register it from your own package, and name it in the device's setup file.

1. **Write the driver.** Subclass the interface for your kind of device, such as `IShakerDriver`, or `ITransporterDriver` for an arm. For a kind of device Orca does not ship, subclass `BaseDriver` and add your own `async` methods. Every public `async` method is a command. A command that answers with data returns a pydantic model. `BaseDriver` also makes you implement `is_initialized`, `open` and `close`; a device with no door implements `open` and `close` as no-ops.

   ```python
   from pydantic import BaseModel
   from cheshire_drivers.interfaces import BaseDriver

   class Reading(BaseModel):
       celsius: float

   class HeaterDriver(BaseDriver):
       def __init__(self, host: str, port: int | None = None) -> None: ...
       async def initialize(self) -> None: ...
       @property
       def is_initialized(self) -> bool: ...
       async def open(self) -> None: ...
       async def close(self) -> None: ...
       async def heat(self, celsius: float) -> None: ...
       async def temperature(self) -> Reading: ...
   ```

2. **Write its simulator**, a second class with the same commands that touches no hardware. Its constructor takes the device name. It must implement the same interfaces as the driver, and it must be a different class: a setup that names the driver as its own simulator is refused. A kind Orca ships already has a simulator, so this step is only for a new kind.

3. **Register both classes** in your package's `pyproject.toml`, then install the package on the computer that runs the device's orca-client:

   ```toml
   [project.entry-points."cheshire_drivers.custom_drivers"]
   bench_heater = "my_lab.heater:HeaterDriver"
   bench_heater_sim = "my_lab.heater:SimHeaterDriver"
   ```

   The computer that runs Orca does not need the package. Without it, a check run uses a stand-in for your simulator, which accepts every command and answers nothing.

4. **Name them in the device's setup file**, `devices/<device name>.json` in the package folder:

   ```json
   {
     "client": "lab_pc",
     "real": {"type": "custom", "driver": "bench_heater", "connection": {"type": "tcp", "host": "10.0.0.7"}},
     "sim": {"driver": "bench_heater_sim"}
   }
   ```

The `connection` values are passed to the real driver's constructor by name. A constructor argument called `name` gets the device name. The setup names a registered name, never a module path, so a server cannot make a lab PC import code its owner did not install.

## Hardware status

Run on real hardware (the Opentrons Flex and PreciseFlex PF400 bench, tag `flex-pf400-hardware-proven-2026-09-04`):

- `FlexLiquidHandlerDriver` (Opentrons Flex)
- `PreciseFlexTransporterDriver` (Brooks PreciseFlex PF400)

Never run on real hardware. They are written against the vendor libraries and tested in simulation only:

- `STARLiquidHandlerDriver` (Hamilton STAR)
- `OT2LiquidHandlerDriver` (Opentrons OT-2)
- `VenusProtocolDriver` (Hamilton Venus)
- `A4SSealerDriver` (A4S sealer)
- The PyLabRobot wrappers: `PLRShakerBackendWrapper`, `PLRSealerBackendWrapper`, `PLRCentrifugeBackendWrapper`, `PLRThermocyclerBackendWrapper`, `PLRTransporterBackendWrapper`, `PLRLiquidHandlerWrapper`

## Contributing

See [CONTRIBUTING](./CONTRIBUTING) for how contributions reach this repository.

Contributors must sign the [Cheshire Labs Contributor Agreement](https://cla-assistant.io/Cheshire-Labs/cheshire-drivers), which assigns copyright in the contribution to Cheshire Labs.

## License

Source-available under the [Server Side Public License v1 (SSPL-1.0)](LICENSE)
from 1.0.0 onward. Earlier releases were AGPL-3.0.
[NOTICE](./NOTICE) names the copyright holder.

## Acknowledgments

### PyLabRobot

This project wraps and builds upon [PyLabRobot](https://github.com/PyLabRobot/pylabrobot), an open-source, hardware-agnostic interface for liquid-handling robots and accessories. It installs from our fork rather than from upstream; see Installation above for what that means for your environment.

If you use this software in academic research, please cite PyLabRobot:

```bibtex
@article{wierenga2023pylabrobot,
  title={PyLabRobot: An open-source, hardware-agnostic interface for liquid-handling robots and accessories},
  author={Wierenga, Rick P. and Golas, Stefan M. and Ho, Wilson and Coley, Connor W. and Esvelt, Kevin M.},
  journal={Device},
  volume={1},
  number={4},
  pages={100111},
  year={2023},
  publisher={Elsevier},
  doi={10.1016/j.device.2023.100111}
}
```

## Related Projects

- [Orca](https://github.com/Cheshire-Labs/orca) - Lab automation scheduler using these drivers
