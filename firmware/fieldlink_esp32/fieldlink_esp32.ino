#include <ArduinoJson.h>
#include <PubSubClient.h>
#include <WiFi.h>
#include <Wire.h>
#include <esp_arduino_version.h>
#include <esp_timer.h>
#include <esp_wifi_types.h>
#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>
#include "secrets.h"

constexpr char FIRMWARE_VERSION[] = "1.0.0";
constexpr uint32_t RETRY_MS = 5000;
constexpr uint32_t WIFI_MAX_RETRY_MS = 60000;
constexpr uint32_t WIFI_CONNECT_TIMEOUT_MS = 30000;
constexpr uint32_t I2C_CLOCK_HZ = 50000;
constexpr uint32_t SENSOR_POWER_UP_MS = 1500;
constexpr uint32_t SENSOR_LOG_INTERVAL_MS = 5000;
constexpr uint8_t INA_CONFIG_REGISTER = 0x00;
constexpr uint8_t INA_SHUNT_REGISTER = 0x01;
constexpr uint8_t INA_BUS_REGISTER = 0x02;
constexpr uint8_t INA_CURRENT_REGISTER = 0x04;
constexpr uint8_t INA_CALIBRATION_REGISTER = 0x05;
constexpr uint16_t INA_CONVERSION_READY = 0x0002;
constexpr uint16_t INA_MATH_OVERFLOW = 0x0001;
constexpr uint16_t INA_CONFIG_CONTINUOUS = 0x399F;  // 12-bit continuous shunt and bus
// TI calibration equation with a nominal 0.1 ohm shunt and a 100 uA current LSB.
constexpr uint16_t INA_CALIBRATION = 0x1000;
constexpr float INA_CURRENT_MA_PER_COUNT = 0.1f;
constexpr uint8_t MPU_WHO_AM_I = 0x75;
constexpr uint8_t MPU_POWER_MANAGEMENT = 0x6B;
constexpr uint8_t MPU_AXIS_POWER = 0x6C;
constexpr uint8_t MPU6050_IDENTITY = 0x68;
constexpr uint8_t MPU6500_IDENTITY = 0x70;
constexpr uint8_t MPU_ACCEL_CONFIG = 0x1C;
constexpr uint8_t MPU_GYRO_CONFIG = 0x1B;
constexpr uint8_t MPU_ACCEL_DATA = 0x3B;
constexpr uint8_t MPU_GYRO_DATA = 0x43;
constexpr float MPU_ACCEL_M_S2_PER_COUNT = 9.80665f / 16384.0f;
constexpr float MPU_GYRO_RAD_S_PER_COUNT = PI / (131.0f * 180.0f);
static_assert(SAMPLE_INTERVAL_MS > 0 && PUBLISH_INTERVAL_MS > 0, "Intervals must be positive");

WiFiClient transport;
PubSubClient mqtt(transport);
String statusTopic;
String telemetryTopic;
uint64_t sequenceNumber = 0;
uint32_t lastSample = 0;
uint32_t lastPublish = 0;
uint32_t lastMqttAttempt = 0;
uint32_t lastSensorProbe = 0;
uint32_t lastSensorLog = 0;
uint32_t lastInaLog = 0;
bool firstSensorProbe = true;
bool i2cReady = false;
bool imuReady = false;
const char* imuModel = nullptr;
bool inaReady = false;

enum class WifiState { Backoff, Connecting, Online, Stopping };

struct WifiEvent {
  arduino_event_id_t id;
  uint8_t reason;
  uint32_t ip;
};

QueueHandle_t wifiEvents = nullptr;
WifiState wifiState = WifiState::Backoff;
uint32_t wifiStateSince = 0;
uint32_t wifiRetryDelay = 0;
uint32_t wifiNextBackoff = RETRY_MS;
bool wifiStopRequested = false;
#if ESP_ARDUINO_VERSION_MAJOR == 2
bool wifiCoreFirstRetryPending = true;
#endif

