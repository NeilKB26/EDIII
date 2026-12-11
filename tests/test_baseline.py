import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import main, mqtt_client
from backend.device_manager import devices
from backend.telemetry_baseline import SENSORS, validate
from backend.telemetry_store import TelemetryStore


def packet():
    return {
        "schema": "fieldlink.baseline.v1", "device_id": "ESP32-001",
        "simulated": False, "sequence_number": 1, "uptime_ms": 2000,
        "firmware_version": "1.0.0", "wifi_rssi_dbm": -45,
        "sensors": {"mpu6050": True, "ina219": False},
        **dict.fromkeys(SENSORS["mpu6050"], 0.25),
        **dict.fromkeys(SENSORS["ina219"]),
    }


class BaselineTest(unittest.TestCase):
    def test_validation(self):
        valid = packet()
        self.assertEqual(validate("ESP32-001", json.dumps(valid).encode()), valid)
        for change in ({"accel_x_m_s2": float("nan")}, {"usb_input_power_w": 0},
                       {"simulated": True}, {"sequence_number": True}, {"device_id": "other"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate("ESP32-001", json.dumps({**valid, **change}).encode())

    def test_legacy_connectivity_publishers(self):
        for device_id, marker in (("ESP32-001", "connectivity_test"),
                                  ("ESP32-SIM-001", "simulated")):
            with self.subTest(device_id=device_id):
                legacy = {"device_id": device_id, "sequence": 1, marker: True}
                self.assertEqual(validate(device_id, json.dumps(legacy).encode()), legacy)

    def test_optional_imu_identity_and_legacy_simulator(self):
        for model in ("MPU6050", "MPU6500", None):
            body = {**packet(), "sensors": {"imu": True, "ina219": False}, "imu_model": model}
            with self.subTest(model=model):
                self.assertEqual(validate(body["device_id"], json.dumps(body).encode()), body)
        for model, flags in (
            ("MPU9999", {"imu": True}),
            ("MPU6500", {"mpu6050": True}),
            ("MPU6050", {"imu": True, "mpu6050": False}),
            ("MPU6050", {"imu": False}),
        ):
            body = {**packet(), "imu_model": model, "sensors": {**flags, "ina219": False}}
            with self.subTest(model=model, flags=flags), self.assertRaises(ValueError):
                validate(body["device_id"], json.dumps(body).encode())
        simulated = {**packet(), "device_id": "ESP32-SIM-001", "simulated": True}
        simulated["sensors"]["mpu6050"] = False
        simulated.update(dict.fromkeys(SENSORS["mpu6050"]))
        self.assertEqual(validate("ESP32-SIM-001", json.dumps(simulated).encode()), simulated)

    def test_ina219_unavailable_versus_zero(self):
        body = packet()
        fields = ("voltage_v", "shunt_voltage_mv", "current_ma", "power_w")
        branch = {"available": False, "trusted": False, **dict.fromkeys(fields)}
        body["sensor_branch_3v3"] = branch
        self.assertEqual(validate("ESP32-001", json.dumps(body).encode()), body)
        branch["current_ma"] = 0
        with self.assertRaises(ValueError):
            validate("ESP32-001", json.dumps(body).encode())
        branch.update({"available": True, "trusted": True, **dict.fromkeys(fields, 0)})
        self.assertEqual(validate("ESP32-001", json.dumps(body).encode()), body)
        branch["available"] = False
        with self.assertRaises(ValueError):
            validate("ESP32-001", json.dumps(body).encode())

    def test_mqtt_callback_rest_storage_websocket(self):
        def receive(suffix, payload):
            mqtt_client.mqtt_service._on_message(None, None, SimpleNamespace(
                topic=f"devices/ESP32-001/{suffix}", payload=payload,
            ))

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.sqlite3"
            store = TelemetryStore(path)
            with (patch.object(main, "store", store), patch.object(mqtt_client, "store", store),
                  patch.object(mqtt_client.mqtt_service, "configured", False),
                  TestClient(main.app) as client, client.websocket_connect("/ws") as ws):
                self.assertEqual(ws.receive_json()["type"], "snapshot")
                previous_invalid = devices.snapshot()["invalid_messages"]
                receive("telemetry", b"{invalid")
                self.assertEqual(ws.receive_json()["invalid_messages"], previous_invalid + 1)
                self.assertEqual(client.get("/api/telemetry/history").json(), {"readings": []})
                receive("telemetry", json.dumps(packet()).encode())
                self.assertEqual(ws.receive_json()["message"]["payload"], packet())
                self.assertEqual(ws.receive_json()["type"], "activity")
                self.assertEqual(client.get("/api/devices/ESP32-001").json()["status"], "online")
                self.assertEqual(client.get("/api/messages/latest").json()["message"]["payload"], packet())
                self.assertEqual(client.get("/api/health").json()["invalid_messages"], previous_invalid + 1)
                history = client.get("/api/telemetry/history?device_id=ESP32-001&limit=1").json()["readings"]
                self.assertEqual(history[0]["payload"], packet())
                self.assertEqual(TelemetryStore(path).baseline_history(None, 1, None), history)
                self.assertEqual(client.get("/api/telemetry/history?before_id=1").json()["readings"], [])
                self.assertEqual(client.get(f"/api/telemetry/history?before_id={2**63}").status_code, 422)
                receive("status", b'{"status":"offline"}')
                self.assertEqual(ws.receive_json()["device"]["status"], "offline")
