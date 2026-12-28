"""The TiltBridge integration."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntry

from .const import DOMAIN
from .coordinator import TiltBridgeConfigEntry, TiltBridgeCoordinator

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: TiltBridgeConfigEntry) -> bool:
    """Set up a TiltBridge."""
    coordinator = TiltBridgeCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: TiltBridgeConfigEntry) -> bool:
    """Unload a TiltBridge."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: TiltBridgeConfigEntry, device: DeviceEntry
) -> bool:
    """Allow deleting a Tilt that the TiltBridge can't currently hear."""
    coordinator = entry.runtime_data
    if (DOMAIN, entry.entry_id) in device.identifiers:
        return False
    if any(
        (DOMAIN, f"{entry.entry_id}_{tilt_id}") in device.identifiers
        for tilt_id in coordinator.data
    ):
        return False
    # Forget its sensors, so that they are created again if the Tilt comes back
    coordinator.added_sensors.difference_update(
        {
            (tilt_id, key)
            for tilt_id, key in coordinator.added_sensors
            if (DOMAIN, f"{entry.entry_id}_{tilt_id}") in device.identifiers
        }
    )
    return True
