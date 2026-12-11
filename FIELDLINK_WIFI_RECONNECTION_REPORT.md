# Fieldlink ESP32 Wi-Fi reconnection report

## Root cause

The sketch called `WiFi.begin(WIFI_SSID, WIFI_PASSWORD)` once in setup and enabled Arduino's automatic reconnect. The main loop independently called `WiFi.reconnect()` every five seconds whenever `WiFi.status()` differed from `WL_CONNECTED`. This condition included pending association and `WL_IDLE_STATUS`, which ESP32 Arduino core 2.0.17 sets after association while waiting for an IPv4 address. In that core, `WiFi.reconnect()` calls `esp_wifi_disconnect()` followed by `esp_wifi_connect()`. It can interrupt an in-progress connection or compete with a reconnect started by the core's event handler. This explains why the implementation can produce the observed repeated “sta is connecting, return error” messages at five-second intervals.

The sketch had no direct `esp_wifi_connect()` calls and registered no Wi-Fi event callbacks. The second event-driven reconnect path was inside the core. This audit confirms overlapping connection logic. It does not establish what caused the first association or DHCP delay on the physical ESP32.

## Firmware changes

- The main loop now owns the Wi-Fi state machine. The single sketch-level `WiFi.begin()` call starts the initial attempt and later permitted attempts. The event callback queues notifications for the main loop. Arduino automatic reconnect is disabled and the periodic `WiFi.reconnect()` call is removed.
- The sketch waits for association, IPv4, or a confirmed disconnect. The installed Arduino 2.x core has a one-time retry on its first non-voluntary disconnect even with automatic reconnect disabled. The state machine waits for that attempt to finish before scheduling any sketch retry.
- The connection and DHCP watchdog is 30 seconds. On timeout the firmware stops the station and waits for the stop event before starting the backoff. Confirmed failures use delays of 5, 10, 20, 40, and up to 60 seconds. An assigned IPv4 address resets the backoff.
- Serial logs identify connection start, association, IPv4 assignment and loss, disconnect reason codes, timeouts, and retry delays. No credential values are logged. MQTT work waits for a usable IPv4 connection. The existing TCP transport closes when IPv4 or Wi-Fi is lost so MQTT can re-establish the session.
- Direct-register MPU6050 acquisition, disabled INA219 configuration, MQTT authentication, `ESP32-001`, topic names, and `fieldlink.baseline.v1` were preserved. Backend, frontend, and secrets files were not edited.

## Local network findings

The local Git-ignored SSID and password fields are populated and have plausible lengths. Their validity against the access point requires a physical association test. The configured broker host matched the laptop's current Wi-Fi IPv4 address during the check.

Windows reported that the laptop was connected on **5 GHz**, with a network name different from the one configured for the ESP32. The configured ESP32 network did not appear in the laptop's scan. Its availability, security mode, and 2.4 GHz support could not be confirmed. The classic ESP32 needs a 2.4 GHz 802.11b/g/n network. For the bench test, use a trusted access point with 2.4 GHz enabled, compatible security such as WPA2-Personal, and a path from the ESP32 to the laptop's MQTT listener. A laptop on 5 GHz can still serve a 2.4 GHz ESP32 when both bands are bridged and client isolation permits access. [Espressif ESP32 datasheet](https://www.espressif.com/sites/default/files/documentation/esp32_datasheet_en.pdf)

## Verification

- Arduino CLI compile passed for `esp32:esp32:esp32` using Espressif core 2.0.17 and the example credentials. Flash usage was **761,845 bytes (58%)**, and global RAM usage was **45,256 bytes (13%)**.
- A temporary host-side test exercised the sketch logic with mocked events. It checked a single initial request, waiting during association and the core's one-time retry, retry backoff, DHCP recovery, and waiting for station stop before a timed-out attempt could be retried.
- No firmware was uploaded. Wi-Fi association, DHCP, and MQTT behavior on the physical ESP32 remain unverified.

## Recommended hardware test

1. Confirm the configured network is visible on 2.4 GHz and the laptop and ESP32 can use the same trusted LAN. If they are on different networks, confirm routing and client isolation before testing MQTT. If the laptop's LAN address changes, update the project broker's Wi-Fi listener and the ignored ESP32 broker host together. Keep the Windows Mosquitto service and firewall policy intact.
2. Start the project Mosquitto broker and FastAPI. Select the actual ESP32 USB serial port, upload manually, and open Serial Monitor at 115200 baud. On a cold boot, expect one sketch-level connection-start line, association, then an assigned IPv4 address. Record any numeric disconnect reason and retry timing without including credentials.
3. After IPv4 appears, check the broker for the `ESP32-001` client and confirm retained online status plus increasing baseline v1 telemetry on the dashboard or history API. If IPv4 appears without an MQTT connection, check reachability to TCP 1883 and confirm the broker is bound to the laptop's Wi-Fi address.
4. With the ESP32 powered, briefly remove access to the test AP, then restore it. Verify the disconnect reason, backoff, return to IPv4, and telemetry resumption. Repeat with the AP unavailable at boot to exercise the initial-failure path. Keep INA219 disabled until physical series wiring is verified.
