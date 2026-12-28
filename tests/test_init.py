"""Test TiltBridge setup and entities."""

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.tiltbridge import async_remove_config_entry_device
from custom_components.tiltbridge.const import DOMAIN, SCAN_INTERVAL
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util.unit_system import US_CUSTOMARY_SYSTEM

from .conftest import GREEN

GRAVITY = "sensor.tilt_green_gravity"
TEMPERATURE = "sensor.tilt_green_temperature"
CONNECTIVITY = "binary_sensor.tiltbridge_connectivity"


@pytest.fixture
async def poll(hass, freezer: FrozenDateTimeFactory):
    """Return a function that advances to the next poll."""

    async def _poll():
        freezer.tick(SCAN_INTERVAL)
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)

    return _poll


async def setup(hass, entry):
    """Set up the config entry."""
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def get_device(hass, entry, tilt_id=None):
    """Return the device for a Tilt, or for the TiltBridge itself."""
    identifier = (DOMAIN, f"{entry.entry_id}_{tilt_id}" if tilt_id else entry.entry_id)
    return next(
        device
        for device in dr.async_entries_for_config_entry(
            dr.async_get(hass), entry.entry_id
        )
        if identifier in device.identifiers
    )


def state(hass, entity_id):
    """Return an entity's state."""
    return hass.states.get(entity_id).state


async def test_entities(hass, bridge, entry):
    """Test the entities and devices that are created."""
    hass.config.units = US_CUSTOMARY_SYSTEM
    await setup(hass, entry)
    assert state(hass, GRAVITY) == "1.05"
    assert state(hass, TEMPERATURE) == "68.0"
    assert state(hass, "sensor.tilt_purple_gravity") == "1.0123"
    assert state(hass, "sensor.tilt_purple_time_on_battery") == "12"
    assert hass.states.get("sensor.tilt_green_time_on_battery") is None
    assert state(hass, CONNECTIVITY) == "on"

    disabled = {
        e.entity_id
        for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
        if e.disabled
    }
    assert disabled == {
        f"sensor.tilt_{color}_{key}"
        for color in ("green", "purple")
        for key in ("uncalibrated_gravity", "signal_strength")
    }

    hub = get_device(hass, entry)
    assert (hub.sw_version, hub.model) == ("2.0.0", "Small TFT")
    tilt = get_device(hass, entry, GREEN["id"])
    assert tilt.via_device_id == hub.id
    assert tilt.serial_number == GREEN["mac"]

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_temperature_unit_change(hass, bridge, entry, poll):
    """Test switching TiltBridge from Fahrenheit to Celsius."""
    await setup(hass, entry)
    assert float(state(hass, TEMPERATURE)) == pytest.approx(20)
    bridge.tilts[0] |= {"temp": "21.0", "tempUnit": "C"}
    bridge.apply()
    await poll()
    assert float(state(hass, TEMPERATURE)) == pytest.approx(21)


async def test_tilts_come_and_go(hass, bridge, entry, poll):
    """Test starting with no Tilts, and one appearing, leaving and returning."""
    tilts, bridge.tilts = bridge.tilts, []
    bridge.apply()
    await setup(hass, entry)
    assert hass.states.get(GRAVITY) is None

    bridge.tilts = tilts
    bridge.apply()
    await poll()
    assert state(hass, GRAVITY) == "1.05"

    bridge.tilts = tilts[1:]
    bridge.apply()
    await poll()
    assert state(hass, GRAVITY) == STATE_UNAVAILABLE
    assert state(hass, "sensor.tilt_purple_gravity") == "1.0123"
    assert state(hass, CONNECTIVITY) == "on"

    bridge.tilts = tilts
    bridge.apply()
    await poll()
    assert state(hass, GRAVITY) == "1.05"


async def test_battery_reported_later(hass, bridge, entry, poll):
    """Test a Tilt that starts reporting its battery after setup."""
    await setup(hass, entry)
    bridge.tilts[0] |= {"sends_battery": True, "weeks_on_battery": 3}
    bridge.apply()
    await poll()
    assert state(hass, "sensor.tilt_green_time_on_battery") == "3"


async def test_same_color(hass, bridge, entry):
    """Test that Tilts sharing a color stay separate."""
    bridge.tilts[1] = GREEN | {"id": "Green_000000000001", "calibratedGravity": "1.01"}
    bridge.apply()
    await setup(hass, entry)
    assert {state(hass, GRAVITY), state(hass, f"{GRAVITY}_2")} == {"1.05", "1.01"}


async def test_combined(hass, bridge, entry):
    """Test that a combined Tilt doesn't claim TiltBridge's own address."""
    bridge.tilts = [GREEN | {"id": "Green"}]
    bridge.apply()
    await setup(hass, entry)
    assert get_device(hass, entry, "Green").serial_number is None


async def test_outage_and_upgrade(hass, bridge, entry, poll):
    """Test losing the TiltBridge, and it returning with new firmware."""
    await setup(hass, entry)
    bridge.apply(exc=TimeoutError())
    await poll()
    assert state(hass, GRAVITY) == STATE_UNAVAILABLE
    assert state(hass, CONNECTIVITY) == "off"

    bridge.version["version"] = "2.1.0"
    bridge.apply()
    await poll()
    assert state(hass, GRAVITY) == "1.05"
    assert state(hass, CONNECTIVITY) == "on"
    assert get_device(hass, entry).sw_version == "2.1.0"


async def test_address_reused_by_another_bridge(hass, bridge, entry, poll):
    """Test that another TiltBridge's readings are not recorded as this one's."""
    await setup(hass, entry)
    bridge.apply(exc=TimeoutError())
    await poll()
    bridge.version["guid"] = "ffffffff00000001"
    bridge.apply()
    await poll()
    await poll()
    assert state(hass, GRAVITY) == STATE_UNAVAILABLE


@pytest.mark.parametrize(
    "failure", [{"exc": TimeoutError()}, {"json": {"guid": "other"}}, {"status": 404}]
)
async def test_setup_retry(hass, bridge, entry, failure):
    """Test that setup is retried while the TiltBridge can't be used."""
    bridge.apply(**failure)
    await setup(hass, entry)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_bad_tilt_data(hass, bridge, entry, poll):
    """Test a response that is missing readings."""
    await setup(hass, entry)
    del bridge.tilts[0]["calibratedGravity"]
    bridge.apply()
    await poll()
    assert state(hass, CONNECTIVITY) == "off"


async def test_remove_device(hass, bridge, entry, poll):
    """Test that only a missing Tilt can be deleted, and that it can return."""
    await setup(hass, entry)
    hub = get_device(hass, entry)
    tilt = get_device(hass, entry, GREEN["id"])
    assert not await async_remove_config_entry_device(hass, entry, hub)
    assert not await async_remove_config_entry_device(hass, entry, tilt)

    green = bridge.tilts.pop(0)
    bridge.apply()
    await poll()
    assert await async_remove_config_entry_device(hass, entry, tilt)
    dr.async_get(hass).async_remove_device(tilt.id)
    await hass.async_block_till_done()
    assert hass.states.get(GRAVITY) is None

    bridge.tilts.append(green)
    bridge.apply()
    await poll()
    assert state(hass, GRAVITY) == "1.05"
