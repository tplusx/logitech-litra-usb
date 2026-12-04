# Install Logitech Litra USB

You need an amd64 Home Assistant OS host, Home Assistant Core 2025.10 or later and a Logitech Litra Glow. Plug the light into the Home Assistant mini PC with a USB data and power cable. Logitech recommends a USB 3.0 port that can supply 5 V at 1 A. If your three-metre cable causes trouble, compare it with the shorter cable supplied with the light. [Logitech power guidance](https://support.logi.com/hc/en-001/articles/4418250643735-How-different-sources-of-power-affects-light-output-on-Litra-Glow)

## Set up MQTT

1. If Mosquitto Broker already runs on this host, keep that installation. Otherwise open **Settings → Apps → Install app**, select **Mosquitto Broker**, then install and start it. Enable **Start on boot**.
2. Open **Settings → Devices & services**. If MQTT is already configured for Mosquitto on this host, keep it. Otherwise configure the discovered **MQTT** integration. If it is missing, select **Add integration**, search for **MQTT** and follow the prompts.
3. Leave the MQTT discovery settings at their defaults. Apps on the internal Home Assistant network can use the broker without opening a port on your router. [Home Assistant MQTT setup](https://www.home-assistant.io/integrations/mqtt/#setting-up-a-broker)

## Install from the App store

1. Open **Settings → Apps → Install app → ⋮ → Repositories**. Enter `https://github.com/tplusx/logitech-litra-usb` and select **Add**.
2. Open **Logitech Litra USB** in the App store and select **Install**. Supervisor builds the image from source, so the first installation needs access to the base image, Alpine packages and PyPI.
3. Ensure the Glow is connected. Keep **Protection mode** enabled if the switch is shown. Leave the app's configuration at its defaults and select **Start**. Enable **Start on boot** and **Watchdog** if you want the Supervisor to start or restart the app automatically.
4. In the app's **Log** tab, look for **MQTT connected** and **Litra Glow … found and read over USB**. Open **Settings → Devices & services → MQTT**, open **Logitech Litra Glow** and try switching it on and adjusting brightness and colour temperature. You can rename the light or assign it to the office in Home Assistant.

The Git URL must be reachable by Home Assistant. You can also test a local copy using the method below. [Home Assistant app repository guide](https://contributors.home-assistant.io/apps/guides/repository/)

### Local installation from a copy

1. If needed, install the official **Samba share** app on the Home Assistant host. Set its username and password on the **Configuration** tab, make sure **addons** is an enabled share, then start it.
2. On a personal computer on the same network, open the Samba **addons** share. On Windows, enter `\\homeassistant\addons` in File Explorer or replace `homeassistant` with the host's local IP address.
3. Copy the whole `litra_usb` folder into that share. The share should now contain `litra_usb/config.yaml` and `litra_usb/Dockerfile`.
4. In Home Assistant, open **Settings → Apps → Install app → ⋮ → Check for updates**. Find **Logitech Litra USB** under **Local apps**, then install and start it as above. Use one copy of the app per host. Stop and uninstall the test copy before switching to a repository installation. [Home Assistant local app testing](https://contributors.home-assistant.io/apps/guides/testing/) · [Samba share setup](https://github.com/home-assistant/apps/blob/master/samba/DOCS.md)

## Options

Open the app's **Configuration** tab. Save your changes and restart the app when prompted.

| Option | Default | Use |
| --- | --- | --- |
| Light polling interval | 2 seconds | How often the app reads the physical light. Valid range is 1–60 seconds. |
| USB scan interval | 3 seconds | How often the app looks for newly connected lights. Valid range is 1–60 seconds. |
| Log level | Info | Select Debug to see rejected commands and connection details during troubleshooting. |
| MQTT discovery prefix | `homeassistant` | Change only if the MQTT integration uses a different discovery prefix. |
| MQTT broker host | Blank | Leave blank for automatic broker setup. For a manual MQTT 5 broker, enter its host name or IP address. |
| MQTT broker port | 1883 | Set to the manual broker's listener port. Use 8883 if that is its TLS port. |
| MQTT broker username and password | Blank | Enter a dedicated account if the manual broker requires authentication. |
| Use MQTT TLS | Off | For a manual broker, validates its certificate and host name using the system trust store. |

With a manual broker, point Home Assistant's MQTT integration and this app to the same broker. The discovery prefix is the only topic setting you may need to match. Automatic mode gets the broker credentials from the Supervisor. Manual broker credentials are saved with app options and should be treated as secrets.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| The light turns on from its buttons but never appears in the app log | Check **Settings → System → Hardware → ⋮ → All hardware** for Logitech or USB ID `046d:c900`. Try a known-good data cable and the shorter supplied cable. A charge-only cable can power the light without carrying USB data. |
| The light dims, flickers or disconnects at high brightness | Connect to a USB 3.0 port with power for the Glow. Try the supplied cable directly on the mini PC. Compare its behaviour against your three-metre cable. |
| The log says the HID interface cannot be claimed, or reports access denied or resource busy | Stop any other app that controls the same USB light. Reconnect the Glow directly and check the hardware page. Leave Protection mode enabled. Record the exact log entry and HAOS, Supervisor and app versions if it still fails. |
| The app is waiting for the Supervisor MQTT service | Start Mosquitto Broker and check its log for startup errors. The app retries automatically. For a separate broker, fill in the manual settings. |
| MQTT connects but the light is absent in Devices & services | Confirm the USB success message, that MQTT discovery is enabled, and that the integration and the app agree on the broker and discovery prefix. Check the MQTT integration log for discovery or authorisation errors. |
| The light is unavailable after a broker or USB interruption | Wait for the next USB scan and MQTT retry. Check which connection dropped in the app log. Once it can read the lamp and publish to MQTT, the same entity becomes available again. |
| There are duplicate or obsolete lights | Keep one copy of the bridge and one discovery prefix. Old entries can come from another bridge or from moving a light without a unique serial. Identify the obsolete discovery topic before clearing it. The [release readiness guide](../RELEASE-READINESS.md#rollback-and-uninstallation) gives the exact MQTT cleanup steps. |
| The app does not appear or the install fails | Check that `repository.yaml` is at the Git repository root and that this is an amd64 machine. For a local copy, refresh the App store. Check the Supervisor log and the host's access to the image registry, Alpine package mirror and PyPI. |

## Behaviour and limitations

The app supports the USB Litra Glow. The LED state comes from readback and physical button updates follow the polling interval. Brightness maps from Home Assistant's 1–255 range to 20–250 lumens. A brightness command of zero means switch off. Colour temperature is 2700–6500 K in 100 K steps. Low USB power can limit actual output.

A unique serial number keeps the light's identity when it changes USB ports. A light without a usable unique serial uses its USB port where available, so moving it can create another entity. If the USB cable loses power, the light's own firmware controls what it does when power returns. You can stop the app and use the light's physical controls.

This milestone covers the USB light. Meeting lighting and Outlook workflows are scheduled for later milestones. To report a problem, use the issue tracker of the repository you installed from. Include the app, Core, Supervisor and HAOS versions, cable and port used and the relevant redacted log entries. The app is distributed under the MIT licence.
