"""Headlights switch."""
from __future__ import annotations

from homeassistant.components.switch import SwitchEntity
from homeassistant.helpers.event import async_call_later

from . import protocol
from .const import DOMAIN
from .entity import PhevEntity

V1_AUTO_OFF_S = 30  # v1 has no light feedback; optimistic state resets after this


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([PhevHeadlights(hass.data[DOMAIN][entry.entry_id])])


class PhevHeadlights(PhevEntity, SwitchEntity):
    _attr_icon = "mdi:car-light-high"

    def __init__(self, coordinator):
        super().__init__(coordinator, "headlights_switch", "Headlights")
        self._optimistic = False
        self._cancel = None

    @property
    def assumed_state(self) -> bool:
        return self.st.lights.get("headlights") is None

    @property
    def is_on(self):
        real = self.st.lights.get("headlights")
        return self._optimistic if real is None else real

    async def _send(self, on: bool) -> None:
        await self.coordinator.async_command(protocol.cmd_headlights(on))
        self._optimistic = on
        if self._cancel:
            self._cancel()
            self._cancel = None
        if on and self.assumed_state:
            self._cancel = async_call_later(self.hass, V1_AUTO_OFF_S, self._auto_off)
        self.async_write_ha_state()

    def _auto_off(self, _now) -> None:
        self._optimistic = False
        self._cancel = None
        self.schedule_update_ha_state()

    async def async_turn_on(self, **kwargs) -> None:
        await self._send(True)

    async def async_turn_off(self, **kwargs) -> None:
        await self._send(False)
