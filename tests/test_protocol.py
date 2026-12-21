"""Unit tests for the pure protocol module (no Home Assistant needed)."""
import importlib.util
import json
import pathlib
import sys
import unittest

_PATH = pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "phev_remote" / "protocol.py"
_spec = importlib.util.spec_from_file_location("phev_protocol", _PATH)
p = importlib.util.module_from_spec(_spec)
sys.modules["phev_protocol"] = p
_spec.loader.exec_module(p)


class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


def state(**kw):
    clock = kw.pop("clock", Clock())
    return p.PhevState(clock=clock, **kw), clock


def ev29(raw):
    return json.dumps({"responses": [{"updatedRegister": {"register": 29, "data": [raw]}}]})


class TestTopics(unittest.TestCase):
    def test_default_and_trailing_slash(self):
        self.assertEqual(p.topics("/ttgo/devices/", "demo")["status"], "/ttgo/devices/demo/status")
        self.assertEqual(p.topics(None, "demo")["control"], "/ttgo/devices/demo/control")
        self.assertEqual(p.normalize_prefix("car//"), "car")


class TestRegister29(unittest.TestCase):
    def test_bounds_ignored(self):
        for raw in (0, 5, 95, 120, -1, None, "x"):
            self.assertIsNone(p.register29_battery(raw), raw)

    def test_valid_values(self):
        self.assertEqual(p.register29_battery(6), 0)
        self.assertEqual(p.register29_battery(50), int(50 * 1.1364 - 6.8182))
        self.assertEqual(p.register29_battery(94), 100)  # 100.0 clamped
        self.assertEqual(p.register29_battery("60"), int(60 * 1.1364 - 6.8182))

    def test_events_sets_battery(self):
        s, _ = state()
        self.assertTrue(s.handle_events(ev29(50)))
        self.assertEqual(s.battery_percent, 50)
        s.handle_events(ev29(5))
        self.assertEqual(s.battery_percent, 50)

    def test_direct_percent_wins(self):
        s, _ = state()
        s.handle_status(json.dumps({"schemaVersion": 2, "status": {"battery": {"percent": 77}}}))
        s.handle_events(ev29(50))
        self.assertEqual(s.battery_percent, 77)

    def test_ack_register(self):
        s, _ = state()
        s.handle_events(json.dumps({"responses": [{"updateRegisterAck": {"register": 2}}]}))
        self.assertEqual(s.last_ack_register, 2)


V1_STATUS = {"status": {"battery": {"chargeTimeRemaining": 42, "charging": "true"},
                        "dateSync": "2026-01-01T12:00:00Z",
                        "hvac": {"operating": True, "mode": "heat", "time": 10}}}


class TestV1Status(unittest.TestCase):
    def test_parse(self):
        s, _ = state()
        self.assertTrue(s.handle_status(json.dumps(V1_STATUS)))
        self.assertEqual(s.charge_time_remaining, 42)
        self.assertTrue(s.charging)
        self.assertEqual(s.date_sync, "2026-01-01T12:00:00Z")
        self.assertTrue(s.hvac_operating)
        self.assertEqual(s.hvac_mode, "heat")
        self.assertEqual(s.hvac_time, 10)
        self.assertEqual(s.protocol, "v1")
        self.assertIsNone(s.battery_percent)

    def test_numeric_and_string_values(self):
        s, _ = state()
        s.handle_status({"status": {"battery": {"charging": "false"},
                                    "hvac": {"operating": "0", "mode": 3}}})
        self.assertFalse(s.charging)
        self.assertFalse(s.hvac_operating)
        self.assertEqual(s.hvac_mode, "defrost")
        s.handle_status(b'{"status":{"hvac":{"mode":"1"}}}')
        self.assertEqual(s.hvac_mode, "cool")


V2_STATUS = {"schemaVersion": 2, "status": {
    "battery": {"percent": 81, "charging": False, "chargeTimeRemaining": 0},
    "battery12vMv": 12650,
    "modem": {"rssiDbm": -78, "rat": "lte", "operator": "TestNet"},
    "doors": {"frontLeft": True, "frontRight": False, "rearLeft": False, "rearRight": False,
              "hood": False, "trunk": True, "locked": False},
    "lights": {"headlights": True, "parking": False, "hazard": False, "interior": True},
    "gps": {"lat": 59.33, "lon": 18.06, "accuracyM": 7.5, "fix": True}}}


