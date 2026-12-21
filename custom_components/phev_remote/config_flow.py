"""Config and options flow for PHEV Remote (MQTT or Meshtastic transport)."""
from __future__ import annotations

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback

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
    DEFAULT_MSH_CHANNEL,
    DEFAULT_MSH_CHANNEL_INDEX,
    DEFAULT_MSH_OFFLINE_TIMEOUT,
    DEFAULT_MSH_ROOT_TOPIC,
    DEFAULT_OFFLINE_TIMEOUT,
    DEFAULT_PROTOCOL_MODE,
    DEFAULT_TOPIC_PREFIX,
    DOMAIN,
    PROTOCOL_MODES,
    TRANSPORT_MESHTASTIC,
    TRANSPORT_MQTT,
    TRANSPORTS,
)
from .protocol import normalize_prefix, parse_node_id

_TIMEOUT = vol.All(vol.Coerce(int), vol.Range(min=30, max=86400))


def _mqtt_schema(d: dict) -> dict:
    return {
        vol.Required(CONF_TOPIC_PREFIX, default=d.get(CONF_TOPIC_PREFIX, DEFAULT_TOPIC_PREFIX)): str,
        vol.Required(CONF_PROTOCOL_MODE, default=d.get(CONF_PROTOCOL_MODE, DEFAULT_PROTOCOL_MODE)):
            vol.In(PROTOCOL_MODES),
        vol.Required(CONF_OFFLINE_TIMEOUT, default=d.get(CONF_OFFLINE_TIMEOUT, DEFAULT_OFFLINE_TIMEOUT)):
            _TIMEOUT,
    }


def _mesh_schema(d: dict) -> dict:
    return {
        vol.Required(CONF_MSH_ROOT_TOPIC, default=d.get(CONF_MSH_ROOT_TOPIC, DEFAULT_MSH_ROOT_TOPIC)): str,
        vol.Required(CONF_MSH_CHANNEL, default=d.get(CONF_MSH_CHANNEL, DEFAULT_MSH_CHANNEL)): str,
        vol.Required(CONF_MSH_CHANNEL_INDEX,
                     default=d.get(CONF_MSH_CHANNEL_INDEX, DEFAULT_MSH_CHANNEL_INDEX)):
            vol.All(vol.Coerce(int), vol.Range(min=0, max=7)),
        vol.Optional(CONF_MSH_CAR_NODE_ID, default=d.get(CONF_MSH_CAR_NODE_ID, "")): str,
        vol.Required(CONF_MSH_GATEWAY_NODE_ID, default=d.get(CONF_MSH_GATEWAY_NODE_ID, "")): str,
        vol.Optional(CONF_MSH_PIN, default=d.get(CONF_MSH_PIN, "")): str,
        vol.Required(CONF_OFFLINE_TIMEOUT,
                     default=d.get(CONF_OFFLINE_TIMEOUT, DEFAULT_MSH_OFFLINE_TIMEOUT)): _TIMEOUT,
    }


def _validate_mesh(user_input: dict) -> dict:
    errors = {}
    car = user_input.get(CONF_MSH_CAR_NODE_ID, "").strip()
    if car and parse_node_id(car) is None:
        errors[CONF_MSH_CAR_NODE_ID] = "invalid_node_id"
    if parse_node_id(user_input.get(CONF_MSH_GATEWAY_NODE_ID, "")) is None:
        errors[CONF_MSH_GATEWAY_NODE_ID] = "invalid_node_id"
    pin = user_input.get(CONF_MSH_PIN, "")
    if any(c.isspace() for c in pin.strip()):
        errors[CONF_MSH_PIN] = "invalid_pin"
    if not user_input.get(CONF_MSH_CHANNEL, "").strip():
        errors[CONF_MSH_CHANNEL] = "invalid_channel"
    return errors


def _clean_mesh(user_input: dict) -> dict:
    out = dict(user_input)
    for k in (CONF_MSH_ROOT_TOPIC, CONF_MSH_CHANNEL, CONF_MSH_CAR_NODE_ID,
              CONF_MSH_GATEWAY_NODE_ID, CONF_MSH_PIN):
        out[k] = out.get(k, "").strip()
    out[CONF_MSH_ROOT_TOPIC] = out[CONF_MSH_ROOT_TOPIC].rstrip("/") or DEFAULT_MSH_ROOT_TOPIC
    return out


class PhevConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._base: dict = {}

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            device_id = user_input[CONF_DEVICE_ID].strip().strip("/")
            if not device_id:
                errors[CONF_DEVICE_ID] = "invalid_device_id"
            else:
                await self.async_set_unique_id(device_id)
                self._abort_if_unique_id_configured()
                self._base = {**user_input, CONF_DEVICE_ID: device_id}
                if user_input[CONF_TRANSPORT] == TRANSPORT_MESHTASTIC:
                    return await self.async_step_meshtastic()
                return await self.async_step_mqtt()
        schema = vol.Schema({
            vol.Required(CONF_NAME, default="PHEV"): str,
            vol.Required(CONF_DEVICE_ID, default="demo"): str,
            vol.Required(CONF_TRANSPORT, default=TRANSPORT_MQTT): vol.In(TRANSPORTS),
        })
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    def _create(self, extra: dict):
        data = {**self._base, **extra}
        return self.async_create_entry(title=data.get(CONF_NAME) or data[CONF_DEVICE_ID], data=data)

    async def async_step_mqtt(self, user_input=None):
        if user_input is not None:
            user_input[CONF_TOPIC_PREFIX] = normalize_prefix(user_input[CONF_TOPIC_PREFIX])
            return self._create(user_input)
        return self.async_show_form(step_id="mqtt", data_schema=vol.Schema(_mqtt_schema({})))

    async def async_step_meshtastic(self, user_input=None):
        errors = {}
        if user_input is not None:
            errors = _validate_mesh(user_input)
            if not errors:
                return self._create(_clean_mesh(user_input))
        return self.async_show_form(step_id="meshtastic", data_schema=vol.Schema(
            _mesh_schema(user_input or {})), errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return PhevOptionsFlow()


class PhevOptionsFlow(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        current = {**self.config_entry.data, **self.config_entry.options}
        mesh = current.get(CONF_TRANSPORT, TRANSPORT_MQTT) == TRANSPORT_MESHTASTIC
        errors = {}
        if user_input is not None:
            if mesh:
                errors = _validate_mesh(user_input)
                if not errors:
                    return self.async_create_entry(title="", data=_clean_mesh(user_input))
            else:
                user_input[CONF_TOPIC_PREFIX] = normalize_prefix(user_input[CONF_TOPIC_PREFIX])
                return self.async_create_entry(title="", data=user_input)
        schema = _mesh_schema(current) if mesh else _mqtt_schema(current)
        return self.async_show_form(step_id="init", data_schema=vol.Schema(schema), errors=errors)
