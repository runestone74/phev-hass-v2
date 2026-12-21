"""Binary sensors for PHEV Remote."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory

from .const import DOMAIN
from .entity import PhevEntity

D = BinarySensorDeviceClass
# key, name, getter, device_class, v2_only
BINARY = [
    ("charging", "Charging", lambda s: s.charging, D.BATTERY_CHARGING, False),
    ("hvac_operating", "HVAC operating", lambda s: s.hvac_operating, D.RUNNING, False),
    ("door_front_left", "Door front left", lambda s: s.doors.get("frontLeft"), D.DOOR, True),
    ("door_front_right", "Door front right", lambda s: s.doors.get("frontRight"), D.DOOR, True),
    ("door_rear_left", "Door rear left", lambda s: s.doors.get("rearLeft"), D.DOOR, True),
    ("door_rear_right", "Door rear right", lambda s: s.doors.get("rearRight"), D.DOOR, True),
    ("hood", "Hood", lambda s: s.doors.get("hood"), D.OPENING, True),
    ("trunk", "Trunk", lambda s: s.doors.get("trunk"), D.OPENING, True),
    # HA lock class: on = unlocked
    ("locks", "Locks", lambda s: None if s.doors.get("locked") is None else not s.doors["locked"], D.LOCK, True),
    ("headlights", "Headlights", lambda s: s.lights.get("headlights"), D.LIGHT, True),
    ("parking_lights", "Parking lights", lambda s: s.lights.get("parking"), D.LIGHT, True),
    ("hazard_lights", "Hazard lights", lambda s: s.lights.get("hazard"), D.LIGHT, True),
    ("interior_light", "Interior light", lambda s: s.lights.get("interior"), D.LIGHT, True),
]


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    entities = [PhevBinary(coordinator, *spec) for spec in BINARY]
    entities.append(PhevOnline(coordinator))
    async_add_entities(entities)


class PhevBinary(PhevEntity, BinarySensorEntity):
    def __init__(self, coordinator, key, name, getter, device_class, v2_only):
        super().__init__(coordinator, key, name)
        self._getter = getter
        self._attr_device_class = device_class
        self._v2_only = v2_only

    @property
    def available(self) -> bool:
        if self._v2_only and self.st.protocol != "v2":
            return False
        return super().available

    @property
    def is_on(self):
        return self._getter(self.st)


class PhevOnline(PhevEntity, BinarySensorEntity):
    """Native LWT for v2, synthetic timeout for v1."""

    always_available = True
    _attr_device_class = D.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator):
        super().__init__(coordinator, "online", "Module online")

    @property
    def is_on(self):
        return self.st.available

    @property
    def extra_state_attributes(self):
        return {"source": "lwt" if self.st.native_availability is not None else "synthetic_timeout",
                "last_ack_register": self.st.last_ack_register,
                "parse_errors": self.st.parse_errors}