struct Sample {
  float acceleration[3]{};
  float gyro[3]{};
  float branchVolts = 0;
  float shuntMillivolts = 0;
  float branchMilliamps = 0;
  float branchWatts = 0;
  bool imuAvailable = false;
  bool inaAvailable = false;
} sample;


bool writeSensorRegister(uint8_t address, uint8_t reg, const uint8_t* data, size_t length, bool stop = true) {
  Wire.beginTransmission(address);
  const bool registerQueued = Wire.write(reg) == 1;
  const bool dataQueued = length == 0 || Wire.write(data, length) == length;
  const uint8_t status = Wire.endTransmission(!registerQueued || !dataQueued || stop);
  if (registerQueued && dataQueued && status == 0) return true;
  Serial.printf("I2C: address 0x%02X reg 0x%02X write/select failed, queued=%u Wire code %u\n",
                address, reg, static_cast<unsigned>(registerQueued && dataQueued), status);
  return false;
}

bool readSensorRegisters(uint8_t address, uint8_t reg, uint8_t* data, size_t length) {
  // Match the register-test sketch: queue the pointer, then issue a repeated START and STOP.
  if (!writeSensorRegister(address, reg, nullptr, 0, false)) return false;
  const size_t received = Wire.requestFrom(address, length, true);
  if (received != length || Wire.available() != static_cast<int>(length)) {
    Serial.printf("I2C: address 0x%02X reg 0x%02X read failed, got %u of %u bytes (%d buffered)\n",
                  address, reg, static_cast<unsigned>(received), static_cast<unsigned>(length),
                  Wire.available());
    while (Wire.available()) Wire.read();
    return false;
  }
  for (size_t index = 0; index < length; ++index) {
    const int value = Wire.read();
    if (value < 0) return false;
    data[index] = static_cast<uint8_t>(value);
  }
  return true;
}

bool writeMpuRegister(uint8_t reg, uint8_t value, const char* operation) {
  const bool written = writeSensorRegister(MPU6050_ADDRESS, reg, &value, 1);
  Serial.printf("Motion IMU: %s register 0x%02X %s\n", operation, reg, written ? "OK" : "failed");
  return written;
}

bool initializeMpu() {
  imuModel = nullptr;
  Serial.printf("Motion IMU: probing I2C address 0x%02X\n", MPU6050_ADDRESS);
  uint8_t identityBytes[2];
  if (!readSensorRegisters(MPU6050_ADDRESS, MPU_WHO_AM_I, identityBytes, sizeof(identityBytes))) {
    Serial.println("Motion IMU: WHO_AM_I read failed");
    return false;
  }
  const uint8_t identity = identityBytes[0];
  if (identity == MPU6050_IDENTITY) imuModel = "MPU6050";
  if (identity == MPU6500_IDENTITY) imuModel = "MPU6500";
  Serial.printf("Motion IMU: WHO_AM_I=0x%02X, model=%s\n", identity,
                imuModel ? imuModel : "unsupported");
  if (!imuModel) return false;
  if (!writeMpuRegister(MPU_POWER_MANAGEMENT, 0x00, "wake-up") ||
      !writeMpuRegister(MPU_AXIS_POWER, 0x00, "enable all axes")) return false;
  delay(50);  // Allow the gyro to settle after wake-up.
  const bool accelConfigured = writeMpuRegister(MPU_ACCEL_CONFIG, 0x00, "accelerometer range");
  const bool gyroConfigured = writeMpuRegister(MPU_GYRO_CONFIG, 0x00, "gyroscope range");
  return accelConfigured && gyroConfigured;
}

int16_t signedMpuReading(const uint8_t* bytes) {
  return static_cast<int16_t>((static_cast<uint16_t>(bytes[0]) << 8) | bytes[1]);
}

bool readMpuSample() {
  constexpr size_t gyroOffset = MPU_GYRO_DATA - MPU_ACCEL_DATA;
  uint8_t data[gyroOffset + 6];  // Accel, two temperature bytes, then gyro.
  if (!readSensorRegisters(MPU6050_ADDRESS, MPU_ACCEL_DATA, data, sizeof(data))) return false;

  for (size_t axis = 0; axis < 3; ++axis) {
    sample.acceleration[axis] = signedMpuReading(data + axis * 2) * MPU_ACCEL_M_S2_PER_COUNT;
    sample.gyro[axis] = signedMpuReading(data + gyroOffset + axis * 2) * MPU_GYRO_RAD_S_PER_COUNT;
  }
  return true;
}

