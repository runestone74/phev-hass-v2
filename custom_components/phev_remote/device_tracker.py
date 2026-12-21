"""GPS tracker (v2 modules with a GNSS fix)."""
from __future__ import annotations

from homeassistant.components.device_tracker import SourceType, TrackerEntity

from .const import DOMAIN
from .entity import PhevEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([PhevTracker(hass.data[DOMAIN][entry.entry_id])])


class PhevTracker(PhevEntity, TrackerEntity):
    _attr_icon = "mdi:car-connected"

    def __init__(self, coordinator):
        super().__init__(coordinator, "location", "Location")

    @property
    def available(self) -> bool:
        return self.st.gps_fix and super().available

    @property
    def source_type(self):
        return SourceType.GPS

    @property
    def latitude(self):
        return self.st.gps_lat if self.st.gps_fix else None

    @property
    def longitude(self):
        return self.st.gps_lon if self.st.gps_fix else None

    @property
    def location_accuracy(self):
        return int(self.st.gps_accuracy_m or 0)
