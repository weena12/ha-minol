"""Meter reading sensors for the Minol integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import UnitOfEnergy
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .coordinator import MinolConfigEntry, MinolCoordinator
from .models import MeterReading

# Coordinator handles all updates; entities never poll on their own.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MinolConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add one sensor per meter, including meters that appear later."""
    coordinator = entry.runtime_data
    known: set[str] = set()

    @callback
    def _add_new_meters() -> None:
        new = [meter for meter in coordinator.data.meters if meter.serial not in known]
        if not new:
            return
        known.update(meter.serial for meter in new)
        async_add_entities(MinolMeterSensor(coordinator, meter) for meter in new)

    _add_new_meters()
    entry.async_on_unload(coordinator.async_add_listener(_add_new_meters))


class MinolMeterSensor(CoordinatorEntity[MinolCoordinator], SensorEntity):
    """Absolute reading of one heat meter at the end of the latest measured month."""

    _attr_has_entity_name = True
    _attr_translation_key = "meter_reading"
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_suggested_display_precision = 0

    def __init__(self, coordinator: MinolCoordinator, meter: MeterReading) -> None:
        super().__init__(coordinator)
        self._serial = meter.serial
        self._attr_unique_id = meter.serial
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, meter.serial)},
            translation_key="heat_meter",
            translation_placeholders={"room": meter.room or meter.serial},
            manufacturer=MANUFACTURER,
            serial_number=meter.serial,
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def _reading(self) -> MeterReading | None:
        return next(
            (meter for meter in self.coordinator.data.meters if meter.serial == self._serial),
            None,
        )

    @property
    def available(self) -> bool:
        """Keep the monthly value through failed polls; unavailable once the meter is gone."""
        return self._reading is not None

    @property
    def native_value(self) -> float | None:
        """Return the meter reading in kWh."""
        reading = self._reading
        return reading.reading_kwh if reading else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the reading date (last day of the month) and the room."""
        reading = self._reading
        if reading is None:
            return None
        return {"reading_date": reading.reading_date.isoformat(), "room": reading.room}
