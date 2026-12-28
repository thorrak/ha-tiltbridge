"""Sensors for the Tilts seen by a TiltBridge."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import Tilt
from .coordinator import TiltBridgeConfigEntry, TiltBridgeCoordinator
from .entity import TiltEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class TiltSensorDescription(SensorEntityDescription):
    """Describes a Tilt sensor."""

    value_fn: Callable[[Tilt], float | int | None]
    supported_fn: Callable[[Tilt], bool] = lambda tilt: True


SENSORS = (
    # TiltBridge always reports SG here, even when set to display Plato or Brix
    TiltSensorDescription(
        key="gravity",
        translation_key="gravity",
        native_unit_of_measurement="SG",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=3,
        value_fn=lambda tilt: tilt.gravity,
    ),
    TiltSensorDescription(
        key="temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda tilt: tilt.temperature,
    ),
    TiltSensorDescription(
        key="uncalibrated_gravity",
        translation_key="uncalibrated_gravity",
        native_unit_of_measurement="SG",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=3,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda tilt: tilt.uncalibrated_gravity,
    ),
    TiltSensorDescription(
        key="weeks_on_battery",
        translation_key="weeks_on_battery",
        native_unit_of_measurement=UnitOfTime.WEEKS,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda tilt: tilt.weeks_on_battery,
        supported_fn=lambda tilt: tilt.weeks_on_battery is not None,
    ),
    TiltSensorDescription(
        key="signal_strength",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda tilt: tilt.rssi,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TiltBridgeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up sensors for each Tilt, including any that appear later."""
    coordinator = entry.runtime_data
    added = coordinator.added_sensors

    @callback
    def add_new_sensors() -> None:
        # Checked per sensor because a Tilt can start reporting its battery later on
        new = [
            (tilt, description)
            for tilt in coordinator.data.values()
            for description in SENSORS
            if (tilt.id, description.key) not in added
            and description.supported_fn(tilt)
        ]
        added.update((tilt.id, description.key) for tilt, description in new)
        async_add_entities(
            TiltSensor(coordinator, tilt, description) for tilt, description in new
        )

    add_new_sensors()
    entry.async_on_unload(coordinator.async_add_listener(add_new_sensors))


class TiltSensor(TiltEntity, SensorEntity):
    """A reading from a Tilt."""

    entity_description: TiltSensorDescription

    def __init__(
        self,
        coordinator: TiltBridgeCoordinator,
        tilt: Tilt,
        description: TiltSensorDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, tilt, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float | int | None:
        """Return the reading."""
        return self.entity_description.value_fn(self.tilt)

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Return the unit, which for temperature is a TiltBridge setting."""
        if self.device_class is not SensorDeviceClass.TEMPERATURE:
            return super().native_unit_of_measurement
        if self.tilt.is_celsius:
            return UnitOfTemperature.CELSIUS
        return UnitOfTemperature.FAHRENHEIT
