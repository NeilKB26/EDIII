# Fieldlink sensor identification and register-read handoff

## Confirmed IMU defect

The physical board answered at I2C slave address `0x68`, and register `0x75` returned `0x70`. That is the documented MPU6500 identity. The previous sketch required `0x68` as the identity and returned before wake-up or sampling, which left all six values null. The address on the shared bus stays `0x68`.

The sketch now recognizes identity `0x68` as MPU6050 and `0x70` as MPU6500. Other identities stay unavailable. Both models use wake-up register `0x6B`, axis enables at `0x6C`, gyro range at `0x1B`, accel range at `0x1C`, and the 14-byte sample beginning at `0x3B` with gyro output at `0x43`. The chosen ±2 g and ±250 degrees/s ranges use 16,384 counts/g and 131 counts/(degree/s). The existing STOP-separated direct MPU burst remains in use. [MPU6500 register map](https://www.ic-components.jp/files/5b/MPU-6500.pdf) · [MPU6500 product specification](https://studylib.net/doc/18677398/mpu-6500-datasheet---shop-the-invensense-store) · [MPU6050 register map](https://invensense.tdk.com/wp-content/uploads/2015/02/MPU-6000-Register-Map.pdf)

## INA219 failure and repair

A configuration readback of `0x399F` confirms a register transfer and continuous 12-bit shunt/bus conversion configuration. It does not establish that a subsequent measurement transfer completed. The prior sketch relied on a single transfer method, short-circuited the shunt read when the bus read failed, and reported both failures under the same message. It only delayed after a configuration write, and it did not test conversion readiness. The exact physical cause of the reported read failure remains unconfirmed.

The new path waits after validating configuration, uses a repeated START as its primary read, and falls back to a STOP-separated transfer on failure. It attempts bus register `0x02` and shunt register `0x01` independently. Serial reports the register, transaction type, transmit status, byte count, and raw big-endian word or `raw=unavailable`. On ESP32 Arduino core 2.x, repeated-start TX=0 means the register-select was queued. The returned byte count establishes whether the combined transfer delivered data. The firmware checks the conversion-ready bit with bounded polling and rejects overflow. Bus counts scale at 4 mV and the signed shunt word at 10 µV. Both register reads must succeed for branch availability. [TI INA219 datasheet](https://www.ti.com/lit/ds/symlink/ina219.pdf)

INA219 stays at `0x40`, with its logic supply on upstream 3.3 V and the motion breakout on the downstream VIN- node. GPIO21/GPIO22 and the 50 kHz clock remain shared. An INA219 failure leaves the motion acquisition path active. The ignored local `INA219_WIRING_VERIFIED` remains false. Serial current and power use a nominal 0.1 Ω estimate. No measurement represents total ESP32 energy.

## Telemetry and files

- `firmware/fieldlink_esp32/fieldlink_esp32.ino` adds identity detection, the register repair and diagnostics, and model-aware motion telemetry.
- `backend/telemetry_baseline.py` accepts generic `sensors.imu` and optional `imu_model`, preserves legacy `sensors.mpu6050` payloads, and validates that unavailable/untrusted branch numbers are null. A trusted numeric zero passes. Existing simulator messages remain accepted.
- `frontend/script.js` shows the detected model and identifies INA219 branch availability and trust. The USB input card continues to use the original USB fields, which stay null on this hardware.
- `docs/telemetry-baseline-v1.md`, `firmware/fieldlink_esp32/README.md`, `EDIII_HARDWARE_BASELINE_V2.md`, and `docs/architecture.md` describe both IMU models and the 3.3 V measurement boundary.
- `tests/test_baseline.py` adds model/identity compatibility and unavailable versus genuine zero checks. Wi-Fi state, MQTT auth, device ID, topics, broker settings, SQLite behavior and credentials were preserved.

## Test results

| Check | Result |
| --- | --- |
| Arduino CLI, ESP32 core 2.0.17, `esp32:esp32:esp32` | Passed. 759,229 bytes flash (57%) and 45,224 bytes global RAM (13%). Build used the example header. |
| Python baseline and integration suite | Five tests passed, including legacy simulator support, model validation, unavailable versus zero, REST, SQLite, and WebSocket delivery. |
| Mocked I2C test of firmware routines | Passed both identities, unsupported identity rejection, all six signed axes, INA219 configuration, STOP fallback, signed and zero shunt readings, conversion-ready and overflow rejection, and independent register attempts. |
| Dashboard and syntax | JavaScript syntax passed. A mocked DOM check rendered MPU6500 with diagnostic-only INA219 and preserved the legacy MPU6050 label. |
| Physical hardware | The physical serial evidence is from the prior firmware. The updated firmware was not uploaded and sensor recovery is unverified. |

## Next physical test

1. Restart the Fieldlink backend with the updated validator before putting new telemetry on MQTT. Keep the existing broker configuration. Connect the ESP32 with a USB data cable and identify its port using `arduino-cli board list`.
2. Keep the INA219 trust flag false. Compile the local configured firmware with `arduino-cli compile --fqbn esp32:esp32:esp32 firmware/fieldlink_esp32`, then upload manually to the identified device when ready. Open Serial Monitor at **115200 baud** and reset the board.
3. Expect `WHO_AM_I=0x70, model=MPU6500` at address `0x68`, successful wake, axis and range writes, and six live values. Tilt the board and rotate it around each axis. Confirm the dashboard names MPU6500 and the telemetry contains `sensors.imu=true` and `imu_model="MPU6500"`.
4. Capture config `0x00` and measurement register `0x02` and `0x01` lines. A successful read has two bytes and a raw word. Compare the failing register, STOP versus repeated START, and conversion-ready/overflow logs if availability drops. The dashboard should keep USB power unavailable and preserve motion readings during an INA219 failure.
5. Confirm the fitted shunt from module specifications or precision resistance measurement. Compare the INA219 bus voltage and calculated branch current with a reference meter. Adjust the nominal resistance if needed and only enable trusted branch telemetry after validation.
