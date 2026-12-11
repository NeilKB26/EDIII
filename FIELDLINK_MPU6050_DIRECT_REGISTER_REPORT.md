# Fieldlink MPU6050 direct-register update

Integrated the working combined sensor diagnostic into [the main ESP32 sketch](firmware/fieldlink_esp32/fieldlink_esp32.ino). The firmware keeps the shared I2C bus on GPIO 21 (SDA) and GPIO 22 (SCL) at the diagnostic's **50 kHz** setting. The MPU6050 address remains `0x68`.

Initialization verifies `WHO_AM_I` at `0x75`, wakes the chip through `0x6B`, and selects ±2 g and ±250 degrees/s. A single 14-byte Wire read starts at `0x3B`, with gyroscope data beginning at `0x43`. The register-selection transaction ends with a STOP, matching the diagnostic. Signed readings are converted to m/s² (including gravity) and rad/s. [MPU6050 register map](https://invensense.tdk.com/wp-content/uploads/2015/02/MPU-6000-Register-Map.pdf)

The MPU6050 availability flag requires successful initialization and a complete read. After an I2C error or short read, the six motion fields publish as null and the firmware retries initialization on the existing five-second sensor probe interval.

Wi-Fi, MQTT, device ID `ESP32-001`, the topic paths, and the `fieldlink.baseline.v1` field names were preserved. INA219 remains disabled in the ignored local header. The checked schema matched the documented packet keys and sensor flags. No backend, frontend, or credential files were edited.

**Compile passed.** Arduino CLI built `esp32:esp32:esp32` with Espressif core 2.0.17 using a copy of the example header. Flash usage was 759,597 bytes (57%), and global RAM usage was 45,224 bytes (13%). No firmware was uploaded. The integrated sketch has yet to be tested on hardware.
