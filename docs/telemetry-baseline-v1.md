# Live telemetry baseline v1

MQTT telemetry topic is `devices/{device_id}/telemetry`. Status topic is `devices/{device_id}/status`. Use retained JSON status bodies `{"status":"online"}` and `{"status":"offline"}` for the Last Will. An optional status device ID must match the topic.

```json
{
  "schema": "fieldlink.baseline.v1",
  "device_id": "ESP32-001",
  "simulated": false,
  "sequence_number": 1,
  "uptime_ms": 5000,
  "firmware_version": "1.0.0",
  "wifi_rssi_dbm": -60,
  "sensors": {"imu": false, "ina219": false},
  "accel_x_m_s2": null,
  "accel_y_m_s2": null,
  "accel_z_m_s2": null,
  "gyro_x_rad_s": null,
  "gyro_y_rad_s": null,
  "gyro_z_rad_s": null,
  "usb_input_voltage_v": null,
  "usb_input_current_ma": null,
  "usb_input_power_w": null
}
```

UTF-8 JSON packets are limited to 8192 bytes. The device ID must match the topic. Simulator IDs start with ESP32-SIM- and have simulated set to true. Uptime and sequence are nonnegative signed-64-bit integers. Firmware version is a string of 1–64 characters. RSSI is an integer from -127 through 0 or null. Each sensor flag is boolean. Its fields are all finite numbers when available and all null when unavailable. Acceleration includes gravity. USB voltage is load-side bus voltage, current is shunt current, and power is their product with current in amperes.

Motion uses the boolean `sensors.imu`. An optional top-level `imu_model` identifies `MPU6050` or `MPU6500` after a successful identity check. Omit it when unknown, or supply null. Existing packets can use `sensors.mpu6050` in place of `sensors.imu`. When both appear they must agree, and an identified MPU6500 must use the generic flag alone. The six motion fields retain their names and units.

On hardware where the INA219 measures the 3.3 V sensor branch, `sensors.ina219` remains false and the three USB input fields stay null. The optional `sensor_branch_3v3` object carries boolean `available` and `trusted` flags. Its `voltage_v`, `shunt_voltage_mv`, `current_ma`, and `power_w` fields are null until the device has both a successful read and verified branch calibration. An unavailable branch cannot be trusted. Numeric zero remains valid for trusted samples. Older dashboards can ignore this object.

Legacy connectivity payloads with device_id, sequence and their original connectivity_test or simulated marker remain accepted. Invalid packets are counted and leave accepted telemetry state and history intact. The experimental telemetry v2 protocol remains separate.

The [RACT archive](ract-architecture.md) captures accepted MQTT bytes before JSON parsing and leaves this firmware payload unchanged.

Use `GET /api/telemetry/history?device_id=ESP32-001&limit=100`. Omit device_id for all devices. Responses contain a readings array with id, device_id, topic, received_at and payload, newest first. Use before_id with the smallest previous ID to page backward.
