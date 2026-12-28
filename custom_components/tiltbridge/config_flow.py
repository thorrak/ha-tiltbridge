"""Config flow for TiltBridge."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from yarl import URL

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .api import (
    BridgeInfo,
    TiltBridgeClient,
    TiltBridgeError,
    TiltBridgeUnsupportedError,
)
from .const import DEFAULT_NAME, DEFAULT_PORT, DOMAIN


def _parse_address(address: str) -> dict[str, Any] | None:
    """Split a host name, IP address or URL into config entry data."""
    address = address.strip()
    try:
        url = URL(address if "://" in address else f"http://{address}")
        host, port = url.host, url.port
    except ValueError:
        return None
    if not host or url.scheme != "http":
        return None
    return {CONF_HOST: host, CONF_PORT: port or DEFAULT_PORT}


def _name_from_host(host: str) -> str:
    """Name a TiltBridge after its mDNS ID, if it has been given one."""
    name, _, domain = host.rstrip(".").partition(".")
    if domain != "local" or name.lower() == DOMAIN:
        return DEFAULT_NAME
    return name


class TiltBridgeConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for TiltBridge."""

    VERSION = 1

    _data: dict[str, Any]
    _name: str

    async def _async_identify(
        self, data: dict[str, Any]
    ) -> tuple[BridgeInfo | None, str | None]:
        """Contact a TiltBridge, returning its details or an error key."""
        client = TiltBridgeClient(
            async_get_clientsession(self.hass), data[CONF_HOST], data[CONF_PORT]
        )
        try:
            info = await client.get_info()
            await client.get_tilts()
        except TiltBridgeUnsupportedError:
            return None, "unsupported"
        except TiltBridgeError:
            return None, "cannot_connect"
        return info, None

    async def _async_try_address(
        self, address: str
    ) -> tuple[dict[str, Any], BridgeInfo | None, dict[str, str]]:
        """Check an address that the user typed."""
        if (data := _parse_address(address)) is None:
            return {}, None, {CONF_HOST: "invalid_host"}
        info, error = await self._async_identify(data)
        return data, info, {"base": error} if error else {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Set up a TiltBridge by its address."""
        errors: dict[str, str] = {}
        if user_input is not None:
            data, info, errors = await self._async_try_address(user_input[CONF_HOST])
            if info:
                await self.async_set_unique_id(info.guid, raise_on_progress=False)
                self._abort_if_unique_id_configured(updates=data)
                return self.async_create_entry(
                    title=_name_from_host(data[CONF_HOST]), data=data
                )

        return self._show_address_form(
            "user", (user_input or {}).get(CONF_HOST, "tiltbridge.local"), errors
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the address, or switch to a replacement TiltBridge."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            data, info, errors = await self._async_try_address(user_input[CONF_HOST])
            if info:
                await self.async_set_unique_id(info.guid, raise_on_progress=False)
                if info.guid != entry.unique_id:
                    self._abort_if_unique_id_configured()
                return self.async_update_reload_and_abort(
                    entry, unique_id=info.guid, data_updates=data
                )

        if user_input is not None:
            address = user_input[CONF_HOST]
        else:
            address = entry.data[CONF_HOST]
            if entry.data[CONF_PORT] != DEFAULT_PORT:
                address = f"{address}:{entry.data[CONF_PORT]}"
        return self._show_address_form("reconfigure", address, errors)

    def _show_address_form(
        self, step_id: str, address: str, errors: dict[str, str]
    ) -> ConfigFlowResult:
        """Ask for an address."""
        return self.async_show_form(
            step_id=step_id,
            data_schema=vol.Schema({vol.Required(CONF_HOST, default=address): str}),
            errors=errors,
        )

    async def async_step_zeroconf(
        self, discovery_info: ZeroconfServiceInfo
    ) -> ConfigFlowResult:
        """Handle a TiltBridge found on the network."""
        self._data = {
            CONF_HOST: discovery_info.host,
            CONF_PORT: discovery_info.port or DEFAULT_PORT,
        }
        # Firmware too old to have a GUID here can't be used with this integration
        if not (guid := discovery_info.properties.get("guid")):
            return self.async_abort(reason="unsupported")

        await self.async_set_unique_id(guid)
        self._abort_if_unique_id_configured(updates=self._data)

        _, error = await self._async_identify(self._data)
        if error:
            return self.async_abort(reason=error)

        self._name = _name_from_host(discovery_info.hostname)
        self.context["title_placeholders"] = {"name": self._name}
        return await self.async_step_zeroconf_confirm()

    async def async_step_zeroconf_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask before adding a discovered TiltBridge."""
        if user_input is not None:
            # It may have been added by address, or as a replacement, in the meantime
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title=self._name, data=self._data)

        self._set_confirm_only()
        return self.async_show_form(
            step_id="zeroconf_confirm",
            description_placeholders={
                "name": self._name,
                "host": self._data[CONF_HOST],
            },
        )
