"""Pure-Python MQTT protocol for phev-ttgo v1 and v2 modules.

No Home Assistant imports, so it is fully unit-testable.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any, Callable

HVAC_MODES = ["off", "cool", "heat", "defrost"]
HVAC_CODES = {"cool": 33, "heat": 34, "defrost": 35}
_NUMERIC_HVAC = {0: "off", 1: "cool", 2: "heat", 3: "defrost"}
DOOR_KEYS = ["frontLeft", "frontRight", "rearLeft", "rearRight", "hood", "trunk", "locked"]
LIGHT_KEYS = ["headlights", "parking", "hazard", "interior"]


def normalize_prefix(prefix: str | None) -> str:
    prefix = (prefix or "/ttgo/devices").strip()
    return prefix.rstrip("/") or "/"


def topics(prefix: str, device_id: str) -> dict[str, str]:
    base = f"{normalize_prefix(prefix)}/{device_id}"
    return {k: f"{base}/{k}" for k in
            ("status", "events", "version", "availability", "commands", "control")}


# ---------- value helpers ----------

def to_bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        v = value.strip().lower()
        if v in ("true", "on", "1", "yes"):
            return True
        if v in ("false", "off", "0", "no"):
            return False
    return None


def to_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def to_float(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def hvac_mode(value: Any) -> str | None:
    if isinstance(value, str):
        v = value.strip().lower()
        if v in HVAC_MODES:
            return v
        if v.isdigit():
            value = int(v)
        else:
            return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return _NUMERIC_HVAC.get(int(value))
    return None


def register29_battery(raw: Any) -> int | None:
    """Legacy v1 battery formula; returns None outside the valid window."""
    raw = to_int(raw)
    if raw is None or not 5 < raw < 95:
        return None
    return max(0, min(100, int(raw * 1.1364 - 6.8182)))


def _load(payload: Any) -> dict | None:
    if isinstance(payload, (bytes, bytearray)):
        try:
            payload = payload.decode("utf-8")
        except UnicodeDecodeError:
            return None
    if isinstance(payload, dict):
        return payload
    try:
        data = json.loads(payload)
    except (TypeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _get(d: Any, key: str) -> Any:
    return d.get(key) if isinstance(d, dict) else None


# ---------- commands ----------

def _hvac_on(code: int) -> str:
    value = [0, 0, 255, 255, 255, 255, code, 255, 255, 255, 255, 255, 255, 255, 255]
    return json.dumps({"requests": [
        {"updateRegister": {"register": 2, "value": value}},
        {"operation": {"airCon": "on"}},
    ]}, separators=(",", ":"))


def cmd_hvac(mode: str) -> str:
    if mode == "off":
        return json.dumps({"requests": [{"operation": {"airCon": "off"}}]}, separators=(",", ":"))
    if mode not in HVAC_CODES:
        raise ValueError(f"unknown HVAC mode: {mode}")
    return _hvac_on(HVAC_CODES[mode])


def cmd_headlights(on: bool) -> str:
    return json.dumps({"requests": [{"operation": {"headLights": "on" if on else "off"}}]},
                      separators=(",", ":"))


def cmd_parking_lights(on: bool) -> str:
    return json.dumps({"requests": [{"operation": {"parkingLights": "on" if on else "off"}}]},
                      separators=(",", ":"))


CONTROL_REBOOT = ""  # phev-ttgo restarts on an empty payload (data_len == 0)
CONTROL_FORCE_OTA = "forceota"


# ---------- state ----------

@dataclass
class PhevState:
    protocol_mode: str = "auto"
    offline_timeout_s: int = 600
    clock: Callable[[], float] = field(default=time.time, repr=False)

    detected_protocol: str = "v1"
    last_seen: float | None = None
    native_availability: str | None = None
    firmware_version: str | None = None
    last_ack_register: int | None = None

    battery_percent: int | None = None
    battery_percent_direct: bool = False
    charge_time_remaining: int | None = None
    charging: bool | None = None
    date_sync: str | None = None
    hvac_operating: bool | None = None
    hvac_mode: str | None = None
    hvac_time: int | None = None

    battery_12v_mv: int | None = None
    modem_rssi_dbm: int | None = None
    modem_rat: str | None = None
    modem_operator: str | None = None
    doors: dict[str, bool | None] = field(default_factory=dict)
    lights: dict[str, bool | None] = field(default_factory=dict)
    gps_lat: float | None = None
    gps_lon: float | None = None
    gps_accuracy_m: float | None = None
    gps_fix: bool = False

    parse_errors: int = 0
    last_mesh_ack: dict | None = None

    @property
    def protocol(self) -> str:
        return self.protocol_mode if self.protocol_mode in ("v1", "v2") else self.detected_protocol

    def _seen(self) -> None:
        self.last_seen = self.clock()

    @property
    def available(self) -> bool:
        if self.native_availability is not None:
            return self.native_availability == "online"
        if self.last_seen is None:
            return False
        return (self.clock() - self.last_seen) <= self.offline_timeout_s

    @property
    def battery_12v_volts(self) -> float | None:
        return None if self.battery_12v_mv is None else round(self.battery_12v_mv / 1000, 2)

    # --- handlers; each returns True if the state changed/was parsed ---
    def handle_status(self, payload: Any) -> bool:
        data = _load(payload)
        if data is None:
            self.parse_errors += 1
            return False
        self._seen()
        st = data.get("status") if isinstance(data.get("status"), dict) else data
        is_v2 = (to_int(data.get("schemaVersion")) == 2 or to_int(_get(st, "schemaVersion")) == 2
                 or isinstance(data.get("v2"), dict) or isinstance(_get(st, "v2"), dict))
        if is_v2:
            self.detected_protocol = "v2"

        batt = _get(st, "battery")
        if isinstance(batt, dict):
            if "chargeTimeRemaining" in batt:
                self.charge_time_remaining = to_int(batt["chargeTimeRemaining"])
            if "charging" in batt:
                self.charging = to_bool(batt["charging"])
            pct = to_int(batt.get("percent"))
            if pct is not None:
                self.battery_percent = max(0, min(100, pct))
                self.battery_percent_direct = True
        if _get(st, "dateSync") is not None:
            self.date_sync = str(st["dateSync"])
        hvac = _get(st, "hvac")
        if isinstance(hvac, dict):
            if "operating" in hvac:
                self.hvac_operating = to_bool(hvac["operating"])
            if "mode" in hvac:
                self.hvac_mode = hvac_mode(hvac["mode"])
            if "time" in hvac:
                self.hvac_time = to_int(hvac["time"])

        mv = to_int(_get(st, "battery12vMv"))
        if mv is not None:
            self.battery_12v_mv = mv
        modem = _get(st, "modem")
        if isinstance(modem, dict):
            self.modem_rssi_dbm = to_int(modem.get("rssiDbm"))
            rat = modem.get("rat")
            self.modem_rat = str(rat).upper() if rat is not None else None
            op = modem.get("operator")
            self.modem_operator = str(op) if op is not None else None
        doors = _get(st, "doors")
        if isinstance(doors, dict):
            self.doors = {k: to_bool(doors.get(k)) for k in DOOR_KEYS if k in doors}
        lights = _get(st, "lights")
        if isinstance(lights, dict):
            self.lights = {k: to_bool(lights.get(k)) for k in LIGHT_KEYS if k in lights}
        gps = _get(st, "gps")
        if isinstance(gps, dict):
            self.gps_fix = to_bool(gps.get("fix")) is True
            self.gps_lat = to_float(gps.get("lat"))
            self.gps_lon = to_float(gps.get("lon"))
            self.gps_accuracy_m = to_float(gps.get("accuracyM"))
            if self.gps_lat is None or self.gps_lon is None:
                self.gps_fix = False
        return True

    def handle_events(self, payload: Any) -> bool:
        data = _load(payload)
        if data is None:
            self.parse_errors += 1
            return False
        self._seen()
        resp = data.get("responses")
        first = resp[0] if isinstance(resp, list) and resp and isinstance(resp[0], dict) else None
        if first is None:
            return True
        upd = first.get("updatedRegister")
        if isinstance(upd, dict) and to_int(upd.get("register")) == 29:
            raw = upd.get("data")
            raw = raw[0] if isinstance(raw, list) and raw else None
            pct = register29_battery(raw)
            if pct is not None and not self.battery_percent_direct:
                self.battery_percent = pct
        ack = first.get("updateRegisterAck")
        if isinstance(ack, dict):
            reg = to_int(ack.get("register"))
            if reg is not None:
                self.last_ack_register = reg
        return True

    def handle_version(self, payload: Any) -> bool:
        if isinstance(payload, (bytes, bytearray)):
            payload = payload.decode("utf-8", "replace")
        self._seen()
        self.firmware_version = str(payload).strip() or None
        return True

    def handle_availability(self, payload: Any) -> bool:
        if isinstance(payload, (bytes, bytearray)):
            payload = payload.decode("utf-8", "replace")
        v = str(payload).strip().lower()
        if v not in ("online", "offline"):
            self.parse_errors += 1
            return False
        self.native_availability = v
        self.detected_protocol = "v2"
        if v == "online":
            self._seen()
        return True


# ---------- Meshtastic transport (text protocol shared with phev-ttgo-v2) ----------

MESH_PREFIX = "PHEV"
MESH_COMMANDS = (
    "heat", "cool", "defrost", "off", "lights=on", "lights=off",
    "parking=on", "parking=off", "status", "reboot", "sleep",
)
DEFAULT_MSH_ROOT_TOPIC = "msh/EU_868"
DEFAULT_MSH_CHANNEL = "phev"


def parse_node_id(value: Any) -> int | None:
    """Accept '!a1b2c3d4', '0xa1b2c3d4', 'a1b2c3d4'-style !hex, or a decimal int/str."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value if 0 <= value <= 0xFFFFFFFF else None
    s = str(value).strip().lower()
    if not s:
        return None
    try:
        if s.startswith("!"):
            n = int(s[1:], 16) if s[1:] else None
        elif s.startswith("0x"):
            n = int(s[2:], 16)
        else:
            n = int(s, 10)
    except ValueError:
        return None
    if n is None or not 0 <= n <= 0xFFFFFFFF:
        return None
    return n


