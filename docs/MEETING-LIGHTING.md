# Set up meeting lighting

The v0.2.0 candidate is a Home Assistant automation blueprint. It needs **Home Assistant Core 2026.12 or later**, one calendar entity and one light entity. Keep the [accepted v0.1.0 Logitech Litra USB app](https://github.com/tplusx/logitech-litra-usb/releases/tag/v0.1.0) installed if you use a Glow.

## Import an Outlook diary file

1. If your employer permits calendar exports, open **Calendar** in classic Outlook and select the diary. Choose **File → Save Calendar → More Options**. Select a date range that covers upcoming meetings, choose **Availability only** if available, and save an iCalendar `.ics` file. If you need title filters, use the least detail that supplies the approved titles. Use an employer-approved way to transfer the file to the browser where you open Home Assistant. [Microsoft Outlook export guide](https://support.microsoft.com/en-us/outlook/export-an-outlook-calendar-to-google-calendar)
2. In Home Assistant, open **Settings → Devices & services → Add integration → Local Calendar**. Give it a neutral name, such as **Work availability 01**. Choose **Upload an iCalendar file (.ics)**, then select your file and finish setup.
3. Open **Calendar** from the sidebar. Confirm the newly imported calendar shows the expected meetings and local start times. If you use a limited export, check that its coverage includes today and upcoming meetings.

Home Assistant accepts the file during creation. Core 2026.12 has a native upload flow and removes the old stored file when its integration entry is deleted. It has no in-place replacement flow. [Local Calendar integration](https://www.home-assistant.io/integrations/local_calendar/) · [Upload flow source](https://github.com/home-assistant/core/blob/2026.12.0/homeassistant/components/local_calendar/config_flow.py) · [Entry removal source](https://github.com/home-assistant/core/blob/2026.12.0/homeassistant/components/local_calendar/__init__.py)

### Replace the previous diary export

1. Export a fresh snapshot for the planning window you want. Create a **new Local Calendar** using the steps above and a different name, such as **Work availability 02**.
2. In **Calendar**, check the replacement. Check a moved meeting at its new time and confirm a removed or cancelled meeting is absent. Keep the old calendar as a fallback while checking.
3. Open **Settings → Automations & scenes**, select your **Meeting Lighting Controller** automation and change its **Calendar** input to the newly imported calendar. Save. Keep the same light and ownership toggle. Only the selected calendar drives the light, so a meeting present in both files is processed from the new snapshot alone.
4. After checking the automation, open **Settings → Devices & services → Local Calendar**, find the old entry by name, then use its menu to **Delete** it. Keep the selected calendar. Deleting the old entry removes its live events.

The snapshot only reflects the last export. Replace it after material scheduling changes or before the covered date range runs out. If your Outlook version lacks **Save Calendar**, use an approved export supplied by your employer or an approved subscription when available. The workflow uses Home Assistant's UI and the Outlook export already available to you.

## Optional approved Outlook subscription

Use this only if your employer already provides or explicitly permits an ICS subscription address for this purpose. Prefer free/busy detail. Treat the address as a credential and keep it off shared screens and out of messages.

1. Open **Settings → Devices & services → Add integration → Remote Calendar**.
2. Paste the approved HTTPS ICS address into the URL field. Keep SSL certificate verification enabled. Complete setup, then check the calendar in the sidebar. Select this calendar in the automation.
3. Expect a daily normal refresh on Core 2026.12. If you need an immediate check, use **Tools → Actions → Home Assistant Core Integration: Update entity** and select the remote calendar. A forced refresh is still subject to the publisher's cache. Use a fresh file if you need a predictable snapshot for acceptance.

Some Outlook publishing links are readable by anyone holding the URL. Keep the sharing level within employer policy. Use manual import if an approved feed is unavailable. [Microsoft calendar sharing guidance](https://support.microsoft.com/en-us/outlook/sharing/share-an-outlook-calendar-as-view-only-with-others) · [Remote Calendar integration](https://www.home-assistant.io/integrations/remote_calendar/) · [Native refresh interval](https://github.com/home-assistant/core/blob/2026.12.0/homeassistant/components/remote_calendar/coordinator.py)

## Create the lighting automation

1. Open **Settings → Devices & services → Helpers → Create helper → Toggle**. Name it **Desk meeting light ownership**. Leave it off. Use a dedicated ownership toggle for each lighting automation and leave it under automation control.
2. Open **Settings → Automations & scenes → Blueprints → Import blueprint**. Paste the [candidate blueprint URL](https://github.com/tplusx/logitech-litra-usb/blob/v0.2.0-candidate/blueprints/automation/logitech_litra_usb/meeting_lighting_controller.yaml) and select **Preview**, then **Import**. [Home Assistant blueprint import](https://www.home-assistant.io/docs/automation/using_blueprints/)
3. Use the blueprint to create an automation. Select your calendar, your light and the ownership toggle. Give the automation a name such as **Desk meeting lighting** and save.
4. Optionally expand **Light settings** to change brightness (default 75%), colour temperature (4500 K), advance and delay (both zero minutes) or the minimum off gap. A five-minute gap keeps the light on if the next qualifying lighting window starts within five minutes of the previous one ending. Colour temperature is applied only to compatible lights and is limited to the entity's range.
5. Optionally set **Calendar filters and schedule**. All-day events are ignored by default. Enter comma-separated title substrings for inclusion or exclusion. Matching is case-insensitive and exclusions win. You can also create and select a native **Schedule** helper for working days and hours or a separate **Toggle** helper to pause automatic lighting. The calendar check runs at least every minute while Home Assistant is running and the automation is enabled.

To pause safely, turn off the optional **Enable meeting lighting** toggle and leave the automation enabled long enough to clear its ownership. If you disable the automation itself, switch off any light it currently owns and reset the ownership toggle yourself. Use the [acceptance checklist](CALENDAR-ACCEPTANCE.md) before relying on it for your diary.

## Recovery and filtering

- The light stays on through overlapping or adjacent qualifying meetings. An owned light switches off when the final window ends, the selected calendar becomes unavailable, a query fails, or the optional schedule or enable helper stops permitting control. It retries after the light becomes available again. The ownership toggle survives normal Home Assistant restarts and is cleared after Home Assistant reads the light as off.
- If a compatible calendar comes back during an active meeting, the automation applies the meeting settings again. A light being controlled independently is left alone when the calendar is unavailable and the ownership toggle is off. Starting a qualifying meeting can take ownership of a light that is already on. When that meeting ends, this version switches it off. Manual intervention during an active meeting can be followed by normal automatic control.
- New or updated bookings may take up to a minute to reconcile after the calendar provider exposes them. If Home Assistant or the light is offline, the next action runs after recovery. Remote subscriptions and old exports can return stale but apparently valid data.
- Local Calendar and Remote Calendar on Core 2026.12 suppress cancelled events. The blueprint also honours cancellation, decline and free/transparent values if a calendar exposes them to the action response. Outlook attendee responses and free/busy flags do not reliably reach those native calendar entities. Use minimal exports, an approved availability feed or neutral title filters where you need more control. [Calendar action](https://www.home-assistant.io/actions/calendar.get_events/) · [Local Calendar cancellation handling](https://github.com/home-assistant/core/blob/2026.12.0/homeassistant/components/local_calendar/calendar.py)

## Protect calendar data

- Use dummy meetings during setup. Keep actual diary files, calendar URLs and event details out of this repository, public issue reports and test fixtures. Keep exports only where your employer permits and remove old copies when you no longer need them.
- The USB bridge processes light commands only. Calendar data stays in Home Assistant and its selected calendar provider. The blueprint publishes no event details and sets stored automation traces to zero. Home Assistant itself can expose details in the Calendar UI, entity attributes, history and backups. Restrict access and retention accordingly. Use the lowest detail level allowed by your employer, and review Recorder exclusions if calendar history is unnecessary.
- Keep native calendar debug logging off when using real data. Remote Calendar fetch debug messages can include the subscription URL. Avoid sharing Home Assistant diagnostics, native parser error details or traces from a real calendar. If a link leaks, ask the publisher to revoke or rotate it. [Home Assistant Recorder](https://www.home-assistant.io/integrations/recorder/) · [Home Assistant backups](https://www.home-assistant.io/common-tasks/general/backups/)
