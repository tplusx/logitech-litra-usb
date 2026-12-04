# Changelog

## v0.3.0 candidate

- Add validated Outlook diary replacement, preview and rollback using Home Assistant's authenticated configuration flow and a stable calendar entity.
- Add freshness, coverage, meeting timing and calendar availability diagnostics with optional diary reminders. Keep calendar titles private by default.
- Add persistent manual override, previous light state restoration, optional occupancy with an absence grace period and startup and availability recovery.
- Provide a native office lighting dashboard and a migration path from the v0.2 automation. Live acceptance is pending.

## v0.2.0

- Add the Meeting Lighting Controller blueprint and a native Home Assistant workflow for importing and replacing Outlook Classic diary exports.
- Support meeting start and end offsets, overlaps, adjacent meetings, minimum gaps, all-day filtering, title filters and optional schedules.
- Record live acceptance of core meeting behaviour and USB recovery. The [acceptance record](docs/CALENDAR-ACCEPTANCE.md) identifies the unverified checks carried forward.

## v0.1.0

- Add the [accepted Logitech Litra USB app](litra_usb/CHANGELOG.md), with local USB control and MQTT discovery for an amd64 Home Assistant OS host.