bool readInaRegister(uint8_t reg, uint16_t& value) {
  uint8_t data[2];
  if (!readSensorRegisters(FIELDLINK_INA219_I2C_ADDRESS, reg, data, sizeof(data))) return false;
  value = (static_cast<uint16_t>(data[0]) << 8) | data[1];
  return true;
}

bool configureInaRegister(uint8_t reg, uint16_t expected) {
  uint16_t actual;
  if (!readInaRegister(reg, actual)) return false;
  if (actual != expected) {
    const uint8_t data[] = {static_cast<uint8_t>(expected >> 8), static_cast<uint8_t>(expected)};
    if (!writeSensorRegister(FIELDLINK_INA219_I2C_ADDRESS, reg, data, sizeof(data)) ||
        !readInaRegister(reg, actual) || actual != expected) {
      Serial.printf("INA219: register 0x%02X write/readback failed\n", reg);
      return false;
    }
  }
  Serial.printf("INA219 reg 0x%02X: repeated START, bytes=2 raw=0x%04X\n", reg, actual);
  return true;
}

bool initializeIna() {
  if (!configureInaRegister(INA_CONFIG_REGISTER, INA_CONFIG_CONTINUOUS) ||
      !configureInaRegister(INA_CALIBRATION_REGISTER, INA_CALIBRATION)) {
    Serial.println("INA219 3.3V sensor branch: initialization failed");
    return false;
  }
  delay(2);  // Both 12-bit conversions take about 1.1 ms together.
  return true;
}

bool readInaSample() {
  uint16_t calibration;
  if (!readInaRegister(INA_CALIBRATION_REGISTER, calibration) || calibration != INA_CALIBRATION) {
    Serial.println("INA219: calibration unavailable; scheduling reprobe");
    return false;
  }
  uint16_t bus = 0;
  uint16_t shunt = 0;
  bool busRead = readInaRegister(INA_BUS_REGISTER, bus);
  for (uint8_t retry = 0; busRead && !(bus & INA_CONVERSION_READY) && retry < 2; ++retry) {
    delay(1);
    busRead = readInaRegister(INA_BUS_REGISTER, bus);
  }
  if (!busRead) return false;
  if (!(bus & INA_CONVERSION_READY) || (bus & INA_MATH_OVERFLOW)) {
    Serial.printf("INA219 3.3V sensor branch: conversion ready=%u overflow=%u\n",
                  static_cast<unsigned>(bool(bus & INA_CONVERSION_READY)),
                  static_cast<unsigned>(bool(bus & INA_MATH_OVERFLOW)));
    return false;
  }
  uint16_t current;
  if (!readInaRegister(INA_SHUNT_REGISTER, shunt) || !readInaRegister(INA_CURRENT_REGISTER, current)) {
    return false;
  }
  sample.branchVolts = (bus >> 3) * 0.004f;
  sample.shuntMillivolts = static_cast<int16_t>(shunt) * 0.01f;
  sample.branchMilliamps = static_cast<int16_t>(current) * INA_CURRENT_MA_PER_COUNT;
  sample.branchWatts = sample.branchVolts * sample.branchMilliamps / 1000.0f;
  return true;
}

void probeSensors() {
  if (!i2cReady) {
    Serial.printf("I2C: initializing SDA=%d SCL=%d target=%lu Hz\n",
                  I2C_SDA, I2C_SCL, static_cast<unsigned long>(I2C_CLOCK_HZ));
    if (!Wire.begin(I2C_SDA, I2C_SCL, I2C_CLOCK_HZ)) {
      Serial.println("I2C: Wire.begin failed");
      return;
    }
    Wire.setTimeOut(50);
    const uint32_t actualClock = Wire.getClock();
    i2cReady = true;
    Serial.printf("I2C: clock %lu Hz, bus initialized\n", static_cast<unsigned long>(actualClock));
  }
  if (!imuReady) imuReady = initializeMpu();
  if (!inaReady) inaReady = initializeIna();
}

