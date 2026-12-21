"""Constants for the PHEV Remote integration."""

DOMAIN = "phev_remote"

CONF_NAME = "name"
CONF_DEVICE_ID = "device_id"
CONF_TOPIC_PREFIX = "topic_prefix"
CONF_PROTOCOL_MODE = "protocol_mode"
CONF_OFFLINE_TIMEOUT = "offline_timeout_s"

DEFAULT_TOPIC_PREFIX = "/ttgo/devices"
DEFAULT_PROTOCOL_MODE = "auto"
DEFAULT_OFFLINE_TIMEOUT = 600
PROTOCOL_MODES = ["auto", "v1", "v2"]

PLATFORMS = ["sensor", "binary_sensor", "select", "switch", "button", "device_tracker"]
