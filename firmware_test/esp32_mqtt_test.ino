// Temporary network-only test; it does not replace production sensor firmware.
// Copy secrets.example.h to secrets.h and fill that ignored file before compiling.
#include <WiFi.h>
#include <WiFiClient.h>
#include <WiFiClientSecure.h>
#include <PubSubClient.h>
#include "secrets.h"

const char* DEVICE_ID = "ESP32-001";
constexpr unsigned long TELEMETRY_INTERVAL_MS = 5000;
constexpr unsigned long WIFI_RETRY_INTERVAL_MS = 5000;
constexpr unsigned long MQTT_RETRY_INTERVAL_MS = 3000;

WiFiClient localClient;
WiFiClientSecure cloudClient;
PubSubClient* mqttClient = nullptr;
unsigned long lastTelemetryAt = 0;
unsigned long lastWifiAttemptAt = 0;
unsigned long lastMqttAttemptAt = 0;
unsigned long sequenceNumber = 0;

String topic(const char* suffix) {
  return String("devices/") + DEVICE_ID + "/" + suffix;
}

void publishStatus(const char* state) {
  String payload = String("{\"status\":\"") + state + "\",\"device_id\":\"" + DEVICE_ID + "\"}";
  mqttClient->publish(topic("status").c_str(), payload.c_str(), true);
}

void beginMqtt() {
#if defined(MQTT_PROFILE_CLOUD)
  cloudClient.setCACert(BROKER_CA_CERT); // Certificate verification stays enabled.
  mqttClient = new PubSubClient(cloudClient);
#else
  // LOCAL PROFILE: plaintext MQTT is allowed only on trusted private Wi-Fi.
  mqttClient = new PubSubClient(localClient);
#endif
  mqttClient->setServer(MQTT_HOST, MQTT_PORT);
  mqttClient->setKeepAlive(30);
  mqttClient->setSocketTimeout(5);
  mqttClient->setBufferSize(512);
}

void tryWifi() {
  if (WiFi.status() == WL_CONNECTED) return;
  const unsigned long now = millis();
  if (now - lastWifiAttemptAt >= WIFI_RETRY_INTERVAL_MS) {
    lastWifiAttemptAt = now;
    Serial.println("Wi-Fi disconnected; retrying");
    WiFi.reconnect();
  }
}

void tryMqtt() {
  if (WiFi.status() != WL_CONNECTED || mqttClient->connected()) return;
  const unsigned long now = millis();
  if (now - lastMqttAttemptAt < MQTT_RETRY_INTERVAL_MS) return;
  lastMqttAttemptAt = now;

  const String willPayload = String("{\"status\":\"offline\",\"device_id\":\"") + DEVICE_ID + "\"}";
  const bool connected = mqttClient->connect(
      DEVICE_ID, MQTT_USERNAME, MQTT_PASSWORD,
      topic("status").c_str(), 1, true, willPayload.c_str());
  if (connected) {
    Serial.println("MQTT connected");
    publishStatus("online");
  } else {
    Serial.printf("MQTT connect failed, state=%d\n", mqttClient->state());
  }
}

void publishTelemetry() {
  const unsigned long now = millis();
  if (!mqttClient->connected() || now - lastTelemetryAt < TELEMETRY_INTERVAL_MS) return;
  lastTelemetryAt = now;
  ++sequenceNumber;
  // Connectivity fields only: no synthetic MPU6050, battery, or risk values.
  String payload = String("{\"device_id\":\"") + DEVICE_ID +
      "\",\"connectivity_test\":true,\"sequence\":" + String(sequenceNumber) +
      ",\"uptime_ms\":" + String(now) +
      ",\"wifi_rssi_dbm\":" + String(WiFi.RSSI()) + "}";
  const bool queued = mqttClient->publish(topic("telemetry").c_str(), payload.c_str(), false);
  if (queued) Serial.println("Telemetry published");
  else Serial.println("Telemetry publish failed");
}

void setup() {
  Serial.begin(115200);
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  beginMqtt();
  Serial.printf("Connecting device %s to Wi-Fi\n", DEVICE_ID);
}

void loop() {
  tryWifi();
  tryMqtt();
  if (mqttClient->connected()) mqttClient->loop();
  publishTelemetry();
  delay(20);
}
