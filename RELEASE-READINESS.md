# Logitech Litra USB v0.1.0 release readiness

Reviewed on 4 December 2026 against the original product specification and the [roadmap](ROADMAP.md), [architecture](docs/ARCHITECTURE.md), [security notes](docs/SECURITY.md) and [hardware acceptance checklist](docs/HARDWARE-ACCEPTANCE.md).

**Physical acceptance passed on 4 December 2026.** The Logitech Litra Glow worked over direct USB on the user's amd64 Home Assistant OS mini PC with Protection mode enabled. The Linux build and packaged smoke test passed separately in GitHub Actions. The [v0.1.0 source tag](https://github.com/tplusx/logitech-litra-usb/tree/v0.1.0) is the known-good rollback point.

## GitHub publication and CI

The complete source was first pushed to `main` at commit [8c32572](https://github.com/tplusx/logitech-litra-usb/commit/8c3257206733dfecebc429b10d5963cc1250f517). The pre-publication scan found no secrets in the staged source. The review found only synthetic credentials in test fixtures and verified both MIT licence copies against the upstream notice. The initial commit uses a GitHub no-reply address.

[GitHub Actions run 47286305877](https://github.com/tplusx/logitech-litra-usb/actions/runs/47286305877) completed successfully on 4 December 2026. The `python` and `app` jobs both passed on the first run. The CI image was built for testing on the runner.

## Executed checks

| Check | Result |
| --- | --- |
| Python 3.14 automated suite | **37 passed, 0 failed, 0 skipped.** Covers HID packets and capability bounds, malformed replies, device and interface selection, physical-state polling with simulated hardware, identity, USB and MQTT recovery, and configuration. |
| Mosquitto 2.1.4 loopback check | **6 scenarios passed** using the real broker and Paho with a simulated Glow. Verified discovery, stored and live retained command rejection, regular control, Home Assistant birth rediscovery, fresh physical-state readback after broker restart, Last Will delivery and graceful offline status. This was a separate Windows check. |
| Formatting and lint | Ruff format and lint and the pinned Home Assistant app configuration linter passed locally and in CI. GitHub Actions workflow lint passed locally. |
| Python dependency security audit | `pip-audit` reported **no known vulnerabilities** locally or in CI for the two hash-pinned runtime packages, Paho MQTT 2.1.0 and PyUSB 1.3.1. Installation verified both wheel hashes. The built Alpine image and its OS packages remain outside this audit. |
| Base image metadata | Queried GHCR for `ghcr.io/home-assistant/base-python:3.14-alpine3.24-2026.11.0`. The platform digest `sha256:36b82057246a0de529d68b6db0ff22c32afba54cdd403a504e528d327b1c0436` identifies Linux amd64. The image configuration specifies the S6 entry point `/init`. |
| Linux amd64 image build | **Passed in GitHub Actions.** The Home Assistant builder built and loaded the app for `linux/amd64`. The workspace has no local Docker engine. |
| Packaged Linux smoke test | **Passed in GitHub Actions.** The container started through S6, loaded the default test options and validated the libusb backend. This check ran without the Glow attached. |
| Repository links | **23 links passed** across nine Markdown files, including local heading anchors and their target files. |

The [CI workflow](.github/workflows/ci.yaml) runs on pushes, pull requests and manual dispatches. The image build and smoke test run on the Linux runner; the physical results below came from the user's mini PC.

## Physical acceptance

On 4 December 2026 the user confirmed successful app installation and startup, direct USB and MQTT communication, automatic discovery, power, brightness and colour temperature control, physical-button synchronisation, USB reconnection, stability at maximum brightness, app restart with state preservation, and recovery after restarts of Home Assistant Core, Mosquitto Broker and the mini PC. Protection mode remained enabled. The optional multiple-Glow and retained-command hardware checks have no reported result. See the [physical test record](docs/HARDWARE-ACCEPTANCE.md).

## Review findings and fixes

| Area | Review outcome |
| --- | --- |
| HID protocol and capabilities | Verified `046d:c900`, 20-byte `11 ff 04` reports, power in the first value byte, GET functions `01/31/81`, SET functions `1c/4c/9c`, 20–250 lm and 2700–6500 K in 100 K steps. Linux upstream identifies interface 0 and interrupt OUT endpoint `0x02`. The app now compares actual HID interface number and alternate-setting descriptors and selects the sole interrupt IN endpoint. The app requires valid readback before reporting availability. [MQTT upstream](https://github.com/axsb/litra-mqtt/blob/01474f7e9b3cc496ed9847f20d0804576d2ec12b/litra_mqtt.py) · [Linux upstream](https://github.com/kharyam/litra-driver/blob/92c0ac86e2ee8a6a70269e4758b54c6572a462b9/src/llgd/lib/llgd_lib.py) · [Rust upstream](https://github.com/timrogers/litra-rs/blob/e05d931987dde49d6ce8b756faa22ac8e997bf9d/src/lib.rs) · [Logitech specifications](https://support.logi.com/hc/en-gb/articles/4418106727447-Specification-Litra-Glow) |
| Protection mode and isolation | Supervisor documents raw USB hotplug with `usb: true`. The app gets raw USB bus access, filters for the Glow and claims its HID interface through libusb. The manifest requests no privileged capabilities, host networking, Docker socket or elevated Supervisor/Core API role. Keep Protection mode enabled during testing. [Home Assistant hardware guidance](https://contributors.home-assistant.io/apps/guides/hardware/) · [App security guidance](https://contributors.home-assistant.io/apps/guides/security/) |
| App packaging | Reviewed the repository and app manifests, translations, image context, dependency pins, S6 command and Supervisor watchdog. The Dockerfile now names the Python base directly so older Supervisors cannot substitute their generic base. [Home Assistant build conventions](https://contributors.home-assistant.io/apps/reference/configuration/) |
| MQTT discovery and recovery | Reviewed the current Home Assistant JSON light schema and Core implementation. The payload uses Kelvin, colour-temperature mode, 1–255 brightness, stable identifiers and bridge and per-light availability. Each new broker session refreshes hardware state before publishing it. A durable duplicate-serial port assignment prevents a reconnected second lamp from taking the first lamp's ID. [MQTT light schema](https://www.home-assistant.io/integrations/light.mqtt/#json-schema) · [Core JSON light implementation](https://github.com/home-assistant/core/blob/2026.12.0/homeassistant/components/mqtt/light/schema_json.py) |

## Outstanding defects and remaining assumptions

No reproducible defect remains open from the source review, automated checks or reported physical run. These limitations remain relevant when installing elsewhere.

- **USB and power.** Access with Protection mode enabled, hotplug and maximum brightness worked on the tested setup. Different host ports, cables and Glow firmware may behave differently. Logitech recommends a USB 3.0 port supplying 5 V at 1 A. Use the supplied short cable to isolate a cable or power problem. [Logitech power guidance](https://support.logi.com/hc/en-001/articles/4418250643735-How-different-sources-of-power-affects-light-output-on-Litra-Glow)
- **Optional configurations.** The default Supervisor MQTT path and reboot recovery worked on the tested setup. Manual-broker TLS and watchdog fault injection have no physical acceptance result.
- **Identity and responsiveness.** A light with a unique readable serial normally keeps its entity across ports. Keep lights with missing or duplicate serials on the same ports. A previously installed draft can leave an obsolete discovery entry for a duplicate-serial light. Button changes follow the polling interval, and USB errors can extend recovery time. If power is cut, the lamp firmware decides its state when USB power returns.
- **Retained MQTT state.** If both the broker and app stop abruptly, the broker can recover a persisted availability value until a running bridge republishes it. Ordinary broker reconnects and intentional app stops are covered by the executed checks.
- **Support scope.** v0.1.0 targets the Litra Glow over USB on amd64. Initial installation needs access to GHCR, Alpine packages and PyPI. Operation after installation uses local USB and MQTT.

## Install on your Home Assistant OS mini PC

1. On Home Assistant, confirm the host is **amd64** and Core is **2025.10 or later**. Open **Settings → Devices & services** and check that MQTT is using Mosquitto Broker on this host. If you have neither set up, install and start **Mosquitto Broker** from **Settings → Apps → Install app**, then accept the discovered **MQTT** integration. Keep existing MQTT settings if other devices already use that broker.
2. Choose an installation source.
   - **Local acceptance before publication.** On the mini PC, install **Samba share** from the App store if needed. Set a username and password, enable the **addons** share and start Samba. On a personal Windows computer, enter `\\homeassistant\addons` in File Explorer, or use the mini PC's IP address in place of `homeassistant`. Copy the entire [litra_usb](litra_usb/) folder. In Home Assistant, open **Settings → Apps → Install app → ⋮ → Check for updates** and open **Logitech Litra USB** under **Local apps**.
   - **GitHub.** Open **Settings → Apps → Install app → ⋮ → Repositories**. Paste `https://github.com/tplusx/logitech-litra-usb` and select **Add**. Open **Logitech Litra USB** in the App store. Use one installation source at a time. [Home Assistant repository setup](https://contributors.home-assistant.io/apps/guides/repository/) · [Testing a local app](https://contributors.home-assistant.io/apps/guides/testing/)
3. Select **Install** and wait for Home Assistant to build the app. If it fails, stop here and capture the error under **Settings → System → Logs**, selecting **Supervisor**. Keep the app's default options.
4. Plug the three-metre USB data and power cable directly into a USB 3.0 port on the mini PC. Use the Glow's button to switch it off. Keep **Protection mode** enabled if the switch appears, then select **Start**. On the app's **Log** tab, look for **MQTT connected** and **Litra Glow … found and read over USB**.
5. Open **Settings → Devices & services → MQTT** and select **Logitech Litra Glow**. Try power, brightness and colour temperature, then work through the [physical hardware checklist](docs/HARDWARE-ACCEPTANCE.md). Enable **Start on boot** and **Watchdog** for the last checks. The work computer stays outside the setup.

## GitHub publication steps

These steps are for the repository owner after approval to publish. Use a personal development computer for this one-time setup.

1. On GitHub, create an empty repository named **logitech-litra-usb** under your chosen owner. A public repository makes the source readable by the mini PC without Git credentials. Leave GitHub's **README**, **.gitignore** and **licence** initialisation options clear. The workspace already contains those files. [GitHub instructions](https://docs.github.com/en/migrations/importing-source-code/using-the-command-line-to-import-source-code/adding-locally-hosted-code-to-github)
2. Open a terminal in the workspace. Initialise Git if needed and review what will be included.

   ```powershell
   git init -b main
   git add --all
   git diff --cached --name-only
   git diff --cached --check
   ```

3. Confirm the list contains the root `repository.yaml`, app folder, docs, tests and `.github/workflows/ci.yaml`. Exclude local options, backup files, credentials and serial numbers. Commit and push, replacing `OWNER` with your GitHub owner. Complete GitHub's sign-in prompts if needed.

   ```powershell
   git commit -m "Prepare Logitech Litra USB v0.1.0"
   git remote add origin https://github.com/OWNER/logitech-litra-usb.git
   git push -u origin main
   ```

4. On GitHub, open **Actions → CI** and check the **python** and **app** jobs. The app job must show a successful Linux amd64 build and packaged smoke test. Use the repository URL for the Home Assistant installation.
5. After physical acceptance, open **Releases → Draft a new release**. Create tag **v0.1.0** on the verified commit, title the release **Logitech Litra USB v0.1.0**, and use the [changelog](litra_usb/CHANGELOG.md) and verified acceptance results for the release notes. Publish when approved. [GitHub release instructions](https://docs.github.com/en/repositories/releasing-projects-on-github/managing-releases-in-a-repository)

## Rollback and uninstallation

- **Revert an option change.** Open **Settings → Apps → Logitech Litra USB → Configuration**, restore the previous settings and restart the app. Use the physical buttons if the bridge is unavailable.
- **Stop the first trial.** In the app's **Info** tab select **Stop**. The light stays in its last physical state. Use its power button if you want it off. Clear **Start on boot** if you are leaving the app installed but paused.
- **Restore a working app backup after a later update.** Before updating, keep a backup that includes **Logitech Litra USB** and have the backup emergency kit available. To restore, go to **Settings → System → Backups → Show all backups**, open the known-good backup and use **Restore** to select only **Logitech Litra USB** under **Apps**. This replaces the current app and its data. v0.1.0 is the first release, so a first-time failed installation can be stopped and removed. [Home Assistant backup and restore guidance](https://www.home-assistant.io/common-tasks/general/backups/#to-restore-a-backup-on-your-current-system)
- **Uninstall.** Stop the app and select **Uninstall** on its **Info** tab. For a local installation, remove the copied `litra_usb` folder from the Samba **addons** share and refresh the App store. For a GitHub installation, remove the repository under **App store → ⋮ → Repositories** if you no longer need it. Keep Mosquitto and the MQTT integration if other devices use them.
- **Remove any retained light discovery after uninstalling.** Go to **Settings → Devices & services → MQTT → Configure**. Under **Listen to a topic**, enter `homeassistant/light/+/config` and choose **Start listening**. Match the retained payload's `origin.name` of **Logitech Litra USB** and its `unique_id` to the retired light. In **Publish a packet**, enter that exact topic, leave the payload empty, enable **Retain** and select **Publish**. Repeat for each retired light. Substitute your configured discovery prefix if you changed it. Keep the exact-topic match to avoid removing other MQTT devices. [Home Assistant MQTT discovery and cleanup](https://www.home-assistant.io/integrations/mqtt/#single-component-discovery-payload)
