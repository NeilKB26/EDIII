# Fieldlink ESP32 sensor acquisition repair

## What the evidence established

The reported scanner found `0x40` and `0x68`. The working Arduino IDE sketch, `sketch_dec11a.ino`, selects each register with `endTransmission(false)`, then asks for two bytes with a final STOP. The reported MPU word `0x7000` contains WHO_AM_I `0x70` in its first byte. The INA219 test returned configuration `0x399F`.

The original MPU path used a standalone STOP-ended register select and requested one identity byte. The reported Wire code 4 occurred at the select, before the MPU's ID or returned-byte count could be examined. The original INA219 path already tried a repeated START first and then a STOP fallback. On ESP32 Wire, the initial no-STOP call queues the select. Its zero return, followed by zero received bytes, shows that the combined read delivered no data. It does not identify which part of the transfer failed. No second firmware task or Wi-Fi event callback directly owns Wire. These findings explain where each failure occurred. The old INA219 failure's precise electrical or driver cause remains undetermined. [ESP32 Wire 2.0.17 implementation](https://github.com/espressif/arduino-esp32/blob/2.0.17/libraries/Wire/src/Wire.cpp)

## Changes

- [fieldlink_esp32.ino](firmware/fieldlink_esp32/fieldlink_esp32.ino) starts Wire at 50 kHz on GPIO21/GPIO22. The first probe runs after the same 1.5 s startup delay as the diagnostic, before Wi-Fi startup. Subsequent sensor reprobes reuse the initialized bus.
- Both devices use the diagnostic's repeated-START sequence with a final STOP. The helper validates queued writes and exact receive and buffer counts, and discards short reads. Register writes end with STOP.
- The MPU at `0x68` probes `0x75` using the diagnostic's two-byte read and checks the first byte for MPU6500 `0x70` or MPU6050 `0x68`. It retains ?2 g and ?250?/s, the 14-byte sample and existing SI conversions.
- INA219 at `0x40` checks configuration and programs calibration `0x1000` for the nominal 0.1 ? shunt at 0.1 mA/count. It checks that calibration remains set and reads bus, signed shunt and signed current registers after conversion readiness. Overflow or failed reads leave the sample unavailable. Branch power uses load-side voltage multiplied by branch current. The existing trust gate keeps unverified branch numbers null. The USB-input fields remain null on this topology. [TI INA219 datasheet](https://www.ti.com/lit/ds/symlink/ina219.pdf)
- [Firmware README](firmware/fieldlink_esp32/README.md) documents the INA219 calibration and scale. The wiring, GPIO assignments, device ID, MQTT topics and baseline schema are the existing Fieldlink configuration.

## Verification

- **Final compilation passed.** Arduino CLI 1.6.0, installed Espressif core 4.0.0, target `esp32:esp32:esp32`. Flash 1,002,557 bytes (76%). Global RAM 51,584 bytes (15%). The already configured build header was used without printing its secrets.
- **Final hosted I?C mock passed.** It exercised repeated START and final STOP, a single 50 kHz bus initialization, both IMU identities, signed SI samples, short reads, INA219 calibration, readiness, overflow, signed and zero current, and keeping INA219 active when the IMU probe fails.
- **Physical diagnostic sketch confirmed both devices.** I inspected the Arduino IDE Serial Monitor on COM10 and observed the independent diagnostic output below.
- **Repaired physical firmware upload blocked.** esptool and the native Windows serial API returned `Access is denied` for COM10 after the user closed Serial Monitor. The IDE firmware window could not be activated while Windows automation was detecting user input. Fresh firmware serial output, motion under manual movement, new physical backend ingestion and dashboard updates are unverified.
- **Backend baseline.** The existing API responded and reported MQTT connected. It returned the historical ESP32-001 payload below, with null readings. This is evidence of earlier ingestion only.

Observed Arduino IDE Serial Monitor excerpt from the independent diagnostic:

```text
Total devices found: 2
FIELDLINK SENSOR REGISTER TEST
Testing MPU6500 at 0x68:
WHO_AM_I register: 0x7000
MPU6500 ID VERIFIED
Testing INA219 at 0x40:
Configuration register: 0x399F
INA219 REGISTER READ SUCCESS
```

## Physical retest commands

From the repository root, use the registered ESP32 port shown by `board list`:

```powershell
$cli = Join-Path $env:LOCALAPPDATA 'Programs/ArduinoCLI/arduino-cli.exe'
& $cli board list
$espPort = 'COM10' # Use only after confirming this is the ESP32 adapter
$build = Join-Path ([IO.Path]::GetTempPath()) 'fieldlink-sensor-acquisition'
& $cli compile --fqbn esp32:esp32:esp32 --build-path $build firmware/fieldlink_esp32
if ($LASTEXITCODE -eq 0) {
    & $cli upload --fqbn esp32:esp32:esp32 --port $espPort --input-dir $build firmware/fieldlink_esp32
}
& $cli monitor --port $espPort --config baudrate=115200
```

Expected diagnostics for a healthy run, with measurement values omitted:

```text
I2C: initializing SDA=21 SCL=22 target=50000 Hz
I2C: clock 50000 Hz, bus initialized
Motion IMU: WHO_AM_I=0x70, model=MPU6500
Motion IMU: wake-up register 0x6B OK
INA219 reg 0x00: repeated START, bytes=2 raw=0x399F
INA219 reg 0x05: repeated START, bytes=2 raw=0x1000
MPU6500: availability true
MPU6500: read OK; accel m/s^2 [?] ; gyro rad/s [?]
INA219 3.3V sensor branch: availability true
INA219 3.3V sensor branch (diagnostic estimate, assumes 0.1 ohm): bus ? V, shunt ? mV, current ? mA, load power ? W
```

Tilt and rotate the board while observing multiple samples. Compare branch measurements with a reference meter before enabling the INA219 trust flag. With the backend and broker running, inspect the latest physical reading and then open Live Monitor and Motion Analysis.

```powershell
$history = Invoke-RestMethod 'http://127.0.0.1:8000/api/telemetry/history?device_id=ESP32-001&limit=5'
$history.readings | Select-Object received_at, payload | ConvertTo-Json -Depth 6
```

## Captured physical MQTT payload

This credential-free payload was stored by the backend at `2026-12-11T03:44:52.019+00:00` before the repaired firmware could be uploaded. The null values are the recorded values.

```json
{
  "schema": "fieldlink.baseline.v1",
  "device_id": "ESP32-001",
  "simulated": false,
  "sequence_number": 237,
  "uptime_ms": 1248542,
  "firmware_version": "1.0.0",
  "wifi_rssi_dbm": -40,
  "imu_model": "MPU6500",
  "sensors": {"imu": false, "ina219": false},
  "accel_x_m_s2": null,
  "accel_y_m_s2": null,
  "accel_z_m_s2": null,
  "gyro_x_rad_s": null,
  "gyro_y_rad_s": null,
  "gyro_z_rad_s": null,
  "usb_input_voltage_v": null,
  "usb_input_current_ma": null,
  "usb_input_power_w": null,
  "sensor_branch_3v3": {
    "available": false, "trusted": false, "voltage_v": null,
    "shunt_voltage_mv": null, "current_ma": null, "power_w": null
  }
}
```

All repository changes remain in the working tree.
