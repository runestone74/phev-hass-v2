"""Base entity for PHEV Remote."""
from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .coordinator import PhevCoordinator


class PhevEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False
    always_available = False

    def __init__(self, coordinator: PhevCoordinator, key: str, name: str) -> None:
        self.coordinator = coordinator
        self._attr_unique_id = f"{coordinator.device_id}_{key}"
        self._attr_name = name
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.device_id)},
            name=coordinator.name,
            manufacturer="phev-remote",
            model="phev-ttgo",
            sw_version=coordinator.state.firmware_version,
        )

    @property
    def st(self):
        return self.coordinator.state

    @property
    def available(self) -> bool:
        return self.always_available or self.st.available

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.coordinator.async_add_listener(self.async_write_ha_state))
