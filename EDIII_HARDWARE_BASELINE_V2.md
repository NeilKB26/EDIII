# EDIII / Fieldlink hardware baseline v2

The USB power bank supplies the ESP32 DevKit. The INA219 shunt measures the **3.3 V sensor branch** feeding the motion breakout. The board under test returned the MPU6500 identity; the firmware supports MPU6050 and MPU6500. The device's USB input power, motor power, and the power bank's internal state of charge are outside this measurement.

## Bill of materials

| Status | Components |
| --- | --- |
| Retained | ESP32 DevKit, MPU6050/MPU6500 motion breakout, INA219 module, USB power bank, RC car, breadboard, jumper wires |
| Removed | 3.7 V LiPo battery, TP4056 charger, MT3608 boost converter, SPDT slide switch |

Include discrete passives only after confirming their presence and function in the circuit.

## Power and pin map

```text
Power bank USB --> DevKit USB input
DevKit 3.3 V --> INA219 VIN+ --> shunt --> VIN- --> motion breakout supply
DevKit GND -------------------------------------> both module grounds
GPIO 21 SDA / GPIO 22 SCL <----------------------> motion IMU (0x68), INA219 (0x40)
```

The INA219 logic supply and sense terminals serve different functions. Confirm breakout supply requirements and 3.3 V I2C pull-ups. Verify the DevKit power-input rules before connecting a programming cable alongside the power bank.

## Measurements and verification

- INA219 bus voltage is the load-side voltage at VIN-. Shunt voltage is the differential between VIN+ and VIN-. Branch current uses the actual shunt resistance, and branch load power is VIN- voltage times current in amperes.
- The firmware reads both modules even when the INA219 trust flag is false. Diagnostic current and power assume 0.1 ohm. Check the module specifications or measure the shunt with an appropriate precision method, then compare against a reference meter under representative loads. Adjust the calculation if the module has a different shunt. Enable `INA219_WIRING_VERIFIED` only after those checks.
- USB input fields stay null. The [baseline telemetry contract](docs/telemetry-baseline-v1.md) documents the separate sensor-branch fields.
- The motion IMU reports acceleration and angular rate. Motion complexity and jerk are derived from sampled motion and require separately defined and validated calculations. Wi-Fi RSSI remains available.
- The former LiPo tier thresholds are retired for this prototype. Battery-aware operation remains a future production feature requiring its own verified measurement path.

[TI INA219 datasheet](https://www.ti.com/lit/ds/symlink/ina219.pdf)
