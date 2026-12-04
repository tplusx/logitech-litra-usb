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

The user accepted the core [v0.2.0](https://github.com/tplusx/logitech-litra-usb/releases/tag/v0.2.0) workflows and authorised v0.3 development. The [live acceptance record](docs/CALENDAR-ACCEPTANCE.md) lists the checks carried forward.

- [x] Verify the Local Calendar upload flow in Core source. Document full replacement using a newly imported calendar and a UI switch of the automation's single calendar input.
- [x] Document an employer-approved Outlook ICS subscription in Remote Calendar, free/busy access when available, refresh intervals and stale-data limits.
- [x] Exercise recurring events, recurrence exceptions, cancellations, reschedules, shared UIDs across snapshots and GMT/BST using synthetic fixtures and Core's parser version.
- [x] Create the **Meeting Lighting Controller** blueprint with UI selectors for the calendar and light, ownership toggle, optional enable and working-hours helpers, brightness, colour temperature, timing offsets, minimum gap, all-day filtering and title keywords.
- [x] Reconcile from native calendar triggers and event queries. Keep the light on across overlaps, adjacent meetings and configured gaps. Reconcile after restart, light recovery and calendar availability changes, with a one-minute fallback. Switch off an owned light when usable calendar data is lost.
- [x] Document filtering limits, employer policy, credentials, logs, storage and backups. Keep fixtures synthetic.
- [x] Verify installation, Outlook Classic import and replacement, meeting lighting, overlapping and adjacent meetings, timing and USB recovery on the user's Home Assistant host.
- [ ] Carry title filters, the enable toggle, restart during a meeting and calendar unavailability and recovery into v0.3 live acceptance.

## v0.3 — Enhanced functionality

Status is **candidate**. See the [installation and migration guide](docs/OFFICE-LIGHTING.md) and [readiness report](docs/V0.3-RELEASE-READINESS.md).

- [x] Add native authenticated Outlook diary upload, validation, preview, atomic replacement, stable calendar identity and a previous-snapshot rollback. Keep the native v0.2 workflow and the existing MQTT light.
- [x] Add import and upcoming-meeting diagnostics, explicit export coverage and configurable freshness, expiry and import-failure warnings. Distinguish an empty diary from an unavailable source. Minimise retained data and support opt-in title filters.
- [x] Add optional office occupancy and absence grace, persistent manual override and switch-off or previous-state restoration. Keep ownership through overlaps and short gaps and persist it through Core or light interruptions.
- [x] Extend recovery to start-up, working-hours changes, override expiry, expired coverage, calendar and USB availability and previous-state readback.
- [x] Provide a [copyable native dashboard](dashboards/office-meeting-lighting.yaml) with power, brightness, colour temperature, meeting preset, automation controls, diary timing and diagnostics.
- [x] Record the architecture and privacy choices, synthetic tests, [installation and rollback](docs/OFFICE-LIGHTING.md) and [live checklist](docs/V0.3-ACCEPTANCE.md).
- [ ] Complete v0.3 live acceptance on the mini PC, including the four carried v0.2 checks. Publish after explicit approval.
- [ ] Litra Beam, Beam LX and aarch64 support are future evaluations, subject to separate authorisation, protocol, dependency, packaging and physical test coverage.

Keep Microsoft Graph outside these releases unless separately authorised. Each release retains a usable USB app, follows the local-first security and British English requirements, runs automated tests, and records known limits and unverified checks before release.
