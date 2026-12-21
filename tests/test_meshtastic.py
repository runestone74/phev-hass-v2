"""Unit tests for the Meshtastic transport codec (no Home Assistant needed)."""
import importlib.util
import json
import pathlib
import sys
import unittest

_PATH = pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "phev_remote" / "protocol.py"
_spec = importlib.util.spec_from_file_location("phev_protocol_mesh", _PATH)
p = importlib.util.module_from_spec(_spec)
sys.modules["phev_protocol_mesh"] = p
_spec.loader.exec_module(p)

CAR = 0xA1B2C3D4
GW = 0x11223344
FULL = "PHEV S bat=78 chg=1 rem=45 hvac=1 mode=heat t=10 v12=12650 lk=1"


class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


def env(text=None, sender=CAR, ptype="text", payload=None):
    d = {"from": sender, "to": 4294967295, "channel": 1, "type": ptype,
         "sender": "!11223344", "payload": payload if payload is not None else {"text": text}}
    return json.dumps(d)


def mk(timeout=900):
    c = Clock()
    return p.PhevState(offline_timeout_s=timeout, clock=c), c


class NodeIds(unittest.TestCase):
    def test_parse_forms(self):
        self.assertEqual(p.parse_node_id("!a1b2c3d4"), CAR)
        self.assertEqual(p.parse_node_id("!A1B2C3D4"), CAR)
        self.assertEqual(p.parse_node_id("0xa1b2c3d4"), CAR)
        self.assertEqual(p.parse_node_id(str(CAR)), CAR)
        self.assertEqual(p.parse_node_id(CAR), CAR)
        self.assertEqual(p.parse_node_id(" !11223344 "), GW)

    def test_parse_invalid(self):
        for bad in ("", "  ", "!", "!zz", "0x", "abc", "-1", "!1ffffffff", None, True, -5, 2**33, 1.5):
            self.assertIsNone(p.parse_node_id(bad), bad)

    def test_format_roundtrip(self):
        self.assertEqual(p.format_node_id(CAR), "!a1b2c3d4")
        self.assertEqual(p.format_node_id(1), "!00000001")
        self.assertEqual(p.parse_node_id(p.format_node_id(GW)), GW)


class StatusParse(unittest.TestCase):
    def test_full(self):
        self.assertEqual(p.parse_mesh_status(FULL), {
            "bat": 78, "chg": True, "rem": 45, "hvac": True, "mode": "heat",
            "t": 10, "v12": 12650, "lk": True})

    def test_full_fits_lora_budget(self):
        self.assertLess(len(FULL.encode()), 80)

    def test_unknown_battery(self):
        self.assertIsNone(p.parse_mesh_status("PHEV S bat=? chg=0")["bat"])

    def test_extra_keys_and_tokens_ignored(self):
        s = p.parse_mesh_status("PHEV S bat=50 rssi=-90 foo junk =x lk=0")
        self.assertEqual(s, {"bat": 50, "lk": False})

    def test_clamp_and_bad_values(self):
        s = p.parse_mesh_status("PHEV S bat=150 chg=2 mode=turbo rem=abc")
        self.assertEqual(s["bat"], 100)
        self.assertIsNone(s["chg"])
        self.assertIsNone(s["mode"])
        self.assertIsNone(s["rem"])

    def test_not_status(self):
        for bad in ("", "PHEV", "PHEV C heat", "phev S bat=1", "HELLO S bat=1", "PHEV A heat ok", None, 42):
            self.assertIsNone(p.parse_mesh_status(bad), bad)

    def test_bytes(self):
        self.assertEqual(p.parse_mesh_status(b"PHEV S bat=1")["bat"], 1)