void readSensors(uint32_t now) {
  if (!i2cReady) return;
  const bool wasAvailable = sample.imuAvailable;
  if (imuReady) {
    sample.imuAvailable = readMpuSample();
    imuReady = sample.imuAvailable;
    if (!imuReady) {
      Serial.println("Motion IMU: acceleration/gyroscope read failed; scheduling reprobe");
      lastSensorProbe = now;
    }
  }
  if (sample.imuAvailable != wasAvailable) {
    Serial.printf("%s: availability %s\n", imuModel ? imuModel : "Motion IMU",
                  sample.imuAvailable ? "true" : "false");
  }
  if (sample.imuAvailable && (!wasAvailable || now - lastSensorLog >= SENSOR_LOG_INTERVAL_MS)) {
    lastSensorLog = now;
    Serial.printf("%s: read OK; accel m/s^2 [%.3f, %.3f, %.3f]; gyro rad/s [%.3f, %.3f, %.3f]\n",
                  imuModel, sample.acceleration[0], sample.acceleration[1], sample.acceleration[2],
                  sample.gyro[0], sample.gyro[1], sample.gyro[2]);
  }
  const bool inaWasAvailable = sample.inaAvailable;
  sample.inaAvailable = inaReady && readInaSample();
  inaReady = sample.inaAvailable;
  if (sample.inaAvailable != inaWasAvailable) {
    Serial.printf("INA219 3.3V sensor branch: availability %s\n",
                  sample.inaAvailable ? "true" : "false");
  }
  if (sample.inaAvailable && (!inaWasAvailable || now - lastInaLog >= SENSOR_LOG_INTERVAL_MS)) {
    lastInaLog = now;
    Serial.printf("INA219 3.3V sensor branch (%s): bus %.3f V, shunt %.3f mV, current %.3f mA, load power %.6f W\n",
                  INA219_WIRING_VERIFIED ? "verified" : "diagnostic estimate, assumes 0.1 ohm",
                  sample.branchVolts, sample.shuntMillivolts, sample.branchMilliamps, sample.branchWatts);
  }
}

void onWifiEvent(arduino_event_id_t id, arduino_event_info_t info) {
  WifiEvent event{id, 0, 0};
  switch (id) {
    case ARDUINO_EVENT_WIFI_STA_DISCONNECTED:
      event.reason = info.wifi_sta_disconnected.reason;
      break;
    case ARDUINO_EVENT_WIFI_STA_GOT_IP:
      event.ip = info.got_ip.ip_info.ip.addr;
      break;
    case ARDUINO_EVENT_WIFI_STA_CONNECTED:
    case ARDUINO_EVENT_WIFI_STA_LOST_IP:
    case ARDUINO_EVENT_WIFI_STA_STOP:
      break;
    default:
      return;
  }
  xQueueSend(wifiEvents, &event, 0);
}

void scheduleWifiRetry(uint32_t now) {
  wifiState = WifiState::Backoff;
  wifiStateSince = now;
  wifiRetryDelay = wifiNextBackoff;
  wifiNextBackoff = wifiNextBackoff >= WIFI_MAX_RETRY_MS / 2
      ? WIFI_MAX_RETRY_MS : wifiNextBackoff * 2;
  Serial.printf("Wi-Fi: retry in %lu ms\n", static_cast<unsigned long>(wifiRetryDelay));
}

void stopWifiAttempt(uint32_t now) {
  wifiState = WifiState::Stopping;
  wifiStateSince = now;
  wifiStopRequested = WiFi.mode(WIFI_OFF);
  if (!wifiStopRequested) Serial.println("Wi-Fi: radio stop failed");
}

