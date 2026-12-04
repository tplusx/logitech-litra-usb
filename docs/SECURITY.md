# Security and privacy

The Glow plugs directly into the Home Assistant host. The app controls the light over USB and talks to the local MQTT broker. It has no telemetry, analytics, calendar access or cloud runtime dependency. The work computer is outside this setup.

## USB access and Protection mode

Supervisor's `usb: true` maps USB bus device nodes and supports hotplug. The app process runs as the image's default root user to open those mapped nodes. The container can potentially access other raw USB nodes through that mapping, while the bridge filters Logitech Glow devices and accesses only the expected HID interface. Arbitrary device commands are absent from the MQTT interface.

The app relies on normal container isolation and uses no full host access, privileged capabilities, host networking, host PID namespace, Docker socket, configuration directory mapping or Home Assistant Core API role. Leave **Protection mode** enabled. If the host denies USB access, record the permission error and device information and stop the acceptance run at that check. [Home Assistant hardware access](https://contributors.home-assistant.io/apps/guides/hardware/) · [Home Assistant app security](https://contributors.home-assistant.io/apps/guides/security/)

## Broker credentials and access

Automatic mode uses the Supervisor MQTT service. Manual mode accepts dedicated broker credentials, optionally with TLS and standard certificate verification. Restrict a manually provisioned broker account to the following topics where ACLs are available.

| Access | Topic |
| --- | --- |
| Read | `homeassistant/status` and `litra_usb/<installation>/+/set` |
| Write | `homeassistant/light/<device-id>/config` for each device, or `homeassistant/light/+/config` to cover newly added lights |
| Write | `litra_usb/<installation>/availability`, `litra_usb/<installation>/+/availability` and `litra_usb/<installation>/+/state` |

Use the configured discovery prefix in the ACLs. MQTT wildcards operate on whole topic levels. Home Assistant needs to read discovery, state and availability, then publish commands and its birth status. Restrict who can connect and publish to the broker. The bridge ignores commands published with retention and uses clean MQTT sessions to avoid offline queues. Use TLS for manual broker connections that cross a network you do not trust.

## Logs, Home Assistant history and backups

The app stores an installation ID and hashed device IDs under its own data directory, including a hashed port reference when serials are duplicated. Its log can show device IDs, USB bus addresses and errors. It omits MQTT credentials, Supervisor tokens, raw USB serials and command payloads. The broker retains discovery metadata, the latest published light state and availability. Home Assistant may record the entity's light state and attributes in its regular Recorder history. App options, the saved device registry and Home Assistant's own state history can be included in backups. Protect the backups and redact local addresses and identifiers before sharing logs.

Internet access is required to fetch the Git repository and build dependencies when using the App store installation route. Runtime light control works with local USB and MQTT once the app is installed.