class AckParse(unittest.TestCase):
    def test_ok(self):
        self.assertEqual(p.parse_mesh_ack("PHEV A heat ok"), {"cmd": "heat", "ok": True, "error": None})

    def test_err(self):
        self.assertEqual(p.parse_mesh_ack("PHEV A lights=on err=pin"),
                         {"cmd": "lights=on", "ok": False, "error": "pin"})
        self.assertEqual(p.parse_mesh_ack("PHEV A heat err=car")["error"], "car")

    def test_bad(self):
        for bad in ("PHEV A heat", "PHEV A heat maybe", "PHEV S bat=1 x", None):
            self.assertIsNone(p.parse_mesh_ack(bad))


class Commands(unittest.TestCase):
    def test_no_pin(self):
        self.assertEqual(p.build_mesh_command("heat"), "PHEV C heat")
        self.assertEqual(p.build_mesh_command("lights=on", ""), "PHEV C lights=on")
        self.assertEqual(p.build_mesh_command("status", None), "PHEV C status")

    def test_with_pin(self):
        self.assertEqual(p.build_mesh_command("cool", "1234"), "PHEV C pin=1234 cool")
        self.assertEqual(p.build_mesh_command("off", " 9 "), "PHEV C pin=9 off")

    def test_all_commands(self):
        for c in ("heat", "cool", "defrost", "off", "lights=on", "lights=off",
                  "parking=on", "parking=off", "status", "reboot", "sleep"):
            self.assertEqual(p.build_mesh_command(c), f"PHEV C {c}")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            p.build_mesh_command("explode")
        with self.assertRaises(ValueError):
            p.build_mesh_command("heat", "12 34")

    def test_downlink_json(self):
        s = p.build_mesh_downlink_json(GW, CAR, 1, "PHEV C heat")
        self.assertEqual(json.loads(s), {"from": GW, "to": CAR, "channel": 1,
                                         "type": "sendtext", "payload": "PHEV C heat"})
        self.assertNotIn(" ", s.replace("PHEV C heat", ""))

    def test_translate_json_commands(self):
        self.assertEqual(p.mesh_cmd_from_json(p.cmd_hvac("heat")), "heat")
        self.assertEqual(p.mesh_cmd_from_json(p.cmd_hvac("cool")), "cool")
        self.assertEqual(p.mesh_cmd_from_json(p.cmd_hvac("defrost")), "defrost")
        self.assertEqual(p.mesh_cmd_from_json(p.cmd_hvac("off")), "off")
        self.assertEqual(p.mesh_cmd_from_json(p.cmd_headlights(True)), "lights=on")
        self.assertEqual(p.mesh_cmd_from_json(p.cmd_headlights(False)), "lights=off")
        self.assertEqual(p.mesh_cmd_from_json(p.cmd_parking_lights(True)), "parking=on")
        self.assertEqual(p.mesh_cmd_from_json(p.cmd_parking_lights(False)), "parking=off")
        self.assertEqual(p.mesh_cmd_from_json(p.CONTROL_REBOOT), "reboot")
        self.assertIsNone(p.mesh_cmd_from_json("forceota"))
        self.assertIsNone(p.mesh_cmd_from_json('{"requests": 5}'))


class Topics(unittest.TestCase):
    def test_defaults(self):
        self.assertEqual(p.mesh_topics(None, None),
                         {"subscribe": "msh/EU_868/2/json/phev/#", "publish": "msh/EU_868/2/json/mqtt/"})

    def test_custom(self):
        t = p.mesh_topics("msh/US/", "/car/")
        self.assertEqual(t["subscribe"], "msh/US/2/json/car/#")
        self.assertEqual(t["publish"], "msh/US/2/json/mqtt/")


