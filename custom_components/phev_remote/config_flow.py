"""Config and options flow for PHEV Remote."""
from __future__ import annotations

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback

from .const import (
    CONF_DEVICE_ID,
    CONF_NAME,
    CONF_OFFLINE_TIMEOUT,
    CONF_PROTOCOL_MODE,
    CONF_TOPIC_PREFIX,
    DEFAULT_OFFLINE_TIMEOUT,
    DEFAULT_PROTOCOL_MODE,
    DEFAULT_TOPIC_PREFIX,
    DOMAIN,
    PROTOCOL_MODES,
)
from .protocol import normalize_prefix


def _options_schema(d: dict) -> dict:
    return {
        vol.Required(CONF_TOPIC_PREFIX, default=d.get(CONF_TOPIC_PREFIX, DEFAULT_TOPIC_PREFIX)): str,
        vol.Required(CONF_PROTOCOL_MODE, default=d.get(CONF_PROTOCOL_MODE, DEFAULT_PROTOCOL_MODE)):
            vol.In(PROTOCOL_MODES),
        vol.Required(CONF_OFFLINE_TIMEOUT, default=d.get(CONF_OFFLINE_TIMEOUT, DEFAULT_OFFLINE_TIMEOUT)):
            vol.All(vol.Coerce(int), vol.Range(min=30, max=86400)),
    }


class PhevConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            device_id = user_input[CONF_DEVICE_ID].strip().strip("/")
            if not device_id:
                errors[CONF_DEVICE_ID] = "invalid_device_id"
            else:
                await self.async_set_unique_id(device_id)
                self._abort_if_unique_id_configured()
                user_input[CONF_DEVICE_ID] = device_id
                user_input[CONF_TOPIC_PREFIX] = normalize_prefix(user_input[CONF_TOPIC_PREFIX])
                return self.async_create_entry(title=user_input.get(CONF_NAME) or device_id, data=user_input)
        schema = vol.Schema({
            vol.Required(CONF_NAME, default="PHEV"): str,
            vol.Required(CONF_DEVICE_ID, default="demo"): str,
            **_options_schema({}),
        })
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return PhevOptionsFlow()


class PhevOptionsFlow(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        if user_input is not None:
            user_input[CONF_TOPIC_PREFIX] = normalize_prefix(user_input[CONF_TOPIC_PREFIX])
            return self.async_create_entry(title="", data=user_input)
        current = {**self.config_entry.data, **self.config_entry.options}
        return self.async_show_form(step_id="init", data_schema=vol.Schema(_options_schema(current)))
