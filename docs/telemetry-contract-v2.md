# Telemetry contract v2 — proposal

The live pipeline uses [baseline v1](telemetry-baseline-v1.md).

This is a proposal for review, not a deployed decoder or firmware format. MQTT topic remains `devices/{device_id}/telemetry`; payload is UTF-8 JSON in this initial contract. Encrypted binary encoding is deferred until the firmware packet layout, key provisioning and nonce persistence are defined.

```json
{
  "v": 2,
  "device_id": "ESP32-001",
  "seq": 1,
  "uptime_ms": 1000,
  "provenance": "measured|simulated|reconstructed",
  "tier": 0,
  "quantization": {"bits": 16, "scale": 0.001, "zero": 0, "units": "m/s^2"},
  "sample_count": 1,
  "motion": {"ax_q": [0], "ay_q": [0], "az_q": [1000], "complexity": null, "jerk_m_s3": null},
  "power": {"usb_input_voltage_v": null, "usb_input_current_ma": null, "usb_input_power_w": null},
  "link": {"rssi_dbm": null},
  "events": [],
  "integrity": {"algorithm": "none", "tag": null}
}
```

Rules: sequence is monotonic per device; units and scale are mandatory for quantized fields; absent measurements are `null`, never fabricated; reconstructed values must carry provenance and reference sequence; USB input fields describe the monitored load downstream of the INA219 shunt. Voltage is the VIN- bus voltage, current is in milliamperes, and power is in watts (voltage times current in amperes). Populate these fields only with verified USB input measurements. The USB rail does not expose internal cell voltage or state of charge. Motion complexity remains null until a metric is defined. Jerk is expressed in m/s^3 when available. Motion complexity, jerk, RSSI, and measured USB input power can feed future adaptive control. The JSON shape is not an AES-GCM packet layout. A future authenticated envelope needs an explicit packet version, key ID, nonce, ciphertext and GCM tag, with replay-window rules.
