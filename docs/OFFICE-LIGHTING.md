# Office Meeting Lighting v0.3.0 candidate

The candidate adds an Outlook diary and desk-light controller to Home Assistant Core. It uses the Logitech Litra light already present in Home Assistant. The USB app stays on v0.1.0 with Protection mode enabled. Install and validate the candidate with synthetic meetings before switching to your private Outlook export.

## Install on the Home Assistant OS mini PC

The candidate is validated in CI against Home Assistant Core **2026.12.0**.

1. In **Settings → System → Backups**, make a Home Assistant backup. Photograph or note the v0.2 automation's light, calendar, filters, brightness, colour temperature, offsets, gap and schedule settings. Check **Settings → System → General** for the correct time zone, for example **Europe/London** if the diary uses UK time.
2. On a personal computer, download and extract the [candidate ZIP](https://github.com/tplusx/logitech-litra-usb/archive/refs/heads/v0.3.0-candidate.zip). Use your existing Home Assistant file access, or install **Samba share** from **Settings → Apps → Install app**. Give Samba a dedicated username and password and start it. From Windows File Explorer, open `\\<mini-PC-IP>\config`. [Home Assistant OS Samba setup](https://www.home-assistant.io/common-tasks/os/#installing-and-using-the-samba-share-app)
3. In the Home Assistant configuration share, create `custom_components` if needed. Copy the extracted **office_meeting_lighting** folder from inside the ZIP's `custom_components` directory into it. Check that the result is `/config/custom_components/office_meeting_lighting/manifest.json`. Stop Samba after copying if you enabled it for this step only.
4. In **Settings → System**, use the power menu and select **Restart Home Assistant**. After Core starts, go to **Settings → Devices & services → Add integration**, search for **Office Meeting Lighting** and select your existing MQTT Litra light. Keep the default name if you plan to use the dashboard example. Leave **Existing Home Assistant calendar** blank for the managed Outlook diary. Occupancy and working hours are optional. The candidate starts with automatic lighting off.
5. Open **Settings → Devices & services → Office Meeting Lighting → Configure → Update Outlook diary**. Follow the import instructions below with a [synthetic diary](V0.3-ACCEPTANCE.md#make-a-synthetic-meeting). The integration creates a stable **Diary** calendar and controls and diagnostics on the **Office meeting lighting** device.
6. If using the dashboard, install it with the steps below. Copy the v0.2 meeting profile and timing into the new number controls. Use **Configure → Meeting filters and reminders** for matching and all-day settings. Select **Switch off** for the v0.2 end behaviour or **Restore previous** to retain the pre-meeting state.
7. At a quiet time, wait for v0.2 to finish its current lighting block and verify its ownership helper is off. Disable the old automation in **Settings → Automations & scenes**. Keep the automation, its helpers and its Local Calendar. Turn on the candidate's **Automatic meeting lighting** switch. Only one controller should own this light.

## Update the Outlook diary

1. In Outlook Classic, use **Calendar → File → Save Calendar → More Options** and set the date range. Choose **Availability only** if it meets your needs and is allowed by your employer. Transfer the file to the computer that can open your Home Assistant UI using an approved method. [Outlook Classic calendar export](https://support.microsoft.com/en-us/outlook/export-an-outlook-calendar-to-google-calendar)
2. In **Office Meeting Lighting → Configure → Update Outlook diary**, choose the full `.ics` export. Enter the same start and end dates you chose in Outlook, inclusive. Leave dates blank only when coverage is unknown. Leave **Keep titles for private filtering** off by default. To use title filters with the managed diary, import a permitted limited-detail export with that option and configure the phrases under **Meeting filters and reminders**.
3. Submit to see the count and changes against the current diary. The counts represent event records. A recurring series and its exceptions can each count once. Free time records can appear in the count and are excluded from lighting. A zero-event diary is valid. Review the dates and counts, then turn on **Confirm replacement** and submit. Home Assistant confirms the options were saved. **Last successful import** and **Calendar freshness** show the new result.
4. Repeat with the new export whenever the diary changes. The replacement keeps the calendar entity ID and reevaluates the light immediately. A failed import or abandoned preview leaves the active calendar in place. To undo a confirmed change, choose **Configure → Restore previous diary**, review the preview and confirm. One prior snapshot is kept. A rollback preserves the selected snapshot's original age and coverage, while **Last successful import** still reflects the last upload.

**Diary update interval** and **Coverage warning lead time** control reminders in the Home Assistant notifications panel. Stale diaries remain usable within known coverage and show **Update due**. Expired or out-of-range diaries block new activation and finish existing ownership. A valid empty diary shows **No qualifying meeting**. A blank coverage end shows **Coverage unknown** after a fresh import. Dates come from the export range you enter.

Use **Reconfigure** on the integration entry to select a native Local Calendar or another permitted Home Assistant calendar. That uses the selected provider's events and availability. Use the [native Local Calendar replacement workflow](MEETING-LIGHTING.md) to maintain that calendar. The managed diary continues to have its own stable entity.

## Daily controls

| Control | Behaviour |
| --- | --- |
| Automatic meeting lighting | Switches the controller on or off. Switching off ends an owned lighting block and applies the configured end behaviour once the light is reachable. An unowned light stays as it is. |
| Manual override | Suspends commands immediately. You can use the app, dashboard or the physical Litra buttons. It survives a restart. Turning it off reconciles the current diary, schedule and occupancy and applies the preset if a meeting is currently eligible. |
| Override expiry | Choose **Until resumed**, **For a set time**, or **Until meeting ends** before starting an override. Meeting-end expiry uses the end of the current lighting block when you turn on the switch. If there is no current block, resume manually. |
| Meeting lighting preset | Sends the chosen brightness and colour temperature as a manual action. Enable manual override first if you want full control during an active lighting block. |
| End of meeting | **Switch off** powers off an owned light. **Restore previous** restores the captured power state and the supported brightness and colour temperature if the light was on. Manual override takes precedence and relinquishes ownership. |
| Optional occupancy | Choose an existing office occupancy binary sensor in **Reconfigure**. Only `on` permits activation. An off, unknown or unavailable sensor prevents activation. If the light is owned, the configured grace period allows a brief absence before ending ownership. |
| Optional working hours | Create a **Schedule** helper under **Settings → Devices & services → Helpers**, then choose it in **Reconfigure**. The schedule must be on for automatic operation. |

Upcoming times and the activation countdown describe the filtered diary and its offsets. Presence, working hours, manual override and the automatic switch decide whether the light actually activates.

## Install the dashboard

1. In **Settings → Devices & services → Entities**, find your existing Litra light and copy its entity ID, for example `light.litra_glow`.
2. Open the [dashboard YAML](../dashboards/office-meeting-lighting.yaml). Copy the entire file and replace `light.replace_with_your_litra` with your Litra entity ID. If you changed the integration's default name or if there are duplicate entities, look up the actual Office Meeting Lighting entity IDs and substitute them too.
3. In **Settings → Dashboards → Add dashboard**, create a dashboard from scratch called **Office lighting** and open it. Enter edit mode and open **⋮ → Raw configuration editor**. Paste the adjusted YAML, save and exit edit mode. The layout uses native [sections and card features](https://www.home-assistant.io/dashboards/sections/).
4. **Update Outlook diary** opens the integration page. Select **Configure** there to use Home Assistant's authenticated file picker. If the navigation link differs on your Core version, use **Settings → Devices & services → Office Meeting Lighting**.

## Roll back

1. Turn off **Automatic meeting lighting** and let any existing automatic ownership finish. Check **Meeting light ownership** and the actual light. If USB is disconnected, reconnect it and let the controller complete the pending restore first. If you want to leave the light exactly as you set it, turn on **Manual override** to relinquish ownership.
2. Re-enable the v0.2 automation and its optional enable helper. Check that its Local Calendar is selected and up to date. Verify a synthetic meeting starts and finishes. The [v0.2.0 release](https://github.com/tplusx/logitech-litra-usb/releases/tag/v0.2.0) contains the original blueprint.
3. To uninstall the candidate, remove **Office Meeting Lighting** from **Settings → Devices & services**, delete only its `office_meeting_lighting` folder and restart Core. Remove the candidate dashboard if desired. Integration removal deletes its current and previous snapshots. Older backups can still contain them.

See the [security review](V0.3-SECURITY.md) before uploading real work data and use the [live acceptance checklist](V0.3-ACCEPTANCE.md) on your mini PC.
