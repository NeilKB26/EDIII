# Fieldlink development firmware

In Arduino IDE, install the Espressif Arduino ESP32 board package, PubSubClient and ArduinoJson 7. The MPU6050/MPU6500 motion sensor and INA219 use direct Wire register reads on a shared 50 kHz bus. The firmware identifies the IMU model via WHO_AM_I while keeping I2C address 0x68. For Arduino CLI, the tested core and direct library versions can be installed with:

```powershell
$index = 'https://espressif.github.io/arduino-esp32/package_esp32_index.json'
arduino-cli core update-index --additional-urls $index
arduino-cli core install esp32:esp32@2.0.17 --additional-urls $index
arduino-cli lib install 'PubSubClient@2.8.0' 'ArduinoJson@7.4.2'
```

From the repository root:

```powershell
if (!(Test-Path firmware/fieldlink_esp32/secrets.h)) {
    Copy-Item firmware/fieldlink_esp32/secrets.example.h firmware/fieldlink_esp32/secrets.h
}
arduino-cli compile --fqbn esp32:esp32:esp32 firmware/fieldlink_esp32
arduino-cli board list
```

If Windows reports that the filename or extension is too long, use shorter Arduino data and build paths. Before compiling, edit the ignored secrets.h with Wi-Fi credentials, broker LAN address and device MQTT credentials. Confirm the COM port, board and I2C settings before uploading. Use the Windows Wi-Fi IPv4 address, port 1883, username esp32_001 and its generated local password. The current Windows setup has a prepared ignored header. Only the actual Wi-Fi SSID and password still need to be filled in there. This target uses plaintext MQTT on a trusted LAN. If the device ID changes, update the broker ACL and use a unique ID.

Follow the [hardware baseline](../../EDIII_HARDWARE_BASELINE_V2.md). The INA219 always probes and samples the 3.3 V sensor branch. Confirm its actual shunt value from the module specifications or precision measurement and compare against a reference meter before enabling INA219_WIRING_VERIFIED. The current register uses calibration 0x1000 for a nominal 0.1 ohm shunt at 0.1 mA per count. For a different shunt, update the calibration and current scale and validate them before enabling trust. Sampling and publishing intervals are independent. Each packet carries the latest sample. PubSubClient publishes telemetry at QoS 0 and configures the retained offline Last Will at QoS 1. Sequence counts publish attempts and restarts on reboot.
