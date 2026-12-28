"""Fixtures for the TiltBridge tests."""

from copy import deepcopy

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.tiltbridge.const import DOMAIN

HOST = "192.168.1.50"
GUID = "a1b2c3d40000e5f6"

VERSION = {
    "version": "2.0.0",
    "branch": "next",
    "build": "0da7f81",
    "hardware": "Small TFT",
    "guid": GUID,
}
GREEN = {
    "color": "Green",
    "temp": "68.0",
    "tempUnit": "F",
    "id": "Green_a1b2c3d4e5f6",
    "uncalibratedGravity": "1.0480",
    "calibratedGravity": "1.0500",
    "latestGravity": "1.0480",
    "weeks_on_battery": 0,
    "sends_battery": False,
    "high_resolution": False,
    "fwVersion": 0,
    "rssi": -60,
    "mac": "a1:b2:c3:d4:e5:f6",
    "lastReceived": 3,
    "gsheets_name": "",
    "gsheets_link": "",
}
PRO = GREEN | {
    "color": "Purple",
    "temp": "67.5",
    "id": "Purple_0102030405ff",
    "mac": "01:02:03:04:05:ff",
    "calibratedGravity": "1.0123",
    "high_resolution": True,
    "sends_battery": True,
    "weeks_on_battery": 12,
}


class FakeBridge:
    """A TiltBridge whose responses tests can change."""

    def __init__(self, mocker: AiohttpClientMocker) -> None:
        """Initialize."""
        self._mocker = mocker
        self.version = deepcopy(VERSION)
        self.tilts = [deepcopy(GREEN), deepcopy(PRO)]
        self.apply()

    def apply(self, host: str = HOST, **kwargs) -> None:
        """Serve the current data, or fail as described by kwargs."""
        self._mocker.clear_requests()
        for path, data in (
            ("version", self.version),
            ("json", {"tilts": self.tilts, "gravityUnit": "SG"}),
        ):
            self._mocker.get(f"http://{host}/api/{path}/", **(kwargs or {"json": data}))


@pytest.fixture(autouse=True)
def _enable_custom_integrations(enable_custom_integrations):
    """Let Home Assistant load the integration."""


@pytest.fixture
def bridge(aioclient_mock: AiohttpClientMocker) -> FakeBridge:
    """Return a fake TiltBridge."""
    return FakeBridge(aioclient_mock)


@pytest.fixture
def entry(hass) -> MockConfigEntry:
    """Return a config entry for the fake TiltBridge."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="TiltBridge",
        unique_id=GUID,
        data={"host": HOST, "port": 80},
    )
    entry.add_to_hass(hass)
    return entry
