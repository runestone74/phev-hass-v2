"""Constants for the PHEV Remote integration."""

DOMAIN = "phev_remote"

CONF_NAME = "name"
CONF_DEVICE_ID = "device_id"
CONF_TRANSPORT = "transport"
CONF_TOPIC_PREFIX = "topic_prefix"
CONF_PROTOCOL_MODE = "protocol_mode"
CONF_OFFLINE_TIMEOUT = "offline_timeout_s"

CONF_MSH_ROOT_TOPIC = "msh_root_topic"
CONF_MSH_CHANNEL = "msh_channel"
CONF_MSH_CHANNEL_INDEX = "msh_channel_index"
CONF_MSH_CAR_NODE_ID = "msh_car_node_id"
CONF_MSH_GATEWAY_NODE_ID = "msh_gateway_node_id"
CONF_MSH_PIN = "msh_pin"

TRANSPORT_MQTT = "mqtt"
TRANSPORT_MESHTASTIC = "meshtastic"
TRANSPORTS = [TRANSPORT_MQTT, TRANSPORT_MESHTASTIC]

DEFAULT_TOPIC_PREFIX = "/ttgo/devices"
DEFAULT_PROTOCOL_MODE = "auto"
DEFAULT_OFFLINE_TIMEOUT = 600
DEFAULT_MSH_OFFLINE_TIMEOUT = 900
DEFAULT_MSH_ROOT_TOPIC = "msh/EU_868"
DEFAULT_MSH_CHANNEL = "phev"
DEFAULT_MSH_CHANNEL_INDEX = 1
PROTOCOL_MODES = ["auto", "v1", "v2"]

PLATFORMS = ["sensor", "binary_sensor", "select", "switch", "button", "device_tracker"]