class Envelope(unittest.TestCase):
    def test_text(self):
        self.assertEqual(p.parse_mesh_json_envelope(env(FULL), CAR),
                         {"type": "text", "from": CAR, "text": FULL})

    def test_filter_other_node(self):
        self.assertIsNone(p.parse_mesh_json_envelope(env(FULL, sender=GW), CAR))

    def test_accept_any_when_blank(self):
        self.assertIsNotNone(p.parse_mesh_json_envelope(env(FULL, sender=GW), None))

    def test_position(self):
        e = p.parse_mesh_json_envelope(env(ptype="position", payload={
            "latitude_i": 593293230, "longitude_i": 180685810, "altitude": 20}), CAR)
        self.assertAlmostEqual(e["lat"], 59.329323)
        self.assertAlmostEqual(e["lon"], 18.068581)

    def test_position_zero(self):
        e = p.parse_mesh_json_envelope(env(ptype="position", payload={"latitude_i": 0, "longitude_i": 5}), CAR)
        self.assertIsNone(e["lat"])

    def test_malformed(self):
        for bad in ("", "not json", "[]", "{}", '{"from": "x", "type": "text"}',
                    '{"from": true, "type": "text", "payload": {"text": "a"}}',
                    json.dumps({"from": CAR, "type": "text", "payload": {"text": 5}}),
                    json.dumps({"from": CAR, "type": "position", "payload": "x"}), b"\xff\xfe"):
            self.assertIsNone(p.parse_mesh_json_envelope(bad, CAR), bad)

    def test_other_type_passthrough(self):
        e = p.parse_mesh_json_envelope(json.dumps({"from": CAR, "type": "telemetry", "payload": {}}), CAR)
        self.assertEqual(e["type"], "telemetry")


class StateIntegration(unittest.TestCase):
    def test_status_populates_same_fields(self):
        s, _ = mk()
        self.assertTrue(s.handle_mesh_envelope(env(FULL), CAR))
        self.assertEqual(s.protocol, "meshtastic")
        self.assertEqual(s.battery_percent, 78)
        self.assertTrue(s.battery_percent_direct)
        self.assertTrue(s.charging)
        self.assertEqual(s.charge_time_remaining, 45)
        self.assertTrue(s.hvac_operating)
        self.assertEqual(s.hvac_mode, "heat")
        self.assertEqual(s.hvac_time, 10)
        self.assertEqual(s.battery_12v_volts, 12.65)
        self.assertTrue(s.doors["locked"])
        self.assertTrue(s.available)

    def test_unknown_battery_clears(self):
        s, _ = mk()
        s.handle_mesh_envelope(env(FULL), CAR)
        s.handle_mesh_envelope(env("PHEV S bat=?"), CAR)
        self.assertIsNone(s.battery_percent)
        self.assertEqual(s.hvac_mode, "heat")  # partial frames keep other fields

    def test_position_updates_gps(self):
        s, _ = mk()
        s.handle_mesh_envelope(env(ptype="position", payload={"latitude_i": 593293230, "longitude_i": 180685810}), CAR)
        self.assertTrue(s.gps_fix)
        self.assertAlmostEqual(s.gps_lat, 59.329323)

    def test_ack_recorded(self):
        s, _ = mk()
        self.assertTrue(s.handle_mesh_envelope(env("PHEV A heat err=pin"), CAR))
        self.assertEqual(s.last_mesh_ack, {"cmd": "heat", "ok": False, "error": "pin"})

    def test_other_node_ignored(self):
        s, _ = mk()
        self.assertFalse(s.handle_mesh_envelope(env(FULL, sender=GW), CAR))
        self.assertIsNone(s.battery_percent)
        self.assertFalse(s.available)

    def test_availability_timeout(self):
        s, c = mk(timeout=900)
        s.handle_mesh_envelope(env("hello from car"), CAR)  # any packet refreshes last_seen
        self.assertTrue(s.available)
        c.t += 901
        self.assertFalse(s.available)
        s.handle_mesh_envelope(env(ptype="telemetry", payload={}), CAR)
        self.assertTrue(s.available)

    def test_malformed_does_not_raise(self):
        s, _ = mk()
        self.assertFalse(s.handle_mesh_envelope("garbage", CAR))
        self.assertFalse(s.available)


if __name__ == "__main__":
    unittest.main()
