"""Client for TiltBridge's local HTTP API."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import aiohttp
from yarl import URL

REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=10)


class TiltBridgeError(Exception):
    """Base class for TiltBridge errors."""


class TiltBridgeConnectionError(TiltBridgeError):
    """TiltBridge could not be reached, or sent something unreadable."""


class TiltBridgeUnsupportedError(TiltBridgeError):
    """The device answered, but not with the data this integration needs."""


@dataclass(frozen=True, kw_only=True)
class BridgeInfo:
    """Identity and firmware of a TiltBridge."""

    guid: str
    version: str | None
    hardware: str | None


@dataclass(frozen=True, kw_only=True)
class Tilt:
    """The latest readings from one Tilt."""

    id: str
    color: str
    mac: str | None
    is_pro: bool
    gravity: float
    uncalibrated_gravity: float
    temperature: float
    is_celsius: bool
    rssi: int | None
    weeks_on_battery: int | None

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> Tilt:
        """Create a Tilt from an entry in /api/json/."""
        return cls(
            id=data["id"],
            color=data["color"],
            # "Combined" Tilts have no address of their own, so their ID is only a color
            mac=data.get("mac") if data["id"] != data["color"] else None,
            is_pro=bool(data.get("high_resolution")),
            gravity=float(data["calibratedGravity"]),
            uncalibrated_gravity=float(data["uncalibratedGravity"]),
            temperature=float(data["temp"]),
            is_celsius=data["tempUnit"] == "C",
            rssi=data.get("rssi"),
            # Older Tilts don't report this, and TiltBridge sends 0 for them
            weeks_on_battery=(
                data.get("weeks_on_battery") if data.get("sends_battery") else None
            ),
        )


class TiltBridgeClient:
    """Reads data from one TiltBridge."""

    def __init__(self, session: aiohttp.ClientSession, host: str, port: int) -> None:
        """Initialize the client."""
        self._session = session
        self.url = URL.build(scheme="http", host=host, port=port, path="/")

    async def _get(self, path: str) -> dict[str, Any]:
        """Fetch a JSON object."""
        try:
            async with self._session.get(
                self.url.with_path(path), timeout=REQUEST_TIMEOUT
            ) as response:
                if response.status == 404:
                    raise TiltBridgeUnsupportedError(f"{path} was not found")
                response.raise_for_status()
                data = await response.json(content_type=None)
        except (TimeoutError, aiohttp.ClientError, ValueError) as err:
            raise TiltBridgeConnectionError(
                f"Error reading {path}: {err or type(err).__name__}"
            ) from err

        if not isinstance(data, dict):
            raise TiltBridgeUnsupportedError(f"{path} did not return a JSON object")
        return data

    async def get_info(self) -> BridgeInfo:
        """Get the TiltBridge's identity and firmware version."""
        data = await self._get("/api/version/")
        if not (guid := data.get("guid")):
            raise TiltBridgeUnsupportedError("The firmware does not report a GUID")
        return BridgeInfo(
            guid=guid, version=data.get("version"), hardware=data.get("hardware")
        )

    async def get_tilts(self) -> dict[str, Tilt]:
        """Get the Tilts heard within the last few minutes, by ID."""
        data = await self._get("/api/json/")
        try:
            tilts = [Tilt.from_json(tilt) for tilt in data["tilts"]]
        except (KeyError, TypeError, ValueError) as err:
            raise TiltBridgeUnsupportedError(
                f"Unexpected Tilt data: {type(err).__name__} {err}"
            ) from err
        return {tilt.id: tilt for tilt in tilts}