void handleWifiEvent(const WifiEvent& event, uint32_t now) {
  switch (event.id) {
    case ARDUINO_EVENT_WIFI_STA_CONNECTED:
      Serial.println("Wi-Fi: associated, waiting for IPv4");
      break;
    case ARDUINO_EVENT_WIFI_STA_GOT_IP:
      if (wifiState != WifiState::Stopping) {
        wifiState = WifiState::Online;
        wifiNextBackoff = RETRY_MS;
        Serial.print("Wi-Fi: IPv4 ");
        Serial.println(IPAddress(event.ip));
      }
      break;
    case ARDUINO_EVENT_WIFI_STA_LOST_IP:
      if (wifiState == WifiState::Online) {
        transport.stop();
        wifiState = WifiState::Connecting;
        wifiStateSince = now;
        Serial.println("Wi-Fi: IPv4 lost, waiting for DHCP");
      }
      break;
    case ARDUINO_EVENT_WIFI_STA_DISCONNECTED:
      transport.stop();
      Serial.printf("Wi-Fi: disconnected, reason %u\n", static_cast<unsigned>(event.reason));
#if ESP_ARDUINO_VERSION_MAJOR == 2
      // Core 2.0.17 retries the first failure inside its event handler,
      // even with automatic reconnect disabled. That attempt is already active.
      if (wifiCoreFirstRetryPending && event.reason != WIFI_REASON_ASSOC_LEAVE) {
        wifiCoreFirstRetryPending = false;
        if (wifiState != WifiState::Stopping) {
          wifiState = WifiState::Connecting;
          wifiStateSince = now;
          Serial.println("Wi-Fi: waiting for Arduino core's one-time retry");
        }
        break;
      }
#endif
      if (wifiState != WifiState::Stopping) scheduleWifiRetry(now);
      break;
    case ARDUINO_EVENT_WIFI_STA_STOP:
      transport.stop();
      scheduleWifiRetry(now);
      break;
    default:
      break;
  }
}

void maintainWifi(uint32_t now) {
  if (!wifiEvents) return;
  WifiEvent event;
  while (xQueueReceive(wifiEvents, &event, 0) == pdTRUE) handleWifiEvent(event, now);

  if (wifiState == WifiState::Connecting && now - wifiStateSince >= WIFI_CONNECT_TIMEOUT_MS) {
    Serial.println("Wi-Fi: connection timed out, stopping station before retry");
    stopWifiAttempt(now);
  } else if (wifiState == WifiState::Stopping && !wifiStopRequested
             && now - wifiStateSince >= RETRY_MS) {
    stopWifiAttempt(now);
  } else if (wifiState == WifiState::Backoff && now - wifiStateSince >= wifiRetryDelay) {
    if (!WiFi.mode(WIFI_STA)) {
      Serial.println("Wi-Fi: could not start station");
      scheduleWifiRetry(now);
      return;
    }
    wifiState = WifiState::Connecting;
    wifiStateSince = now;
    Serial.println("Wi-Fi: starting connection");
    if (WiFi.begin(WIFI_SSID, WIFI_PASSWORD) == WL_CONNECT_FAILED) {
      Serial.println("Wi-Fi: connection could not start");
      stopWifiAttempt(now);
    }
  }
}

void maintainMqtt(uint32_t now) {
  if (wifiState != WifiState::Online || WiFi.status() != WL_CONNECTED) return;
  if (mqtt.connected()) {
    mqtt.loop();
    return;
  }
  if (now - lastMqttAttempt < RETRY_MS) return;
  lastMqttAttempt = now;
  if (mqtt.connect(DEVICE_ID, MQTT_USERNAME, MQTT_PASSWORD, statusTopic.c_str(),
                   1, true, "{\"status\":\"offline\"}")) {
    if (!mqtt.publish(statusTopic.c_str(), "{\"status\":\"online\"}", true)) {
      transport.stop();
    }
  }
}

template <typename JsonObjectType>
void reading(JsonObjectType& packet, const char* key, bool available, float value) {
  if (available) packet[key] = value;
  else packet[key] = nullptr;
}

