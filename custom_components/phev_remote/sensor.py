"""Sensors for PHEV Remote."""
from __future__ import annotations

from datetime import datetime, timezone

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import (
    PERCENTAGE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfElectricPotential,
    UnitOfTime,
)
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .entity import PhevEntity


def _last_sync(st):
    if st.date_sync:
        parsed = dt_util.parse_datetime(st.date_sync)
        if parsed is not None:
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    return None


def _last_seen(st):
    return datetime.fromtimestamp(st.last_seen, timezone.utc) if st.last_seen else None


# key, name, getter, device_class, unit, state_class, category, v2_only, always_available
SENSORS = [
    ("battery", "Battery", lambda s: s.battery_percent, SensorDeviceClass.BATTERY, PERCENTAGE,
     SensorStateClass.MEASUREMENT, None, False, False),
    ("charge_time_remaining", "Charge time remaining", lambda s: s.charge_time_remaining,
     SensorDeviceClass.DURATION, UnitOfTime.MINUTES, None, None, False, False),
    ("hvac_mode", "HVAC mode", lambda s: s.hvac_mode, SensorDeviceClass.ENUM, None, None, None, False, False),
    ("hvac_time", "HVAC time remaining", lambda s: s.hvac_time, SensorDeviceClass.DURATION,
     UnitOfTime.MINUTES, None, None, False, False),
    ("firmware", "Firmware version", lambda s: s.firmware_version, None, None, None,
     EntityCategory.DIAGNOSTIC, False, True),
    ("last_sync", "Last sync", _last_sync, SensorDeviceClass.TIMESTAMP, None, None,
     EntityCategory.DIAGNOSTIC, False, True),
    ("last_seen", "Last seen", _last_seen, SensorDeviceClass.TIMESTAMP, None, None,
     EntityCategory.DIAGNOSTIC, False, True),
    ("protocol", "Detected protocol", lambda s: s.protocol, SensorDeviceClass.ENUM, None, None,
     EntityCategory.DIAGNOSTIC, False, True),
    ("battery_12v", "12V battery voltage", lambda s: s.battery_12v_volts, SensorDeviceClass.VOLTAGE,
     UnitOfElectricPotential.VOLT, SensorStateClass.MEASUREMENT, None, True, False),
    ("modem_rssi", "Modem signal", lambda s: s.modem_rssi_dbm, SensorDeviceClass.SIGNAL_STRENGTH,
     SIGNAL_STRENGTH_DECIBELS_MILLIWATT, SensorStateClass.MEASUREMENT, EntityCategory.DIAGNOSTIC, True, False),
    ("modem_rat", "Modem RAT", lambda s: s.modem_rat, None, None, None, EntityCategory.DIAGNOSTIC, True, False),
]

ENUM_OPTIONS = {"hvac_mode": ["off", "cool", "heat", "defrost"], "protocol": ["v1", "v2"]}


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(PhevSensor(coordinator, *spec) for spec in SENSORS)


class PhevSensor(PhevEntity, SensorEntity):
    def __init__(self, coordinator, key, name, getter, device_class, unit, state_class,
                 category, v2_only, always_available):
        super().__init__(coordinator, key, name)
        self._getter = getter
        self._attr_device_class = device_class
        self._attr_native_unit_of_measurement = unit
        self._attr_state_class = state_class
        self._attr_entity_category = category
        self._attr_entity_registry_enabled_default = True
        self._v2_only = v2_only
        self.always_available = always_available
        if key in ENUM_OPTIONS:
            self._attr_options = ENUM_OPTIONS[key]

    @property
    def available(self) -> bool:
        if self._v2_only and self.st.protocol != "v2":
            return False
        return super().available

    @property
    def native_value(self):
        return self._getter(self.st)
