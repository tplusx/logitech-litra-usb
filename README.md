# Logitech Litra USB

Logitech Litra USB is a Home Assistant OS app for a Litra Glow connected directly to the Home Assistant host. It discovers the light through MQTT and exposes power, brightness and colour temperature as a standard Home Assistant light. The bridge reads back changes made using the buttons on the Glow.

**v0.1.0** passed physical acceptance on an amd64 Home Assistant OS mini PC on 4 December 2026. The Logitech Litra Glow was connected directly over USB with Protection mode enabled. Add the [Logitech Litra USB repository](https://github.com/tplusx/logitech-litra-usb) in the Home Assistant App store to build from source on your host. The [v0.1.0 tag](https://github.com/tplusx/logitech-litra-usb/tree/v0.1.0) preserves the known-good source.

- [Installation, options and troubleshooting](litra_usb/DOCS.md)
- [Release readiness and mini PC installation](RELEASE-READINESS.md)
- [Physical hardware acceptance checklist](docs/HARDWARE-ACCEPTANCE.md)
- [Architecture, upstream research and dependencies](docs/ARCHITECTURE.md)
- [Security and privacy](docs/SECURITY.md)
- [Release roadmap](ROADMAP.md) and [project changelog](CHANGELOG.md)

## v0.2.0 meeting lighting

[v0.2.0](https://github.com/tplusx/logitech-litra-usb/releases/tag/v0.2.0) adds [Outlook calendar setup and the Meeting Lighting Controller](docs/MEETING-LIGHTING.md). The user verified Outlook Classic import and replacement, meeting controls and USB recovery during a meeting. See the [readiness report](docs/V0.2-RELEASE-READINESS.md) and [live acceptance record](docs/CALENDAR-ACCEPTANCE.md) for the results and remaining checks.

## v0.3.0 candidate

Office Meeting Lighting adds an authenticated Outlook diary update with preview and rollback, freshness and coverage warnings, a manual override and previous-state restoration. It also provides a native dashboard and optional office occupancy. The candidate runs in Home Assistant Core with the existing USB app and MQTT light. [Mini PC installation and migration](docs/OFFICE-LIGHTING.md) · [Candidate readiness](docs/V0.3-RELEASE-READINESS.md) · [Live checklist](docs/V0.3-ACCEPTANCE.md)

## Development

Run these commands from the repository root on a development computer with Python 3.14. Home Assistant users install and configure the app in the UI.

```sh
python -m pip install --only-binary=:all: -r litra_usb/requirements.txt
python -m pip install ruff==0.17.6 PyYAML==6.0.4 pip-audit==2.10.1
python -m pip install -r tests/calendar-requirements.txt
PYTHONPATH=litra_usb python -m unittest discover -s tests -v
python -m ruff format --check litra_usb custom_components tests
python -m ruff check litra_usb custom_components tests
python -m pip_audit --require-hashes --disable-pip -r litra_usb/requirements.txt
python -m pip_audit --strict -r tests/calendar-requirements.txt
docker buildx build --platform linux/amd64 --load -t litra-usb:local litra_usb
```

In PowerShell, use `$env:PYTHONPATH = "litra_usb"` on a separate line before the unittest command. GitHub Actions also exercises the calendar features in Home Assistant Core, runs Home Assistant app linting, builds the Linux image and checks configuration and libusb inside the image. The workflows have read-only repository access.

The bridge is distributed under the [MIT licence](LICENSE).
