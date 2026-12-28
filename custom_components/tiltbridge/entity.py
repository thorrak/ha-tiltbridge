"""Base entities for TiltBridge."""

from __future__ import annotations

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import Tilt
from .const import DOMAIN
from .coordinator import TiltBridgeCoordinator

# IDs are based on the config entry, not the TiltBridge's GUID, so that a
# replacement TiltBridge can take over from the old one and keep its history.


class BridgeEntity(CoordinatorEntity[TiltBridgeCoordinator]):
    """An entity belonging to the TiltBridge itself."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: TiltBridgeCoordinator, key: str) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry_id)})


class TiltEntity(CoordinatorEntity[TiltBridgeCoordinator]):
    """An entity belonging to one Tilt."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: TiltBridgeCoordinator, tilt: Tilt, key: str
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self.tilt = tilt
        entry_id = coordinator.config_entry.entry_id
        device_id = f"{entry_id}_{tilt.id}"
        self._attr_unique_id = f"{device_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_id)},
            name=f"Tilt {tilt.color}",
            manufacturer="Tilt Hydrometer",
            model="Tilt Pro" if tilt.is_pro else "Tilt",
            serial_number=tilt.mac,
        )
        # Home Assistant is replacing via_device with via_device_id
        if "via_device_id" in DeviceInfo.__annotations__:
            self._attr_device_info["via_device_id"] = coordinator.bridge_device_id
        else:
            self._attr_device_info["via_device"] = (DOMAIN, entry_id)

    @callback
    def _handle_coordinator_update(self) -> None:
        """Take the latest readings, keeping the old ones if the Tilt is missing."""
        self.tilt = self.coordinator.data.get(self.tilt.id, self.tilt)
        super()._handle_coordinator_update()

    @property
    def available(self) -> bool:
        """TiltBridge drops a Tilt it hasn't heard from in five minutes."""
        return super().available and self.tilt.id in self.coordinator.data
