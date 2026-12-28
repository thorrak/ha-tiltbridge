# TiltBridge for Home Assistant

A [Home Assistant](https://www.home-assistant.io/) integration that reads your Tilt hydrometers from
[TiltBridge](https://github.com/thorrak/tiltbridge) directly over your local network. No MQTT broker is needed.

## Requirements

- Home Assistant 2025.4 or later
- TiltBridge firmware newer than v2.0.0-beta7

## Installation

### With HACS

1. In HACS, open the menu in the top right and choose **Custom repositories**.
2. Add `https://github.com/thorrak/tiltbridge_home_assistant` with the type **Integration**.
3. Search for TiltBridge, download it, and restart Home Assistant.

### Manually

1. Copy `custom_components/tiltbridge` into the `custom_components` folder of your Home Assistant configuration folder,
   creating `custom_components` if it doesn't exist.
2. Restart Home Assistant.

## Setup

Go to **Settings > Devices & services**. Your TiltBridge should be listed as discovered. If it isn't, choose
**Add integration**, search for TiltBridge, and enter its address.

If TiltBridge is already set up in Home Assistant over MQTT, its Tilts will appear twice. Clear the MQTT broker in the
TiltBridge settings once you are happy with this integration, then delete the old devices from the MQTT integration.

## What you get

Each Tilt is a device, and new ones are added automatically. Readings update every 30 seconds.

| Sensor | Notes |
| --- | --- |
| Gravity | Calibrated and smoothed, in SG |
| Temperature | |
| Time on battery | Only for Tilts that report it |
| Uncalibrated gravity | Disabled by default |
| Signal strength | Disabled by default |

TiltBridge has its own device with a connectivity sensor. A Tilt's sensors become unavailable when TiltBridge can't be
reached, or hasn't heard from that Tilt for five minutes.

## Replacing a TiltBridge

Open the integration's menu, choose **Reconfigure**, and enter the address of the new TiltBridge. Your existing Tilts
and their history are kept.

## Development

    pip install pytest-homeassistant-custom-component ruff
    ruff check . && ruff format --check .
    pytest
