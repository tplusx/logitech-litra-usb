# v0.2.0 calendar acceptance checklist

## User-reported live results

| Check | Result |
| --- | --- |
| Blueprint import, helper setup and Local Calendar | Passed |
| Light activation at meeting start and deactivation at meeting end | Passed |
| Outlook Classic ICS export, import into Home Assistant and control from the imported diary | Passed |
| Overlapping and back-to-back meetings | Passed |
| Configurable start and end offsets, minimum gap and ignoring all-day events | Passed |
| USB disconnection and reconnection during a meeting | Passed |
| Replacing an Outlook diary export without duplicate or obsolete meetings | Passed |
| Meeting title filters | Unverified |
| Enable or disable meeting lighting with the toggle | Unverified |
| Home Assistant restart during a meeting | Unverified |
| Calendar unavailability and recovery | Unverified |
| Approved remote subscription, optional working schedule and reconnect after the final window | No reported live result |

The user authorised v0.3 development with the outstanding checks. Results above describe the actual installation; see the [separate automated results](V0.2-RELEASE-READINESS.md#executed-and-pending-checks).

## Repeat the checks

Test on your Home Assistant host after following the [setup guide](MEETING-LIGHTING.md). Use a synthetic diary and record each row as pass, fail or skipped. Note the Home Assistant version and expected versus actual light behaviour. Share redacted timings and avoid sending a real diary export, meeting titles or feed URL.

| Check | How to test | Expected result |
| --- | --- | --- |
| File import and time zone | Import an approved dummy `.ics` file with a near-future meeting. Check its local start time in **Calendar**. | An event appears once with the expected time. Keep the confirmed v0.1.0 USB light available. |
| Replacement | Export or prepare a second file that moves a meeting, drops another and keeps one with the same UID. Import the replacement, switch the automation's calendar input and delete the old entry once verified. | The moved meeting appears only at the new time, the removed event is absent and the unchanged meeting runs once. |
| Start and finish | Set up a short meeting and save the automation. Use default settings initially. | The light turns on at the start at 75% and about 4500 K on a Glow. It switches off at the end. |
| Overlap and consecutive meetings | Arrange A and B to overlap, and start C exactly when B ends. | The light stays on across both boundaries and turns off after C. |
| Offsets and gap | Configure two minutes of lead time, one minute after the meeting and a three-minute gap. Try adjacent lighting windows with a short gap, then with a larger one. | It follows the offsets, stays on through the short gap and turns off across the larger gap. Allow up to a minute for reconciliation when a trigger is missed. |
| Filters | Add an all-day event, an excluded title, a qualifying title and optionally a cancelled event. Apply a working schedule for one trial. | Only the qualifying timed event in the permitted schedule changes the light. |
| Restart | Restart Home Assistant Core during a dummy meeting, and check again after that meeting ends. | During the meeting it recovers the desired light state. After the meeting it clears ownership and switches the light off when available. |
| Calendar unavailable | Outside a meeting, manually turn on an unowned light and temporarily disable the test calendar integration. Repeat with a meeting-owned light. Re-enable the calendar during the meeting. | The unowned light stays as it was. The owned light goes off within the next healthy reconciliation, then the active meeting can reclaim it when the calendar comes back. |
| Light recovery | Unplug a meeting-owned Glow. Reconnect it once during a meeting and once after the final meeting ends. | It recovers the meeting state while a meeting is active, or switches off and clears ownership after the final window. |
| Optional approved subscription | Add a permitted Remote Calendar feed with dummy data. Confirm the scheduled time and verify how quickly an upstream change appears. | The feed drives the same blueprint, and observed refresh lag matches the provider's behaviour. Keep this row skipped unless you have permission. |
