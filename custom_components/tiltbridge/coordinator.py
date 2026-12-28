"""Data update coordinator for TiltBridge."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import BridgeInfo, Tilt, TiltBridgeClient, TiltBridgeError
from .const import DOMAIN, LOGGER, SCAN_INTERVAL

type TiltBridgeConfigEntry = ConfigEntry[TiltBridgeCoordinator]


class TiltBridgeCoordinator(DataUpdateCoordinator[dict[str, Tilt]]):
    """Polls a TiltBridge for its Tilts."""

    config_entry: TiltBridgeConfigEntry
    info: BridgeInfo
    bridge_device_id: str

    def __init__(self, hass: HomeAssistant, entry: TiltBridgeConfigEntry) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            LOGGER,
            config_entry=entry,
            name=entry.title,
            update_interval=SCAN_INTERVAL,
        )
        self.client = TiltBridgeClient(
            async_get_clientsession(hass), entry.data[CONF_HOST], entry.data[CONF_PORT]
        )
        self.added_sensors: set[tuple[str, str]] = set()  # (Tilt ID, sensor key)
        self._check_identity = True

    async def _async_update_data(self) -> dict[str, Tilt]:
        """Fetch the current Tilts."""
        try:
            # After an outage the address may belong to a different TiltBridge, or
            # the same one may be back with new firmware.
            if self._check_identity:
                await self._async_update_info()
            tilts = await self.client.get_tilts()
        except TiltBridgeError as err:
            self._check_identity = True
            raise UpdateFailed(str(err)) from err
        self._check_identity = False
        return tilts

    async def _async_update_info(self) -> None:
        """Confirm which TiltBridge this is, and update its device."""
        info = await self.client.get_info()
        if info.guid != self.config_entry.unique_id:
            raise UpdateFailed(
                f"{self.client.url.host} is now a different TiltBridge ({info.guid})"
            )
        self.info = info
        # Registered here because Tilts link to it, whichever platform loads first
        device = dr.async_get(self.hass).async_get_or_create(
            config_entry_id=self.config_entry.entry_id,
            identifiers={(DOMAIN, self.config_entry.entry_id)},
            name=self.config_entry.title,
            manufacturer="TiltBridge",
            model=info.hardware,
            sw_version=info.version,
            serial_number=info.guid,
            configuration_url=str(self.client.url),
        )
        self.bridge_device_id = device.id