void publishTelemetry() {
  JsonDocument packet;
  packet["schema"] = "fieldlink.baseline.v1";
  packet["device_id"] = DEVICE_ID;
  packet["simulated"] = false;
  packet["sequence_number"] = ++sequenceNumber;
  packet["uptime_ms"] = static_cast<uint64_t>(esp_timer_get_time()) / 1000;
  packet["firmware_version"] = FIRMWARE_VERSION;
  packet["wifi_rssi_dbm"] = WiFi.RSSI();
  packet["sensors"]["imu"] = sample.imuAvailable;
  if (imuModel) packet["imu_model"] = imuModel;
  if (imuModel && strcmp(imuModel, "MPU6050") == 0) {
    packet["sensors"]["mpu6050"] = sample.imuAvailable;
  }
  // Baseline v1 ties this flag to USB input readings. This INA219 measures the sensor branch.
  packet["sensors"]["ina219"] = false;
  reading(packet, "accel_x_m_s2", sample.imuAvailable, sample.acceleration[0]);
  reading(packet, "accel_y_m_s2", sample.imuAvailable, sample.acceleration[1]);
  reading(packet, "accel_z_m_s2", sample.imuAvailable, sample.acceleration[2]);
  reading(packet, "gyro_x_rad_s", sample.imuAvailable, sample.gyro[0]);
  reading(packet, "gyro_y_rad_s", sample.imuAvailable, sample.gyro[1]);
  reading(packet, "gyro_z_rad_s", sample.imuAvailable, sample.gyro[2]);
  packet["usb_input_voltage_v"] = nullptr;
  packet["usb_input_current_ma"] = nullptr;
  packet["usb_input_power_w"] = nullptr;
  JsonObject branch = packet["sensor_branch_3v3"].to<JsonObject>();
  const bool trustedBranch = INA219_WIRING_VERIFIED && sample.inaAvailable;
  branch["available"] = sample.inaAvailable;
  branch["trusted"] = trustedBranch;
  reading(branch, "voltage_v", trustedBranch, sample.branchVolts);
  reading(branch, "shunt_voltage_mv", trustedBranch, sample.shuntMillivolts);
  reading(branch, "current_ma", trustedBranch, sample.branchMilliamps);
  reading(branch, "power_w", trustedBranch, sample.branchWatts);
  char payload[1024];
  if (measureJson(packet) >= sizeof(payload)) {
    Serial.println("Telemetry exceeds buffer");
    return;
  }
  serializeJson(packet, payload, sizeof(payload));
  if (!mqtt.publish(telemetryTopic.c_str(), payload)) Serial.println("MQTT publish failed");
}

void setup() {
  Serial.begin(115200);
  Serial.println("Motion IMU: availability false; waiting for sensor power-up");
  lastSensorProbe = millis();
  statusTopic = String("devices/") + DEVICE_ID + "/status";
  telemetryTopic = String("devices/") + DEVICE_ID + "/telemetry";
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setBufferSize(1200);
  mqtt.setSocketTimeout(3);
  wifiEvents = xQueueCreate(12, sizeof(WifiEvent));
  if (wifiEvents) {
    WiFi.persistent(false);
    WiFi.setAutoReconnect(false);
    WiFi.onEvent(onWifiEvent);
  } else {
    Serial.println("Wi-Fi: unable to allocate event queue");
  }
}

void loop() {
  const uint32_t now = millis();
  if (now - lastSensorProbe >= (firstSensorProbe ? SENSOR_POWER_UP_MS : RETRY_MS)) {
    firstSensorProbe = false;
    lastSensorProbe = now;
    const bool wasReady = imuReady;
    const bool inaWasReady = inaReady;
    probeSensors();
    if ((!wasReady && imuReady) || (!inaWasReady && inaReady)) {
      lastSample = now;
      readSensors(now);
    }
  }
  if (!firstSensorProbe) {
    maintainWifi(now);
    maintainMqtt(now);
  }
  if (!firstSensorProbe && now - lastSample >= SAMPLE_INTERVAL_MS) {
    lastSample = now;
    readSensors(now);
  }
  if (wifiState == WifiState::Online && WiFi.status() == WL_CONNECTED && mqtt.connected()
      && now - lastPublish >= PUBLISH_INTERVAL_MS) {
    lastPublish = now;
    publishTelemetry();
  }
  delay(10);
}
