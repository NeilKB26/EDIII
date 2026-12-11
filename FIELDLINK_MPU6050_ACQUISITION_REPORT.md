# Fieldlink MPU6050 acquisition investigation

## Findings

The [main sketch](firmware/fieldlink_esp32/fieldlink_esp32.ino) and the working combined diagnostic both use address `0x68`, GPIO 21/22, 50 kHz I2C, and a STOP between register selection and the read. Both decode the six axes from a 14-byte read beginning at `0x3B`. Gyroscope data starts at `0x43`.

The working diagnostic waited 1.5 seconds before initializing Wire, explicitly set its clock, and performed a transaction with the INA219 before probing the MPU6050. The main sketch started Wire and probed immediately and ignored the result of `Wire.begin`. It retried the sensor after five seconds, but never retried bus initialization. The main sketch also required `WHO_AM_I == 0x68`, a successful wake write, and successful range writes before reading motion. The diagnostic attempted range writes and motion reads even after earlier failures. These differences can explain a failed startup or a rejected probe. The exact cause of persistent null readings on this board remains unconfirmed.

## Changes

- Wait 1.5 seconds before the initial I2C setup without blocking Wi-Fi or MQTT. Check `Wire.begin`, set 50 kHz explicitly, confirm the driver clock, and retry bus setup alongside failed sensor probes.
- Preserve the `WHO_AM_I` check, wake register `0x6B`, range settings, STOP-separated burst read, and SI conversions. Take the first sample immediately after successful initialization.
- At 115200 baud, log bus setup, probe address, identity, wake and range write results, register-select and short-read failures, availability changes, and converted acceleration and gyro values. Probe retries and healthy readings use five-second logging windows. An acquisition failure immediately clears availability and delays the next probe by five seconds.
- Wi-Fi, MQTT, device identity, telemetry fields, and the publish condition matched the prior sketch. INA219 remains disabled. No credential files were edited or printed.

## Verification

Compile passed for `esp32:esp32:esp32` with ESP32 Arduino core 2.0.17 and placeholder credentials. Flash usage was **763,449 bytes (58%)** and global RAM usage was **45,264 bytes (13%)**. No firmware was uploaded.

On the next physical run, capture Serial from reset through at least two probes. A healthy sequence shows a ready 50 kHz bus, `WHO_AM_I=0x68`, wake and range write results of `0`, and a `read OK` line with six converted values. If it fails, the first reported failure identifies whether to investigate bus startup, identity, wake or range configuration, or the sample transfer.
