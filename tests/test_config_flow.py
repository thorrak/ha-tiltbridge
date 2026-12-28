"""Test the TiltBridge config flow."""

from ipaddress import ip_address

import aiohttp
import pytest

from custom_components.tiltbridge.const import DOMAIN
from homeassistant.config_entries import SOURCE_USER, SOURCE_ZEROCONF
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .conftest import GUID, HOST


def discovery(host=HOST, hostname="tiltbridge.local.", **properties):
    """Return mDNS discovery info."""
    return ZeroconfServiceInfo(
        ip_address=ip_address(host),
        ip_addresses=[ip_address(host)],
        port=80,
        hostname=hostname,
        type="_tiltbridge._tcp.local.",
        name="tiltbridge._tiltbridge._tcp.local.",
        properties=properties,
    )


async def start(hass, source, data=None):
    """Start a flow."""
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": source}, data=data
    )


async def submit(hass, result, **user_input):
    """Submit a form, and let any setup it causes finish."""
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input
    )
    await hass.async_block_till_done()
    return result


@pytest.mark.parametrize("address", [HOST, f"http://{HOST}/", f" {HOST}:80 "])
async def test_user(hass, bridge, address):
    """Test adding a TiltBridge by address."""
    result = await start(hass, SOURCE_USER)
    assert result["type"] is FlowResultType.FORM
    result = await submit(hass, result, host=address)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "TiltBridge"
    assert result["data"] == {"host": HOST, "port": 80}
    assert result["result"].unique_id == GUID


@pytest.mark.parametrize(
    ("failure", "error"),
    [
        ({"exc": aiohttp.ClientConnectionError()}, "cannot_connect"),
        ({"exc": TimeoutError()}, "cannot_connect"),
        ({"status": 500}, "cannot_connect"),
        ({"text": "<html>"}, "cannot_connect"),
        ({"status": 404}, "unsupported"),
        ({"json": []}, "unsupported"),
        ({"json": {"version": "1.0"}}, "unsupported"),
    ],
)
async def test_user_errors(hass, bridge, failure, error):
    """Test that errors are shown, and that the user can try again."""
    bridge.apply(**failure)
    result = await start(hass, SOURCE_USER)
    result = await submit(hass, result, host=HOST)
    assert result["errors"] == {"base": error}
    bridge.apply()
    result = await submit(hass, result, host=HOST)
    assert result["type"] is FlowResultType.CREATE_ENTRY


@pytest.mark.parametrize("address", ["", "http://", "https://tiltbridge", "a:b:c"])
async def test_user_invalid_address(hass, address):
    """Test addresses that can't be used."""
    result = await start(hass, SOURCE_USER)
    result = await submit(hass, result, host=address)
    assert result["errors"] == {"host": "invalid_host"}


async def test_user_already_configured(hass, bridge, entry):
    """Test adding the same TiltBridge twice."""
    result = await start(hass, SOURCE_USER)
    result = await submit(hass, result, host=HOST)
    assert result["reason"] == "already_configured"


@pytest.mark.parametrize(
    ("hostname", "title"),
    [("tiltbridge.local.", "TiltBridge"), ("garage.local.", "garage")],
)
async def test_zeroconf(hass, bridge, hostname, title):
    """Test adding a discovered TiltBridge."""
    result = await start(hass, SOURCE_ZEROCONF, discovery(guid=GUID, hostname=hostname))
    assert result["step_id"] == "zeroconf_confirm"
    result = await submit(hass, result)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == title
    assert result["result"].unique_id == GUID


async def test_zeroconf_updates_address(hass, bridge, entry):
    """Test that a known TiltBridge is followed to its new address."""
    bridge.apply(host="192.168.1.99")
    result = await start(
        hass, SOURCE_ZEROCONF, discovery(host="192.168.1.99", guid=GUID)
    )
    assert result["reason"] == "already_configured"
    assert entry.data["host"] == "192.168.1.99"
    await hass.async_block_till_done()


async def test_zeroconf_unusable(hass, bridge):
    """Test old firmware, and a TiltBridge that can't be reached."""
    result = await start(hass, SOURCE_ZEROCONF, discovery(version="2.0.0"))
    assert result["reason"] == "unsupported"
    bridge.apply(exc=TimeoutError())
    result = await start(hass, SOURCE_ZEROCONF, discovery(guid=GUID))
    assert result["reason"] == "cannot_connect"


async def test_reconfigure_replacement(hass, bridge, entry):
    """Test that a replacement TiltBridge keeps the existing sensors."""
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    before = set(hass.states.async_entity_ids())

    bridge.version["guid"] = "ffffffff00000001"
    bridge.apply(host="192.168.1.99")
    result = await entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"
    result = await submit(hass, result, host="192.168.1.99")
    assert result["reason"] == "reconfigure_successful"
    assert entry.unique_id == "ffffffff00000001"
    assert entry.data["host"] == "192.168.1.99"
    assert set(hass.states.async_entity_ids()) == before
    assert hass.states.get("sensor.tilt_green_gravity").state == "1.05"