class TestV2Status(unittest.TestCase):
    def test_parse(self):
        s, _ = state()
        s.handle_status(json.dumps(V2_STATUS))
        self.assertEqual(s.protocol, "v2")
        self.assertEqual(s.battery_percent, 81)
        self.assertEqual(s.battery_12v_mv, 12650)
        self.assertEqual(s.battery_12v_volts, 12.65)
        self.assertEqual(s.modem_rssi_dbm, -78)
        self.assertEqual(s.modem_rat, "LTE")
        self.assertEqual(s.modem_operator, "TestNet")
        self.assertTrue(s.doors["frontLeft"])
        self.assertTrue(s.doors["trunk"])
        self.assertFalse(s.doors["locked"])
        self.assertTrue(s.lights["headlights"])
        self.assertTrue(s.lights["interior"])
        self.assertTrue(s.gps_fix)
        self.assertAlmostEqual(s.gps_lat, 59.33)
        self.assertEqual(s.gps_accuracy_m, 7.5)

    def test_v2_object_detection(self):
        s, _ = state()
        s.handle_status({"v2": {}, "status": {}})
        self.assertEqual(s.detected_protocol, "v2")

    def test_percent_clamped(self):
        s, _ = state()
        s.handle_status({"schemaVersion": 2, "status": {"battery": {"percent": 140}}})
        self.assertEqual(s.battery_percent, 100)

    def test_gps_without_fix(self):
        s, _ = state()
        s.handle_status({"schemaVersion": 2, "status": {"gps": {"lat": 1, "lon": 2, "fix": False}}})
        self.assertFalse(s.gps_fix)
        s.handle_status({"schemaVersion": 2, "status": {"gps": {"fix": True}}})
        self.assertFalse(s.gps_fix)

    def test_forced_mode(self):
        s, _ = state(protocol_mode="v1")
        s.handle_status(json.dumps(V2_STATUS))
        self.assertEqual(s.protocol, "v1")
        self.assertEqual(s.detected_protocol, "v2")


class TestAvailability(unittest.TestCase):
    def test_nothing_seen_is_offline(self):
        s, _ = state()
        self.assertFalse(s.available)

    def test_synthetic_timeout(self):
        s, clock = state(offline_timeout_s=600)
        s.handle_status(json.dumps(V1_STATUS))
        self.assertTrue(s.available)
        clock.t += 600
        self.assertTrue(s.available)
        clock.t += 1
        self.assertFalse(s.available)
        s.handle_version("1.0.0")
        self.assertTrue(s.available)

    def test_native_lwt(self):
        s, clock = state(offline_timeout_s=10)
        s.handle_availability(b"online")
        self.assertTrue(s.available)
        self.assertEqual(s.protocol, "v2")
        clock.t += 10000
        self.assertTrue(s.available)  # LWT overrides timeout
        s.handle_status(json.dumps(V2_STATUS))
        s.handle_availability("offline")
        self.assertFalse(s.available)

    def test_bad_lwt(self):
        s, _ = state()
        self.assertFalse(s.handle_availability("maybe"))
        self.assertIsNone(s.native_availability)


def _on(code):
    return {"requests": [{"updateRegister": {"register": 2, "value":
            [0, 0, 255, 255, 255, 255, code, 255, 255, 255, 255, 255, 255, 255, 255]}},
            {"operation": {"airCon": "on"}}]}


class TestCommands(unittest.TestCase):
    def test_hvac(self):
        self.assertEqual(json.loads(p.cmd_hvac("cool")), _on(33))
        self.assertEqual(json.loads(p.cmd_hvac("heat")), _on(34))
        self.assertEqual(json.loads(p.cmd_hvac("defrost")), _on(35))
        self.assertEqual(p.cmd_hvac("off"), '{"requests":[{"operation":{"airCon":"off"}}]}')
        with self.assertRaises(ValueError):
            p.cmd_hvac("turbo")

    def test_exact_cool_string(self):
        self.assertEqual(p.cmd_hvac("cool"),
                         '{"requests":[{"updateRegister":{"register":2,"value":'
                         '[0,0,255,255,255,255,33,255,255,255,255,255,255,255,255]}},'
                         '{"operation":{"airCon":"on"}}]}')

    def test_lights(self):
        self.assertEqual(p.cmd_headlights(True), '{"requests":[{"operation":{"headLights":"on"}}]}')
        self.assertEqual(p.cmd_headlights(False), '{"requests":[{"operation":{"headLights":"off"}}]}')
        self.assertEqual(p.cmd_parking_lights(True), '{"requests":[{"operation":{"parkingLights":"on"}}]}')
        self.assertEqual(p.cmd_parking_lights(False), '{"requests":[{"operation":{"parkingLights":"off"}}]}')

    def test_control(self):
        self.assertEqual(p.CONTROL_REBOOT, "")
        self.assertEqual(p.CONTROL_FORCE_OTA, "forceota")


class TestResilience(unittest.TestCase):
    def test_malformed(self):
        s, _ = state()
        for bad in ("{not json", "", "[]", "null", "42", b"\xff\xfe", None):
            self.assertFalse(s.handle_status(bad))
            self.assertFalse(s.handle_events(bad))
        self.assertEqual(s.parse_errors, 14)
        self.assertIsNone(s.last_seen)

    def test_missing_keys(self):
        s, _ = state()
        for ok in ({}, {"status": None}, {"status": {"battery": "x", "hvac": [], "modem": 5}},
                   {"responses": []}, {"responses": ["x"]},
                   {"responses": [{"updatedRegister": {"register": 29}}]},
                   {"responses": [{"updatedRegister": {"register": 29, "data": []}}]}):
            self.assertTrue(s.handle_status(ok))
            self.assertTrue(s.handle_events(ok))
        self.assertIsNone(s.battery_percent)
        self.assertEqual(s.protocol, "v1")

    def test_weird_types(self):
        s, _ = state()
        s.handle_status({"status": {"battery": {"chargeTimeRemaining": "abc", "charging": "maybe"},
                                    "hvac": {"mode": "warp", "time": True}}})
        self.assertIsNone(s.charge_time_remaining)
        self.assertIsNone(s.charging)
        self.assertIsNone(s.hvac_mode)
        self.assertIsNone(s.hvac_time)


if __name__ == "__main__":
    unittest.main()
