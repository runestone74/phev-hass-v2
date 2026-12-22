"""Coordinator binding the pure protocol to Home Assistant (MQTT or Meshtastic transport)."""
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
    CONF_MSH_CAR_NODE_ID,
    CONF_MSH_CHANNEL,
    CONF_MSH_CHANNEL_INDEX,
    CONF_MSH_GATEWAY_NODE_ID,
    CONF_MSH_PIN,
    CONF_MSH_ROOT_TOPIC,
    CONF_NAME,
    CONF_OFFLINE_TIMEOUT,
    CONF_PROTOCOL_MODE,
    CONF_TOPIC_PREFIX,
    CONF_TRANSPORT,
    DEFAULT_MSH_CHANNEL_INDEX,
    DEFAULT_MSH_OFFLINE_TIMEOUT,
    DEFAULT_OFFLINE_TIMEOUT,
    DEFAULT_PROTOCOL_MODE,
    DEFAULT_TOPIC_PREFIX,
    TRANSPORT_MESHTASTIC,
    TRANSPORT_MQTT,
)

_LOGGER = logging.getLogger(__name__)


class PhevCoordinator:
    """Holds state for one car and fans updates out to entities."""

    def __init__(self, hass: HomeAssistant, entry_id: str, conf: dict) -> None:
        self.hass = hass
        self.entry_id = entry_id
        self.name: str = conf.get(CONF_NAME) or conf[CONF_DEVICE_ID]
        self.device_id: str = conf[CONF_DEVICE_ID]
        self.transport: str = conf.get(CONF_TRANSPORT, TRANSPORT_MQTT)
        mesh = self.transport == TRANSPORT_MESHTASTIC
        default_timeout = DEFAULT_MSH_OFFLINE_TIMEOUT if mesh else DEFAULT_OFFLINE_TIMEOUT
        self.state = protocol.PhevState(
            protocol_mode="auto" if mesh else conf.get(CONF_PROTOCOL_MODE, DEFAULT_PROTOCOL_MODE),
            offline_timeout_s=int(conf.get(CONF_OFFLINE_TIMEOUT, default_timeout)),
        )
        self.topics = protocol.topics(conf.get(CONF_TOPIC_PREFIX, DEFAULT_TOPIC_PREFIX), self.device_id)
        self.mesh_topics = protocol.mesh_topics(conf.get(CONF_MSH_ROOT_TOPIC), conf.get(CONF_MSH_CHANNEL))
        self.car_node = protocol.parse_node_id(conf.get(CONF_MSH_CAR_NODE_ID))
        self.gateway_node = protocol.parse_node_id(conf.get(CONF_MSH_GATEWAY_NODE_ID))
        self.channel_index = int(conf.get(CONF_MSH_CHANNEL_INDEX, DEFAULT_MSH_CHANNEL_INDEX))
        self.pin: str = (conf.get(CONF_MSH_PIN) or "").strip()
        if mesh:
            self.state.detected_protocol = "meshtastic"
        self._listeners: list[Callable[[], None]] = []
        self._unsubs: list[Callable[[], None]] = []

    @property
    def is_mesh(self) -> bool:
        return self.transport == TRANSPORT_MESHTASTIC

    @callback
    def async_add_listener(self, cb: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(cb)
        return lambda: self._listeners.remove(cb)

    @callback
    def _notify(self) -> None:
        for cb in list(self._listeners):
            cb()

    async def async_start(self) -> None:
        if self.is_mesh:
            car = self.car_node
            self._unsubs.append(await mqtt.async_subscribe(
                self.hass, self.mesh_topics["subscribe"],
                self._wrap("meshtastic", lambda payload: self.state.handle_mesh_envelope(payload, car)),
                qos=0))
        else:
            handlers = {
                "status": self.state.handle_status,
                "events": self.state.handle_events,
                "version": self.state.handle_version,
                "availability": self.state.handle_availability,
            }
            for key, handler in handlers.items():
                self._unsubs.append(await mqtt.async_subscribe(
                    self.hass, self.topics[key], self._wrap(key, handler), qos=0))
        @callback
        def _tick(_now) -> None:
            self._notify()

        # Re-evaluate synthetic availability (v1 and Meshtastic).
        self._unsubs.append(async_track_time_interval(
            self.hass, _tick, timedelta(seconds=30)))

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

    async def async_mesh_send(self, cmd: str) -> None:
        if self.car_node is None or self.gateway_node is None:
            _LOGGER.warning("Meshtastic car/gateway node ID not configured; cannot send %s", cmd)
            return
        text = protocol.build_mesh_command(cmd, self.pin or None)
        payload = protocol.build_mesh_downlink_json(self.gateway_node, self.car_node, self.channel_index, text)
        await mqtt.async_publish(self.hass, self.mesh_topics["publish"], payload, qos=1)

    async def async_command(self, payload: str) -> None:
        if self.is_mesh:
            cmd = protocol.mesh_cmd_from_json(payload)
            if cmd is None:
                _LOGGER.warning("Command not supported over Meshtastic: %s", payload)
                return
            await self.async_mesh_send(cmd)
            return
        await mqtt.async_publish(self.hass, self.topics["commands"], payload, qos=1)

    async def async_control(self, payload: str) -> None:
        if self.is_mesh:
            if payload == protocol.CONTROL_REBOOT:
                await self.async_mesh_send("reboot")
            else:
                _LOGGER.warning("Control %r not supported over Meshtastic", payload)
            return
        await mqtt.async_publish(self.hass, self.topics["control"], payload, qos=1)

    async def async_request_status(self) -> None:
        """Ask the car for a fresh status. Meshtastic: 'PHEV C status'. MQTT modules push on their own."""
        if self.is_mesh:
            await self.async_mesh_send("status")
        else:
            _LOGGER.debug("Status request is a no-op over MQTT (modules publish status periodically)")
