"""Constants for the TiltBridge integration."""

from datetime import timedelta
import logging

DOMAIN = "tiltbridge"
LOGGER = logging.getLogger(__package__)

DEFAULT_NAME = "TiltBridge"
DEFAULT_PORT = 80

# Each poll is one small request, and Tilts broadcast every few seconds
SCAN_INTERVAL = timedelta(seconds=30)
