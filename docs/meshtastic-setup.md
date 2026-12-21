# Meshtastic setup

Use this when the car runs phev-ttgo-v2 with the meshtastic_uart profile and a Meshtastic node in the car.
Home Assistant then shows the exact same entities and dashboard as for MQTT (4G/WiFi/v1) modules.

## How it works

    car (phevcore) -> ESP32 phev-ttgo-v2 --UART--> car Meshtastic node ~~LoRa~~> home node --MQTT JSON--> Mosquitto -> Home Assistant

## 1. Car node

- Stock Meshtastic firmware (e.g. Heltec V3, T-Beam, RAK4631).
- Serial module enabled in TEXTMSG mode, wired TX/RX/GND to the ESP32.
- A private channel named phev (example) with its own PSK. Note the node ID, e.g. !a1b2c3d4.
- Optional: enable position broadcast so the HA device tracker follows the car.

## 2. Home (gateway) node

- Same phev channel and PSK, note its channel index (e.g. 1) and node ID, e.g. !11223344.
- MQTT module: enabled, JSON output enabled, server = your Mosquitto broker, root topic msh/EU_868 (default).
- On the phev channel enable both uplink and downlink.
- Downlink via JSON requires the gateway to accept sendtext packets on <root>/2/json/mqtt/.

## 3. Home Assistant

Settings -> Devices & services -> Add integration -> PHEV Remote, choose transport meshtastic, then enter:

| Field | Example | Notes |
|---|---|---|
| msh_root_topic | msh/EU_868 | must match the gateway node |
| msh_channel | phev | channel name |
| msh_channel_index | 1 | index of the channel on the gateway node |
| msh_car_node_id | !a1b2c3d4 | blank accepts any node (testing only) |
| msh_gateway_node_id | !11223344 | used as "from" in downlinks |
| msh_pin | (blank) | must match the car firmware if set |
| offline_timeout_s | 900 | car shown offline after this long without packets |

## Text protocol

- Status (car -> HA): PHEV S bat=78 chg=0 rem=0 hvac=0 mode=off t=0 v12=12650 lk=1 (bat=? means unknown; extra keys are ignored)
- Reply (car -> HA): PHEV A heat ok or PHEV A heat err=pin
- Command (HA/phone -> car): PHEV C heat, or PHEV C pin=1234 heat with a PIN.
  Commands: heat, cool, defrost, off, lights=on, lights=off, parking=on, parking=off, status, reboot, sleep.

You can also type these commands in the Meshtastic phone app on the phev channel, which works without internet.

## Downlink packet HA publishes

    topic: msh/EU_868/2/json/mqtt/
    {"from":287454020,"to":2712847316,"channel":1,"type":"sendtext","payload":"PHEV C heat"}

## Limits

- Force OTA is not available over Meshtastic.
- The "Request status" button sends PHEV C status; LoRa airtime is limited, so avoid frequent polling.
