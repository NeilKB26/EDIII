# Fieldlink INA219 sensor-branch integration

## Wiring and firmware

The shared bus remains GPIO 21 (SDA), GPIO 22 (SCL), and 50 kHz. The MPU6050 remains at `0x68` with its existing direct-register path. The INA219 uses `0x40`. Its shunt is on the branch from the DevKit's 3.3 V rail to the MPU6050 supply, with the rail on VIN+ and the sensor load on VIN-. The power bank still supplies the DevKit through USB.

The firmware probes the INA219 independently of the MPU6050 and of the wiring verification flag. It checks configuration register communication and writes and verifies the continuous 12-bit shunt/bus configuration if needed. Two checked register reads supply the load-side bus voltage and signed shunt voltage. Failed transactions clear INA219 availability and allow a later reprobe while the MPU6050 continues sampling. Serial at 115200 baud reports configuration and availability changes, then bus voltage, shunt voltage, current, and load power on the existing five-second diagnostic cadence. [TI INA219 datasheet](https://www.ti.com/lit/ds/symlink/ina219.pdf)

## Calibration and telemetry

Load-side power is VIN- bus voltage multiplied by branch current. The firmware computes current from measured shunt voltage using a nominal **0.1 Ω** resistance. The actual breakout manufacturer, part specification and fitted shunt value were not available for independent verification. Numeric telemetry remains gated by the local `INA219_WIRING_VERIFIED=false`. Serial marks current and power as diagnostic estimates under that setting. Before enabling trust, verify the shunt value from the exact module specification or a precision resistance measurement and compare current against a reference meter under a representative load. If the fitted resistance differs, update the conversion and bench-check it before enabling trust.

Baseline v1 retains `sensors.ina219=false` for its USB input channel and all three `usb_input_*` fields remain null. INA219 branch availability is in the optional `sensor_branch_3v3.available` flag. The optional object also includes `trusted`, `voltage_v`, `shunt_voltage_mv`, `current_ma` and `power_w`. Numeric values remain null until the branch is verified and the sensor has a successful read. The existing backend accepts and preserves the optional object. Its USB dashboard remains tied to USB fields. MQTT, Wi-Fi, device ID `ESP32-001`, and the MQTT topics were preserved.

## Verification

- Arduino CLI compilation passed for `esp32:esp32:esp32`, Espressif core 2.0.17, using the example configuration. Flash usage was **758,317 bytes (57%)** and global RAM usage was **45,216 bytes (13%)**.
- The existing baseline validator accepted both an untrusted branch object with nulls and a synthetic trusted branch object with separate numeric values, while USB fields stayed null. The local ignored header still configures address `0x40` and has trust disabled.
- The firmware was not uploaded. Simultaneous live reads and module-specific calibration remain to be checked on the physical board.
