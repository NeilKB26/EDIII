# Mosquitto on Windows

Start Mosquitto from the repository root so broker/passwd and broker/acl resolve. The broker listens on loopback TCP 18883 for the backend and simulator, and Wi-Fi TCP 1883 for the physical DevKit. The existing Windows service remains on loopback TCP 1883. Both listeners require authentication and share the same ACL file.

| Account | Allowed actions |
| --- | --- |
| iot_backend | Read devices/+/telemetry and devices/+/status |
| iot_simulator | Publish telemetry and status for ESP32-SIM-001 |
| esp32_001 | Publish telemetry and status for ESP32-001 |

See [Windows setup](../README.md) for password prompts, start and stop commands, and the Windows Firewall scope. The password database and client credentials are ignored. Recheck the Wi-Fi IPv4 address after reconnecting or changing networks.
