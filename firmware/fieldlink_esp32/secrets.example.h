#pragma once

constexpr char WIFI_SSID[] = "YOUR_WIFI_SSID";
constexpr char WIFI_PASSWORD[] = "YOUR_WIFI_PASSWORD";
constexpr char MQTT_HOST[] = "YOUR_BROKER_LAN_IP";
constexpr uint16_t MQTT_PORT = 1883;
constexpr char MQTT_USERNAME[] = "esp32_001";
constexpr char MQTT_PASSWORD[] = "SET_DEVICE_PASSWORD";
constexpr char DEVICE_ID[] = "ESP32-001";
constexpr uint32_t SAMPLE_INTERVAL_MS = 1000;
constexpr uint32_t PUBLISH_INTERVAL_MS = 5000;
constexpr int I2C_SDA = 21;
constexpr int I2C_SCL = 22;
constexpr uint8_t MPU6050_ADDRESS = 0x68;
constexpr uint8_t FIELDLINK_INA219_I2C_ADDRESS = 0x40;
// Trust branch telemetry only after confirming the actual 0.1-ohm shunt and bench calibration.
constexpr bool INA219_WIRING_VERIFIED = false;
