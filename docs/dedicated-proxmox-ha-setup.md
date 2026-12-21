# Dedicated Proxmox Home Assistant for PHEV Remote

A separate Home Assistant OS VM used only for PHEV modules, isolated from any existing HA instance.

## 1. Create the HAOS VM
On the Proxmox host shell, use the community helper script (review it first):

```bash
bash -c "$(curl -fsSL https://raw.githubusercontent.com/community-scripts/ProxmoxVE/main/vm/haos-vm.sh)"
```

Suggested: 2 vCPU, 4 GB RAM, 32 GB disk, UEFI (OVMF), a free VM ID, own static DHCP lease. Start the VM and open `http://YOUR_HA_HOST:8123`.

## 2. Mosquitto broker with TLS and auth
1. Settings > Add-ons > Mosquitto broker > Install.
2. Create a dedicated HA user (e.g. `phev_mqtt`) for modules; do not reuse admin.
3. Put certificates in `/ssl/` (Let's Encrypt add-on or your own CA) and configure:

```yaml
logins: []
require_certificate: false
certfile: fullchain.pem
keyfile: privkey.pem
customize:
  active: false
```

4. Port 8883 = MQTT over TLS. Only expose 8883 externally (port forward or VPN); keep 1883 LAN-only or closed.
5. Settings > Devices & services > MQTT: confirm it is configured.

## 3. HACS
1. Install HACS: <https://hacs.xyz/docs/use/download/download/> (Terminal & SSH add-on, then `wget -O - https://get.hacs.xyz | bash -`), restart, add HACS integration.
2. HACS > Custom repositories > add this repo URL, category Integration (a private repo needs a GitHub token with access).
3. Install PHEV Remote, restart HA.

## 4. Add a car
Settings > Devices & services > Add integration > PHEV Remote. Fill Device ID (`demo` or module MAC), prefix `/ttgo/devices`, protocol `auto`.

## 5. Dashboard and images
Copy `www/phev_remote/` to `/config/www/phev_remote/`, then create a new dashboard, open the raw editor and paste `dashboards/phev_sections_dashboard.yaml`.

## 6. Modules
- v1 (2020 SIM800): point at `YOUR_MQTT_HOST`; v1 has no TLS/LWT, so availability uses the offline timeout. Note 2G shutdowns in your country.
- v2: `mqtts://YOUR_MQTT_HOST:8883`, username/password, LWT on `<prefix>/<id>/availability`.

## 7. Backups
Settings > System > Backups (daily) plus a Proxmox vzdump schedule for the VM.
