# PHEV Remote v2 for Home Assistant (previous MITSING-Link)

HACS-compatible custom integration (`phev_remote`) and Sections dashboard for Mitsubishi Outlander PHEV remote modules:

- **v1** legacy `phev-ttgo` modules (2020, SIM800) work unchanged.
- **v2** `phev-ttgo-v2` modules (4G LTE Cat-1 or WiFi-only) add LWT, direct battery %, 12V voltage, modem, doors, lights and GPS.

One UI controls both: commands are identical. Updates, community discussion, and legacy module support are shared on [MITSING-Link on Facebook](https://www.facebook.com/mitsinglink/).

## Install
HACS > Custom repositories > this repo (Integration), install, restart, then Settings > Devices & services > Add integration > **PHEV Remote**. Requires the MQTT integration.

Config: name, device ID (e.g. `demo`), topic prefix (default `/ttgo/devices`), protocol `auto`/`v1`/`v2`, offline timeout (default 600 s, v1 only).

## MQTT contract
| Topic | Direction | Notes |
|---|---|---|
| `<prefix>/<id>/status` | in | JSON; `schemaVersion: 2` or a `v2` object marks v2 |
| `<prefix>/<id>/events` | in | v1 register 29 battery formula, register ACKs |
| `<prefix>/<id>/version` | in | firmware version string |
| `<prefix>/<id>/availability` | in | `online`/`offline` retained LWT (v2); v1 uses a timeout |
| `<prefix>/<id>/commands` | out | HVAC cool 33 / heat 34 / defrost 35, off, headlights, parking lights |
| `<prefix>/<id>/control` | out | empty payload = reboot, `forceota` |

## Meshtastic transport (v2.1.0)

A car running phev-ttgo-v2 with a Meshtastic node can be added with transport meshtastic.
Home Assistant reads the stock Meshtastic MQTT JSON output (msh/EU_868/2/json/phev/#), parses the
compact PHEV S status, PHEV A replies and position packets, and sends PHEV C commands back via
msh/EU_868/2/json/mqtt/. All entities and the Sections dashboard work the same as for MQTT modules,
plus a Request status button. See [docs/meshtastic-setup.md](docs/meshtastic-setup.md).

## Entities
Sensors: battery, charge time remaining, HVAC mode/time, firmware, last sync, last seen, detected protocol; v2: 12V voltage, modem signal, modem RAT.
Binary sensors: charging, HVAC operating, module online; v2: doors, hood, trunk, locks, lights.
Select: HVAC target mode. Switch: headlights. Buttons: reboot, force OTA, start cool/heat/defrost, stop HVAC, parking lights on/off. Device tracker: GPS (v2 with fix).

## Dashboard
Copy `www/phev_remote/` to `/config/www/phev_remote/` and paste `dashboards/phev_sections_dashboard.yaml` in a new dashboard's raw editor. Images come from the original phev-hass project.

## Development
```bash
python3 -m unittest discover -s tests -v
ruff check .
```

See `docs/dedicated-proxmox-ha-setup.md` for a dedicated HAOS VM with Mosquitto (TLS + auth) and HACS.

## Support

If you find this project useful and want to support ongoing development, you can [buy me a coffee on Ko-fi](https://ko-fi.com/runestone74).
