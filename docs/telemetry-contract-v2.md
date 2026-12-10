# Telemetry contract v2 — proposal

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
  "motion": {"ax_q": [0], "ay_q": [0], "az_q": [1000]},
  "power": {"vbat_v": null, "ina_bus_v": null, "ina_current_ma": null, "measurement_side": "unknown"},
  "link": {"rssi_dbm": null},
  "events": [],
  "integrity": {"algorithm": "none", "tag": null}
}
```

Rules: sequence is monotonic per device; units and scale are mandatory for quantized fields; absent measurements are `null`, never fabricated; reconstructed values must carry provenance and reference sequence; `measurement_side` must identify battery-side, boost-rail, or unknown. The JSON shape is not an AES-GCM packet layout. A future authenticated envelope needs an explicit packet version, key ID, nonce, ciphertext and GCM tag, with replay-window rules.
