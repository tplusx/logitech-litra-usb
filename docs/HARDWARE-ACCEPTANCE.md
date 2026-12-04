# v0.1.0 hardware acceptance

## Accepted on 4 December 2026

The user tested a Logitech Litra Glow connected directly by USB to an amd64 Home Assistant OS mini PC. **Protection mode remained enabled.**

| Physical check | Reported result |
| --- | --- |
| App installation and startup, USB and MQTT communication, automatic device and entity discovery | Passed |
| Power, brightness, colour temperature, and synchronisation after using physical buttons | Passed |
| USB disconnection and reconnection, stability at maximum brightness | Passed |
| App restart and state preservation, Home Assistant Core restart recovery | Passed |
| Mosquitto Broker restart recovery, mini PC reboot and automatic app recovery | Passed |
| Optional multiple Glow devices and retained MQTT commands | Unverified on hardware |

[Automated regression and CI results](../RELEASE-READINESS.md#executed-checks) are recorded separately.

## Repeat the checks

Run on your Home Assistant OS mini PC, with the Litra Glow attached directly. Start with [installation and troubleshooting](../litra_usb/DOCS.md). Record the app, Core, Supervisor and HAOS versions, the USB port and the cable used. Keep the Home Assistant light page and the app log handy.

| Check | What to do | Pass criteria |
| --- | --- | --- |
| UI installation | Install Mosquitto Broker, configure the MQTT integration, then install the v0.1.0 app. Leave its defaults and Protection mode enabled. | The build and app start succeed. The app logs `MQTT connected` without entering broker credentials or changing settings on the work PC. Stop here if the image build fails and capture the Supervisor log. |
| First detection | Attach the three-metre data and power cable directly to the mini PC. Start with the Glow off using its button. | The app reads the Glow over USB. One Logitech Litra Glow device and standard light entity appear under MQTT. The LED stays off until commanded. |
| Power | Switch on and off twice from Home Assistant. | The LED responds and the UI reflects its observed state each time. |
| Brightness and power budget | With the light on, try the minimum, halfway and maximum settings. Leave it at maximum for at least two minutes. | The light visibly changes level, and it stays on without flicker or USB disconnection at maximum. Compare with the original short cable if it fails. |
| Colour temperature | Try 2700 K, 4500 K and 6500 K. | The light shifts from warm to neutral to cool and Home Assistant reports the requested settings. |
| Physical buttons | Use the Glow's power, brightness and temperature buttons. Inspect the light controls when it is on. | Home Assistant follows the controls within a few seconds at default polling. |
| Unplug and reconnect | Note the entity ID. Unplug and reconnect the USB cable. Try a different port if a usable serial is present. | The entity becomes unavailable within a few seconds and recovers on its original ID. No duplicate appears. Record any power change the lamp makes on USB power-up. |
| Start-up state | With the USB cable connected, restart the app once while the lamp is off and once while it is on. | The app reads the existing state with no light flash or change. The entity becomes available again on its original ID. |
| Home Assistant rediscovery | Restart only Home Assistant Core using the UI. | Once Core and MQTT are ready, the same light reappears with current state. |
| Broker interruption | Stop Mosquitto Broker briefly. Change the lamp using its buttons, then start Mosquitto again. | Availability recovers without restarting the bridge. The entity reflects the light's current state without an unexpected switch-on. |
| App stop and host boot | Enable Start on boot and Watchdog. Stop the app from its Info page, start it, then reboot Home Assistant OS. | An intentional stop reports the light as unavailable and leaves its power alone. The app starts after the host reboot and publishes the same entity when USB and MQTT are ready. |
| Multiple lights, if available | Attach a second Litra Glow. Give the discovered devices different display names, operate them separately, then unplug one. | Two distinct entities appear. Each command affects only its light and unplugging one leaves the other available. |
| Offline command protection, optional | In the MQTT integration's **Configure → Listen to a topic** panel, listen to `homeassistant/light/+/config` and copy the test entity's `command_topic`. With the light off, publish `{"state":"ON"}` to that topic with **Retain** enabled. Restart the app and confirm again. Clear the test by publishing an empty retained payload to the same command topic. | The retained test payload switches the light on neither live nor at restart. Normal buttons still work after the test. |

Report each row as pass, fail or skipped. For a failure, include the action, LED behaviour, Home Assistant entity state, approximate timing and redacted log lines. Record whether the supplied cable worked if the three-metre cable failed.
