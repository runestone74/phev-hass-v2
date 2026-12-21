"""HVAC target mode select."""
from __future__ import annotations

from homeassistant.components.select import SelectEntity

from . import protocol
from .const import DOMAIN
from .entity import PhevEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([PhevHvacSelect(hass.data[DOMAIN][entry.entry_id])])


class PhevHvacSelect(PhevEntity, SelectEntity):
    _attr_options = protocol.HVAC_MODES
    _attr_icon = "mdi:air-conditioner"

    def __init__(self, coordinator):
        super().__init__(coordinator, "hvac_target", "HVAC target mode")
        self._optimistic: str | None = None

    @property
    def current_option(self):
        if self.st.hvac_mode is not None:
            if self.st.hvac_operating is False:
                return "off"
            return self.st.hvac_mode
        return self._optimistic or "off"

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_command(protocol.cmd_hvac(option))
        self._optimistic = option
        self.async_write_ha_state()
