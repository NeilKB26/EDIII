// Copy to secrets.h (ignored by Git), then fill in the credentials privately.
// Select exactly one profile. Local MQTT is plaintext only on trusted Wi-Fi.
#define MQTT_PROFILE_LOCAL
// #define MQTT_PROFILE_CLOUD

static const char* WIFI_SSID = "YOUR_WIFI_SSID";
static const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";

#if defined(MQTT_PROFILE_LOCAL)
static const char* MQTT_HOST = "10.20.19.243"; // MacBook Wi-Fi/LAN address
static const uint16_t MQTT_PORT = 1883;
static const char* MQTT_USERNAME = "esp32_001";
static const char* MQTT_PASSWORD = "SET_DEVICE_PASSWORD";
#elif defined(MQTT_PROFILE_CLOUD)
static const char* MQTT_HOST = "YOUR_EMQX_DEPLOYMENT_HOST";
static const uint16_t MQTT_PORT = 8883;
static const char* MQTT_USERNAME = "YOUR_CLOUD_DEVICE_USERNAME";
static const char* MQTT_PASSWORD = "YOUR_CLOUD_DEVICE_PASSWORD";
static const char BROKER_CA_CERT[] = R"CERT(-----BEGIN CERTIFICATE-----
PASTE_TRUSTED_BROKER_CA_CERTIFICATE_HERE
-----END CERTIFICATE-----
)CERT";
#else
#error "Select MQTT_PROFILE_LOCAL or MQTT_PROFILE_CLOUD"
#endif
