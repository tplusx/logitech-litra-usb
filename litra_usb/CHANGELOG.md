# Changelog

## 0.1.0

- Add an amd64 Home Assistant OS app for Logitech Litra Glow USB devices.
- Control power, brightness and colour temperature, with readback after commands and polling for physical changes.
- Discover multiple lights through MQTT, report availability and recover after USB reconnects or broker restarts.
- Prefer Supervisor broker credentials and support optional manual MQTT 5 settings with TLS.
- Add installation, troubleshooting and security documentation, automated checks and a physical acceptance checklist.
- Keep the Python base fixed on older Supervisors, match USB interface descriptors explicitly, retain identities for duplicate serials and refresh light state on broker reconnect.

Physical acceptance passed on an amd64 Home Assistant OS mini PC on 4 December 2026 with Protection mode enabled.
