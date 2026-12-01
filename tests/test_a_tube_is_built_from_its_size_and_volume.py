"""One tube or vial is labware. A built-in tube is PyLabRobot's own definition; a user's vial is built from its size and volume."""

import pytest

from cheshire_drivers.labware_interfaces import ITube
from cheshire_drivers.labware_seed import TubeSeedEntry, load_labware_seed
from cheshire_drivers.plr.labware import PLRTubeAdapter, tube_factory
from cheshire_drivers.plr.labware_converter import PLRLabwareConverter

# A 2 mL autosampler vial: 12 mm across, 32 mm tall.
_VIAL = {
    "category": "tube",
    "labware_type": "vial_2mL_12x32",
    "display_name": "2 mL autosampler vial",
    "size_x": 12.0,
    "size_y": 12.0,
    "size_z": 32.0,
    "max_volume": 2000.0,
}


def test_a_vial_needs_only_its_size_and_volume() -> None:
    vial = TubeSeedEntry.model_validate(_VIAL)

    tube = tube_factory(vial)("vial_1")

    assert isinstance(tube, ITube)
    assert tube.name == "vial_1"
    assert (tube.size_x, tube.size_y, tube.size_z) == (12.0, 12.0, 32.0)
    assert tube.max_volume == 2000.0


def test_a_tube_is_one_container_with_no_wells() -> None:
    tube = tube_factory(TubeSeedEntry.model_validate(_VIAL))("vial_1")

    tube.set_volume(750.0)

    assert tube.volume == 750.0
    assert tube.resource_name == "vial_1"
    assert tube.position is None


def test_a_vial_without_a_volume_is_refused() -> None:
    without_volume = {key: value for key, value in _VIAL.items() if key != "max_volume"}

    with pytest.raises(ValueError, match="max_volume"):
        TubeSeedEntry.model_validate(without_volume)


def test_every_built_in_tube_builds_at_its_catalog_size() -> None:
    tubes = [entry for entry in load_labware_seed() if isinstance(entry, TubeSeedEntry)]
    assert tubes

    for entry in tubes:
        tube = tube_factory(entry)("t")
        assert (tube.size_x, tube.size_y, tube.size_z) == (entry.size_x, entry.size_y, entry.size_z)
        assert tube.max_volume == entry.max_volume


def test_a_built_in_tube_is_pylabrobots_own_definition() -> None:
    """PyLabRobot's 5 mL snap-cap tube carries a wall thickness and a height-to-volume table the catalog entry does not."""
    entry = next(
        e for e in load_labware_seed()
        if isinstance(e, TubeSeedEntry) and e.labware_type == "eppendorf_tube_5mL_Vb_snapcap"
    )

    plr_tube = PLRLabwareConverter().to_plr_tube(tube_factory(entry)("t"))

    assert plr_tube.material_z_thickness == 1.2
    assert plr_tube.compute_volume_from_height(47.509) == 5000.0


def test_a_tube_naming_a_pylabrobot_tube_that_does_not_exist_is_refused() -> None:
    entry = TubeSeedEntry.model_validate({**_VIAL, "plr_class_name": "no_such_tube"})

    with pytest.raises(RuntimeError, match="no_such_tube"):
        tube_factory(entry)


def test_a_tube_naming_a_pylabrobot_factory_that_builds_something_else_is_refused_naming_the_entry() -> None:
    entry = TubeSeedEntry.model_validate({**_VIAL, "plr_class_name": "cor_96_wellplate_360uL_Fb"})

    with pytest.raises(TypeError, match=r"vial_2mL_12x32.*cor_96_wellplate_360uL_Fb.*Plate"):
        tube_factory(entry)("t")


def test_the_tube_names_are_on_the_package_import_surface_beside_the_trough_names() -> None:
    import cheshire_drivers
    from cheshire_drivers import plr

    assert cheshire_drivers.ITube is ITube
    assert plr.PLRTubeAdapter is PLRTubeAdapter
    assert plr.tube_factory is tube_factory
