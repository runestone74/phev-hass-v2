"""MQTT coordinator binding the pure protocol to Home Assistant."""
from __future__ import annotations

import logging
from datetime import timedelta
from typing import Callable

from homeassistant.components import mqtt
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_interval

from . import protocol
from .const import (
    CONF_DEVICE_ID,
    CONF_NAME,
    CONF_OFFLINE_TIMEOUT,
    CONF_PROTOCOL_MODE,
    CONF_TOPIC_PREFIX,
    DEFAULT_OFFLINE_TIMEOUT,
    DEFAULT_PROTOCOL_MODE,
    DEFAULT_TOPIC_PREFIX,
)

_LOGGER = logging.getLogger(__name__)


class PhevCoordinator:
    """Holds state for one car and fans updates out to entities."""

    def __init__(self, hass: HomeAssistant, entry_id: str, conf: dict) -> None:
        self.hass = hass
        self.entry_id = entry_id
        self.name: str = conf.get(CONF_NAME) or conf[CONF_DEVICE_ID]
        self.device_id: str = conf[CONF_DEVICE_ID]
        self.topics = protocol.topics(conf.get(CONF_TOPIC_PREFIX, DEFAULT_TOPIC_PREFIX), self.device_id)
        self.state = protocol.PhevState(
            protocol_mode=conf.get(CONF_PROTOCOL_MODE, DEFAULT_PROTOCOL_MODE),
            offline_timeout_s=int(conf.get(CONF_OFFLINE_TIMEOUT, DEFAULT_OFFLINE_TIMEOUT)),
        )
        self._listeners: list[Callable[[], None]] = []
        self._unsubs: list[Callable[[], None]] = []

    @callback
    def async_add_listener(self, cb: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(cb)
        return lambda: self._listeners.remove(cb)

    @callback
    def _notify(self) -> None:
        for cb in list(self._listeners):
            cb()

    async def async_start(self) -> None:
        handlers = {
            "status": self.state.handle_status,
            "events": self.state.handle_events,
            "version": self.state.handle_version,
            "availability": self.state.handle_availability,
        }
        for key, handler in handlers.items():
            self._unsubs.append(await mqtt.async_subscribe(
                self.hass, self.topics[key], self._wrap(key, handler), qos=0))
        # Re-evaluate synthetic availability for v1 modules.
        self._unsubs.append(async_track_time_interval(
            self.hass, lambda _now: self._notify(), timedelta(seconds=30)))

    def _wrap(self, key: str, handler):
        @callback
        def _msg(msg) -> None:
            try:
                if handler(msg.payload):
                    self._notify()
            except Exception:  # noqa: BLE001 - never crash on bad payloads
                _LOGGER.exception("Failed to handle %s payload", key)
        return _msg

    async def async_stop(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()

    async def async_command(self, payload: str) -> None:
        await mqtt.async_publish(self.hass, self.topics["commands"], payload, qos=1)

    async def async_control(self, payload: str) -> None:
        await mqtt.async_publish(self.hass, self.topics["control"], payload, qos=1)
