"""Validation for sensor baseline and legacy connectivity payloads."""
import json
import math

SENSORS = {
    "mpu6050": ("accel_x_m_s2", "accel_y_m_s2", "accel_z_m_s2",
                "gyro_x_rad_s", "gyro_y_rad_s", "gyro_z_rad_s"),
    "ina219": ("usb_input_voltage_v", "usb_input_current_ma", "usb_input_power_w"),
}


BRANCH_FIELDS = ("voltage_v", "shunt_voltage_mv", "current_ma", "power_w")


def _finite(value):
    return type(value) in (int, float) and abs(value) <= 1e308 and math.isfinite(value)


def _counter(value):
    return type(value) is int and 0 <= value < 2**63


def _reject_constant(value):
    raise ValueError(f"Invalid JSON number: {value}")


def _json(payload):
    if len(payload) > 8192:
        raise ValueError("Payload too large")
    try:
        body = json.loads(payload.decode("utf-8"), parse_constant=_reject_constant)
        json.dumps(body, allow_nan=False)
        return body
    except (UnicodeError, RecursionError) as exc:
        raise ValueError("Invalid JSON payload") from exc


def validate(device_id, payload):
    body = _json(payload)
    if not isinstance(body, dict) or body.get("device_id") != device_id:
        raise ValueError("Device ID must match the topic")
    simulated = device_id.startswith("ESP32-SIM-")
    if "schema" not in body:
        legacy = body.get("simulated") if simulated else body.get("connectivity_test")
        if legacy is not True or not _counter(body.get("sequence")):
            raise ValueError("Invalid legacy connectivity payload")
        return body
    if body["schema"] != "fieldlink.baseline.v1" or body.get("simulated") is not simulated:
        raise ValueError("Invalid schema or simulator marker")
    if not all(_counter(body.get(key)) for key in ("sequence_number", "uptime_ms")):
        raise ValueError("Invalid sequence number or uptime")
    version = body.get("firmware_version")
    if not isinstance(version, str) or not 1 <= len(version) <= 64:
        raise ValueError("Invalid firmware version")
    rssi = body.get("wifi_rssi_dbm")
    if "wifi_rssi_dbm" not in body or (rssi is not None and (type(rssi) is not int or not -127 <= rssi <= 0)):
        raise ValueError("Invalid RSSI")
    sensors = body.get("sensors")
    if not isinstance(sensors, dict):
        raise ValueError("Sensor availability is required")
    imu_available = sensors.get("imu", sensors.get("mpu6050"))
    if "mpu6050" in sensors and (type(sensors["mpu6050"]) is not bool
                                or sensors["mpu6050"] is not imu_available):
        raise ValueError("Conflicting legacy IMU availability")
    model = body.get("imu_model")
    if model is not None and model not in ("MPU6050", "MPU6500"):
        raise ValueError("Invalid IMU model")
    if model == "MPU6500" and "mpu6050" in sensors:
        raise ValueError("MPU6500 must use generic IMU availability")
    _validate_measurements(body, SENSORS["mpu6050"], imu_available, "motion IMU")
    _validate_measurements(body, SENSORS["ina219"], sensors.get("ina219"), "USB INA219")
    if "sensor_branch_3v3" in body:
        branch = body["sensor_branch_3v3"]
        if not isinstance(branch, dict) or type(branch.get("available")) is not bool:
            raise ValueError("Invalid 3.3 V branch availability")
        if branch.get("trusted") is True and not branch["available"]:
            raise ValueError("Unavailable 3.3 V branch cannot be trusted")
        _validate_measurements(branch, BRANCH_FIELDS, branch.get("trusted"), "3.3 V branch trust")
    return body


def _validate_measurements(body, fields, available, sensor):
    if type(available) is not bool:
        raise ValueError(f"Invalid availability for {sensor}")
    for field in fields:
        if field not in body or (not _finite(body[field]) if available else body[field] is not None):
            raise ValueError(f"Invalid {field}")


def validate_status(device_id, payload):
    if payload.strip().lower() in (b"online", b"offline"):
        return
    body = _json(payload)
    if (not isinstance(body, dict) or body.get("status") not in ("online", "offline")
            or body.get("device_id", device_id) != device_id):
        raise ValueError("Invalid device status")
