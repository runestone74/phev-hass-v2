"""Buttons for PHEV Remote."""
from __future__ import annotations

from homeassistant.components.button import ButtonDeviceClass, ButtonEntity
from homeassistant.const import EntityCategory

from . import protocol
from .const import DOMAIN
from .entity import PhevEntity

# key, name, topic, payload, icon, category, device_class
BUTTONS = [
    ("reboot", "Reboot module", "control", protocol.CONTROL_REBOOT, "mdi:restart",
     EntityCategory.CONFIG, ButtonDeviceClass.RESTART),
    ("force_ota", "Force OTA", "control", protocol.CONTROL_FORCE_OTA, "mdi:update",
     EntityCategory.CONFIG, ButtonDeviceClass.UPDATE),
    ("start_cool", "Start cool", "commands", protocol.cmd_hvac("cool"), "mdi:snowflake", None, None),
    ("start_heat", "Start heat", "commands", protocol.cmd_hvac("heat"), "mdi:fire", None, None),
    ("start_defrost", "Start defrost", "commands", protocol.cmd_hvac("defrost"),
     "mdi:car-defrost-front", None, None),
    ("stop_hvac", "Stop HVAC", "commands", protocol.cmd_hvac("off"), "mdi:fan-off", None, None),
    ("parking_lights_on", "Parking lights on", "commands", protocol.cmd_parking_lights(True),
     "mdi:car-parking-lights", None, None),
    ("parking_lights_off", "Parking lights off", "commands", protocol.cmd_parking_lights(False),
     "mdi:car-light-dimmed", None, None),
    ("request_status", "Request status", "status", "", "mdi:refresh", None, None),
]


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(PhevButton(coordinator, *spec) for spec in BUTTONS)


class PhevButton(PhevEntity, ButtonEntity):
    def __init__(self, coordinator, key, name, topic, payload, icon, category, device_class):
        super().__init__(coordinator, key, name)
        self._topic = topic
        self._payload = payload
        self._attr_icon = icon
        self._attr_entity_category = category
        self._attr_device_class = device_class

    async def async_press(self) -> None:
        if self._topic == "status":
            await self.coordinator.async_request_status()
        elif self._topic == "control":
            await self.coordinator.async_control(self._payload)
        else:
            await self.coordinator.async_command(self._payload)
