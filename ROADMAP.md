# Release roadmap

## v0.1 — Core hardware integration

Status is **hardware accepted**. On 4 December 2026, the user confirmed direct Glow USB control, state synchronisation and recovery on the amd64 Home Assistant OS mini PC with Protection mode enabled. The [hardware record](docs/HARDWARE-ACCEPTANCE.md) and [automated checks](RELEASE-READINESS.md) record the two types of verification. [v0.1.0](https://github.com/tplusx/logitech-litra-usb/tree/v0.1.0) is the rollback point.

- [x] Research the four specified upstream URLs, verify licences and current code where available, document revisions and preserve the reused MIT notice. Compare Linux and Windows HID access. See [architecture](docs/ARCHITECTURE.md).
- [x] Implement separate USB transport, device capabilities, readback state, MQTT bridge and app packaging. Keep the bridge independent of Outlook, calendar data and cloud services.
- [x] Discover USB Litra Glows by VID, PID and HID interface. Handle unsupported devices, access and communication errors. Apply model-specific limits, brightness conversion, power and colour temperature control and poll for button changes.
- [x] Discover multiple devices with distinct identifiers, prefer USB serials, reconnect automatically and keep startup read-only.
- [x] Publish standard MQTT lights with Home Assistant Device Registry metadata, retained discovery and state, per-light and bridge availability, Last Will, broker reconnect and Home Assistant rediscovery. Discard retained or obsolete commands, with no duplicate entities after a normal restart or update.
- [x] Use automatic Supervisor MQTT details, with optional manual settings, validation, TLS, polling and scan intervals, and log level. Name and place devices through the Home Assistant UI.
- [x] Package for amd64 Home Assistant OS with base image, repository and app manifests, S6 supervision, watchdog support, icon, logo, translated options, MIT licence and versioned changelog.
- [x] Use supported USB hotplug mapping and keep Protection mode enabled for acceptance. Document the permission boundaries and data handling.
- [x] Provide British English UI installation and usage instructions, troubleshooting for cables, USB power and permissions and MQTT duplicates or discovery. Normal operation uses Home Assistant and leaves the work PC out of the setup.
- [x] Add mocked USB and MQTT tests for discovery, unsupported devices, reports, bounds, button readback, reconnects, broker loss, rediscovery, identifiers, multiple lights, malformed replies and invalid settings. Configure CI for formatting, linting, tests, dependency audit, Home Assistant app lint and amd64 image build and smoke test.
- [x] Validate app installation, physical controls, maximum-brightness stability, USB hotplug, restart and reboot recovery on the x86-64 mini PC with Protection mode enabled.
- [ ] Optional hardware checks for a second Glow and retained-command delivery. Automated simulations and loopback MQTT checks cover these behaviours.

## v0.2 — Calendar-driven meeting lighting

Starts after the user's v0.1 hardware feedback. Use Home Assistant calendar entities and a separately installed blueprint.

- [ ] Verify native Local Calendar ICS import and refresh. Document Outlook export, initial import and safe replacement of old data without duplicate, cancelled or rescheduled events persisting. If native replacement is inadequate, consider a minimal optional local authenticated importer with size limits, validation and supported storage access.
- [ ] Document an employer-approved Outlook ICS subscription in Remote Calendar. Prefer free/busy access, record refresh and upstream caching limits and troubleshoot stale data and last-minute changes.
- [ ] Test recurring events, recurrence exceptions, cancellations, reschedules, duplicate UIDs, time zones and GMT/BST using synthetic fixtures and an established ICS parser if one is needed.
- [ ] Create the **Meeting Lighting Controller** automation blueprint for any compatible light and calendar, with UI selectors and helper setup where required. Include enable control, 75% brightness, 4500 K, zero-minute start and end offsets by default, minimum gap and all-day filtering on by default. Include optional keywords and working days and hours.
- [ ] Use native calendar triggers and event queries for starts and ends. Keep the light on across overlaps, adjacent meetings and configured gaps. Filter free, cancelled, declined, all-day and excluded events where metadata permits. Document provider limitations and handling of calendar unavailability.
- [ ] Protect ICS links as credentials. Document employer policies and Home Assistant storage, recorder and backups. Avoid storing Microsoft passwords or logging URLs, titles, descriptions, attendees or meeting links. Keep genuine exports out of the repository and fixtures.
- [ ] Validate the blueprint and calendar workflows, including overlap and gap cases, in tests and in the documented UI installation. Update the release notes and version.

## v0.3 — Enhanced functionality

- [ ] Add optional office occupancy, predictable manual override, and switch-off or previous-state restoration. Capture and persist ownership or prior state using supported Home Assistant mechanisms and provide simple UI helper setup. Periodic reconciliation must honour a manual override.
- [ ] Reconcile on Home Assistant start, automation enable, event changes, occupancy changes, light recovery and on a documented interval. Cover restart partway through a meeting, unavailable calendars and devices, and avoid flicker or effects on a manually controlled light when data is unavailable.
- [ ] Provide a copyable native Lovelace example for the **Office Desk Light**, with power, brightness, colour temperature, automatic lighting toggle, manual override, calendar availability, meeting-lighting status, next activation where feasible without revealing diary details, and a meeting preset.
- [ ] Validate occupancy, overrides, restart recovery, state restoration and calendar failure using synthetic fixtures and a live acceptance run. Update the release notes and version.
- [ ] Evaluate Litra Beam, Beam LX and aarch64 support independently, subject to protocol, dependency, packaging and physical test coverage.

Keep Microsoft Graph outside these releases unless separately authorised. Each release retains a usable USB app, follows the local-first security and British English requirements, runs automated tests, and records known limits and unverified checks before release.