def format_node_id(node: int) -> str:
    return f"!{int(node) & 0xFFFFFFFF:08x}"


def mesh_topics(root_topic: str | None, channel: str | None) -> dict[str, str]:
    root = (root_topic or DEFAULT_MSH_ROOT_TOPIC).strip().rstrip("/") or DEFAULT_MSH_ROOT_TOPIC
    chan = (channel or DEFAULT_MSH_CHANNEL).strip().strip("/") or DEFAULT_MSH_CHANNEL
    return {"subscribe": f"{root}/2/json/{chan}/#", "publish": f"{root}/2/json/mqtt/"}


def _kv(tokens: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for tok in tokens:
        if "=" in tok:
            k, _, v = tok.partition("=")
            if k:
                out[k.lower()] = v
    return out


def _mesh_flag(v: str | None) -> bool | None:
    return {"0": False, "1": True}.get(v) if v is not None else None


def parse_mesh_status(text: Any) -> dict | None:
    """Parse 'PHEV S bat=.. chg=.. ...'. Unknown keys are ignored; returns None if not a status."""
    if isinstance(text, (bytes, bytearray)):
        text = text.decode("utf-8", "replace")
    if not isinstance(text, str):
        return None
    parts = text.strip().split()
    if len(parts) < 2 or parts[0] != MESH_PREFIX or parts[1] != "S":
        return None
    kv = _kv(parts[2:])
    out: dict[str, Any] = {}
    if "bat" in kv:
        b = to_int(kv["bat"]) if kv["bat"] != "?" else None
        out["bat"] = None if b is None else max(0, min(100, b))
    if "chg" in kv:
        out["chg"] = _mesh_flag(kv["chg"])
    if "rem" in kv:
        out["rem"] = to_int(kv["rem"])
    if "hvac" in kv:
        out["hvac"] = _mesh_flag(kv["hvac"])
    if "mode" in kv:
        m = kv["mode"].lower()
        out["mode"] = m if m in HVAC_MODES else None
    if "t" in kv:
        out["t"] = to_int(kv["t"])
    if "v12" in kv:
        out["v12"] = to_int(kv["v12"])
    if "lk" in kv:
        out["lk"] = _mesh_flag(kv["lk"])
    return out


def parse_mesh_ack(text: Any) -> dict | None:
    """Parse 'PHEV A <cmd> ok' / 'PHEV A <cmd> err=<reason>'."""
    if not isinstance(text, str):
        return None
    parts = text.strip().split()
    if len(parts) < 4 or parts[0] != MESH_PREFIX or parts[1] != "A":
        return None
    res = parts[3]
    if res == "ok":
        return {"cmd": parts[2], "ok": True, "error": None}
    if res.startswith("err="):
        return {"cmd": parts[2], "ok": False, "error": res[4:] or "unknown"}
    return None


def build_mesh_command(cmd: str, pin: str | None = None) -> str:
    if cmd not in MESH_COMMANDS:
        raise ValueError(f"unknown mesh command: {cmd}")
    pin = (pin or "").strip()
    if pin:
        if any(c.isspace() for c in pin):
            raise ValueError("PIN must not contain whitespace")
        return f"{MESH_PREFIX} C pin={pin} {cmd}"
    return f"{MESH_PREFIX} C {cmd}"


def build_mesh_downlink_json(gateway_node: int, car_node: int, channel_index: int, text: str) -> str:
    return json.dumps({
        "from": int(gateway_node),
        "to": int(car_node),
        "channel": int(channel_index),
        "type": "sendtext",
        "payload": text,
    }, separators=(",", ":"))


def parse_mesh_json_envelope(payload: Any, car_node: int | None = None) -> dict | None:
    """Decode a Meshtastic MQTT JSON packet. Returns {'type', 'from', 'text'|'lat','lon'} or None.

    Packets not from car_node (when set) are rejected.
    """
    data = _load(payload)
    if data is None:
        return None
    sender = to_int(data.get("from")) if not isinstance(data.get("from"), bool) else None
    if sender is None:
        return None
    if car_node is not None and sender != car_node:
        return None
    ptype = data.get("type")
    body = data.get("payload")
    if ptype == "text":
        text = body.get("text") if isinstance(body, dict) else body
        if not isinstance(text, str):
            return None
        return {"type": "text", "from": sender, "text": text}
    if ptype == "position":
        if not isinstance(body, dict):
            return None
        lat_i, lon_i = to_int(body.get("latitude_i")), to_int(body.get("longitude_i"))
        out: dict[str, Any] = {"type": "position", "from": sender, "lat": None, "lon": None}
        if lat_i and lon_i:
            out["lat"], out["lon"] = lat_i / 1e7, lon_i / 1e7
        return out
    return {"type": str(ptype), "from": sender}


def mesh_cmd_from_json(payload: str) -> str | None:
    """Translate a v1/v2 JSON command (as built by cmd_*) into a mesh command word."""
    if payload == CONTROL_REBOOT:
        return "reboot"
    data = _load(payload)
    reqs = data.get("requests") if data else None
    if not isinstance(reqs, list):
        return None
    mode = "cool"
    for r in reqs:
        if not isinstance(r, dict):
            continue
        upd = r.get("updateRegister")
        if isinstance(upd, dict) and isinstance(upd.get("value"), list) and len(upd["value"]) > 6:
            mode = {v: k for k, v in HVAC_CODES.items()}.get(upd["value"][6], mode)
        op = r.get("operation")
        if isinstance(op, dict):
            if op.get("airCon") == "off":
                return "off"
            if op.get("airCon") == "on":
                return mode
            if "headLights" in op:
                return f"lights={'on' if op['headLights'] == 'on' else 'off'}"
            if "parkingLights" in op:
                return f"parking={'on' if op['parkingLights'] == 'on' else 'off'}"
    return None


def _mesh_apply_status(self: PhevState, st: dict) -> None:
    self.detected_protocol = "meshtastic"
    if "bat" in st:
        self.battery_percent = st["bat"]
        self.battery_percent_direct = st["bat"] is not None
    if "chg" in st:
        self.charging = st["chg"]
    if "rem" in st:
        self.charge_time_remaining = st["rem"]
    if "hvac" in st:
        self.hvac_operating = st["hvac"]
    if "mode" in st:
        self.hvac_mode = st["mode"]
    if "t" in st:
        self.hvac_time = st["t"]
    if "v12" in st:
        self.battery_12v_mv = st["v12"]
    if "lk" in st:
        self.doors = {**self.doors, "locked": st["lk"]}


def _handle_mesh_envelope(self: PhevState, payload: Any, car_node: int | None = None) -> bool:
    env = parse_mesh_json_envelope(payload, car_node)
    if env is None:
        return False
    self._seen()
    if env["type"] == "text":
        st = parse_mesh_status(env["text"])
        if st is not None:
            _mesh_apply_status(self, st)
            return True
        ack = parse_mesh_ack(env["text"])
        if ack is not None:
            self.detected_protocol = "meshtastic"
            self.last_mesh_ack = ack
            return True
        return True
    if env["type"] == "position" and env["lat"] is not None:
        self.gps_lat, self.gps_lon, self.gps_fix = env["lat"], env["lon"], True
    return True


PhevState.handle_mesh_envelope = _handle_mesh_envelope

