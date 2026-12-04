"""Home Assistant calendar, ownership and control lifecycle."""

import asyncio
from datetime import UTC, datetime, timedelta
from math import ceil

from homeassistant.components import persistent_notification
from homeassistant.core import callback
from homeassistant.exceptions import ConfigEntryError, HomeAssistantError
from homeassistant.helpers.event import (
    async_track_point_in_utc_time,
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers.start import async_at_started
from homeassistant.util import dt as dt_util

from .calendar import busy_event
from .const import DEFAULTS, DOMAIN
from .diary import DiaryError, Snapshot, changes, value
from .policy import lighting_windows, profile, qualifying, time_value

HORIZON = timedelta(days=14)
UNKNOWN = {"unknown", "unavailable"}


class OfficeManager:
    def __init__(self, hass, entry, store):
        self.hass = hass
        self.entry = entry
        self.store = store
        self.config = entry.data
        self.lock = asyncio.Lock()
        self.listeners = set()
        self.snapshot = None
        self.previous = None
        self.revision = 0
        self.data = {}
        self.display = {}
        self.calendar_event = None
        self.boundary = None
        self.subscriptions = []
        self.task = None
        self.pending = False
        self.stopped = False
        self.ready = False
        self.applied_profile = None
        self.last_command = None
        self.retry_at = None
        self.active_until = None
        self.last_warning = None

    @property
    def settings(self):
        return DEFAULTS | self.data.get("settings", {})

    @property
    def device_info(self):
        return {"identifiers": {(DOMAIN, self.entry.entry_id)}, "name": self.entry.title}

    async def load(self):
        state = await self.store.async_load() or {}
        self.data = state
        self.revision = state.get("revision", 0)
        try:
            self.snapshot = await self._load_snapshot(state.get("current"))
            self.previous = await self._load_snapshot(state.get("previous"))
        except Exception:
            raise ConfigEntryError(
                "The stored diary could not be read. A backup may be required."
            ) from None

    async def _load_snapshot(self, data):
        return await self.hass.async_add_executor_job(Snapshot.from_data, data) if data else None

    def preview(self, snapshot):
        return self.revision, changes(self.snapshot, snapshot)

    async def replace(self, snapshot, revision, *, rollback=False):
        async with self.lock:
            if revision != self.revision:
                raise DiaryError("The diary changed after the preview")
            current = self.snapshot
            update = {
                "current": snapshot.data(),
                "previous": current.data() if current else None,
                "revision": self.revision + 1,
                "import_error": None,
                "last_import": snapshot.import_time.isoformat()
                if not rollback
                else self.data.get("last_import"),
            }
            await self.save(update)
            self.previous, self.snapshot = current, snapshot
            self.revision += 1
        self.publish()
        self.request_refresh()

    async def import_failed(self, reason):
        async with self.lock:
            try:
                await self.save({"import_error": reason})
            except OSError:
                # Keep in-memory diagnostics if the store is temporarily unwritable.
                self.data = self.data | {"import_error": reason}
        self.publish()
        self.request_refresh()

    async def save(self, update):
        next_data = self.data | update
        await self.store.async_save(next_data)
        # Store reports write failures in Core's log. Verify the durable value
        # before accepting an import or issuing the first automatic command.
        if await self.store.async_load() != next_data:
            raise OSError("Office meeting lighting data could not be saved")
        self.data = next_data

    async def set_settings(self, update):
        async with self.lock:
            await self.save({"settings": self.settings | update})
        self.publish()
        self.request_refresh()

    async def override(self, enable):
        async with self.lock:
            until = None
            if enable:
                mode = self.settings["override_mode"]
                if mode == "For a set time":
                    until = dt_util.utcnow().timestamp() + self.settings["override_minutes"] * 60
                elif mode == "Until meeting ends":
                    now = dt_util.utcnow().timestamp()
                    until = (
                        self.active_until if self.active_until and self.active_until > now else None
                    )
            # Explicit manual control ends the old ownership session. Resuming
            # within a meeting starts a new session with the current light state.
            await self.save(
                {
                    "manual": enable,
                    "override_until": until,
                    **({"ownership": None} if enable else {}),
                }
            )
            self.applied_profile = None
        self.publish()
        self.request_refresh()

    async def preset(self):
        async with self.lock:
            light = self.hass.states.get(self.config["light"])
            if light is None or light.state not in {"on", "off"}:
                raise HomeAssistantError("The selected light is unavailable")
            await self.command("turn_on", self.meeting_profile(light.attributes))

    def meeting_profile(self, attributes):
        settings = self.settings
        return profile(
            attributes, max(1, round(settings["brightness"] * 255 / 100)), settings["kelvin"]
        )

    def start(self):
        self.subscriptions.append(async_at_started(self.hass, self.started))
        entities = [
            self.config[key]
            for key in ("light", "source_calendar", "occupancy", "schedule")
            if self.config.get(key)
        ]
        self.subscriptions.append(
            async_track_state_change_event(self.hass, entities, self.request_refresh)
        )
        self.subscriptions.append(
            async_track_time_interval(self.hass, self.request_refresh, timedelta(minutes=1))
        )

    @callback
    def started(self, *_):
        self.ready = True
        self.request_refresh()

    @callback
    def request_refresh(self, *_):
        if not self.ready or self.stopped:
            return
        self.pending = True
        if self.task is None or self.task.done():
            self.task = self.entry.async_create_background_task(
                self.hass, self.refresh_loop(), "Office meeting lighting", eager_start=False
            )

    async def stop(self):
        self.stopped = True
        for unsubscribe in self.subscriptions:
            unsubscribe()
        self.clear_boundary()
        if self.task and not self.task.done():
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass

    async def refresh_loop(self):
        while self.pending and not self.stopped:
            self.pending = False
            try:
                async with self.lock:
                    await self.reconcile()
            except Exception:
                # A service or storage failure must stay recoverable, without
                # exposing calendar payloads or provider exception messages.
                self.display["automation_status"] = "Waiting to retry"
                self.publish()

    def source_status(self, now):
        source = self.config.get("source_calendar")
        if source:
            state = self.hass.states.get(source)
            available = state is not None and state.state not in UNKNOWN
            return available, "External source" if available else "Unavailable"
        if self.snapshot is None:
            return False, "Awaiting diary"
        if not self.snapshot.keep_titles and (self.settings["include"] or self.settings["exclude"]):
            return False, "Title filters need a titled diary"
        today = dt_util.as_local(now).date()
        if not self.snapshot.covers(today):
            expired = self.snapshot.coverage_end and today > self.snapshot.coverage_end
            return False, "Coverage expired" if expired else "Outside coverage"
        if (now - self.snapshot.import_time) >= timedelta(days=self.settings["stale_days"]):
            return True, "Update due"
        if self.snapshot.coverage_end:
            if (self.snapshot.coverage_end - today).days <= self.settings["warn_days"]:
                return True, "Coverage ending"
            return True, "Current"
        return True, "Coverage unknown"

    async def read_diary(self, now):
        zone = dt_util.DEFAULT_TIME_ZONE
        start = (now - timedelta(days=1)).astimezone(zone)
        end = (now + HORIZON).astimezone(zone)
        if self.snapshot is None:
            return []
        events = await self.hass.async_add_executor_job(self.snapshot.events, start, end)
        now_value = now.timestamp()
        next_events = (
            event
            for event in events
            if value(event.transparency) != "TRANSPARENT"
            and time_value(event.end or event.start, zone) > now_value
        )
        upcoming = min(next_events, key=lambda event: time_value(event.start, zone), default=None)
        self.calendar_event = busy_event(upcoming) if upcoming else None
        return events

    async def get_events(self, now, diary):
        source = self.config.get("source_calendar")
        if source:
            start = now - timedelta(days=1)
            end = now + HORIZON
            async with asyncio.timeout(20):
                reply = await self.hass.services.async_call(
                    "calendar",
                    "get_events",
                    {
                        "entity_id": source,
                        "start_date_time": start.isoformat(),
                        "end_date_time": end.isoformat(),
                    },
                    blocking=True,
                    return_response=True,
                )
            return reply[source]["events"]
        return [
            {
                "start": event.start,
                "end": event.end,
                "summary": event.summary,
                "transparency": value(event.transparency),
                "status": value(event.status),
            }
            for event in diary
        ]

    async def occupation(self, now):
        occupancy = self.config.get("occupancy")
        if not occupancy:
            return True, None
        if self.hass.states.is_state(occupancy, "on"):
            if self.data.get("absent_since") is not None:
                await self.save({"absent_since": None})
            return True, None
        owned = self.data.get("ownership") is not None
        grace = self.settings["absence_grace"] * 60
        since = self.data.get("absent_since")
        if owned and grace and since is None:
            await self.save({"absent_since": now})
            since = now
        if owned and grace and since is not None and now < since + grace:
            return True, since + grace
        return False, None

    async def reconcile(self):
        now = dt_util.utcnow()
        clock = now.timestamp()
        usable, freshness = self.source_status(now)
        events = []
        self.calendar_event = None
        try:
            diary = await self.read_diary(now)
        except DiaryError:
            diary = []
            if not self.config.get("source_calendar"):
                usable, freshness = False, "Read failed"
        if usable:
            try:
                events = await self.get_events(now, diary)
            except Exception:
                usable = False
                freshness = "Read failed"

        settings = self.settings
        meetings = qualifying(
            events,
            dt_util.DEFAULT_TIME_ZONE,
            settings["ignore_all_day"],
            settings["include"],
            settings["exclude"],
        )
        windows = lighting_windows(meetings, settings["lead"], settings["trail"], settings["gap"])
        active = next((item for item in windows if item.start <= clock < item.end), None)
        upcoming = next((item for item in meetings if clock < item.start), None)
        activation = next((item.start for item in windows if clock < item.start), None)
        self.active_until = active.end if active else None

        override_until = self.data.get("override_until")
        if self.data.get("manual") and override_until is not None and override_until <= clock:
            await self.save({"manual": False, "override_until": None})
            override_until = None

        present, absence_end = await self.occupation(clock)
        schedule = self.config.get("schedule")
        working = not schedule or self.hass.states.is_state(schedule, "on")
        light = self.hass.states.get(self.config["light"])
        light_available = light is not None and light.state in {"on", "off"}
        wanted = bool(active and usable and working and present and settings["automatic"])
        self.retry_at = None
        try:
            status = await self.reconcile_light(light if light_available else None, wanted)
        except HomeAssistantError, OSError, TimeoutError:
            status = "Waiting to retry"
        active_meeting = any(item.start <= clock < item.end for item in meetings)
        self.display.update(
            {
                "automation_status": status,
                "meeting_status": (
                    "Unavailable"
                    if not usable
                    else "In a meeting"
                    if active_meeting
                    else "No qualifying meeting"
                ),
                "calendar_available": usable,
                "light_available": light_available,
                "freshness": freshness,
                "next_start": at(upcoming.start) if upcoming else None,
                "next_end": at(upcoming.end) if upcoming else None,
                "minutes_to_meeting": ceil((upcoming.start - clock) / 60) if upcoming else None,
                "next_activation": at(activation) if activation is not None else None,
                "minutes_to_activation": ceil((activation - clock) / 60)
                if activation is not None
                else None,
            }
        )
        self.remind(now)
        self.schedule_boundary(
            clock, active.end if active else activation, absence_end, override_until, self.retry_at
        )
        self.publish()

    async def reconcile_light(self, light, wanted):
        if self.data.get("manual"):
            return "Manual override"
        if light is None:
            self.applied_profile = None
            self.last_command = None
            return "Light unavailable"
        ownership = self.data.get("ownership")
        if wanted:
            if ownership is None:
                ownership = {
                    "on": light.state == "on",
                    "brightness": light.attributes.get("brightness"),
                    "kelvin": light.attributes.get("color_temp_kelvin"),
                }
                await self.save({"ownership": ownership})
                self.applied_profile = None
                self.last_command = None
            data = self.meeting_profile(light.attributes)
            if light.state == "off" or self.applied_profile != data:
                if await self.retry_command("turn_on", data):
                    self.applied_profile = data
            return "Meeting lighting"
        if ownership is None:
            return "Waiting for meeting" if self.settings["automatic"] else "Automatic lighting off"
        restore_on = self.settings["end_behaviour"] == "Restore previous" and ownership["on"]
        data = (
            profile(light.attributes, ownership.get("brightness"), ownership.get("kelvin"))
            if restore_on
            else {}
        )
        data = {key: val for key, val in data.items() if val is not None}
        if light_matches(light, restore_on, data):
            await self.save({"ownership": None})
            self.applied_profile = None
            return "Waiting for meeting" if self.settings["automatic"] else "Automatic lighting off"
        await self.retry_command("turn_on" if restore_on else "turn_off", data)
        return "Restoring" if restore_on else "Switching off"

    async def retry_command(self, service, data):
        now = self.hass.loop.time()
        if self.last_command and self.last_command[:2] == (service, data):
            delay = self.last_command[2] + 5 - now
            if delay > 0:
                self.retry_at = dt_util.utcnow().timestamp() + delay
                return False
        self.last_command = service, data, now
        await self.command(service, data)
        return True

    async def command(self, service, data):
        async with asyncio.timeout(15):
            await self.hass.services.async_call(
                "light", service, {"entity_id": self.config["light"], **data}, blocking=True
            )

    def remind(self, now):
        issues = []
        if self.settings["reminders"]:
            if self.snapshot and not self.config.get("source_calendar"):
                if now - self.snapshot.import_time >= timedelta(days=self.settings["stale_days"]):
                    issues.append("The diary is due for an update.")
                if self.snapshot.coverage_end:
                    days = (self.snapshot.coverage_end - dt_util.as_local(now).date()).days
                    if days < 0:
                        issues.append("Diary coverage has expired.")
                    elif days <= self.settings["warn_days"]:
                        issues.append("Diary coverage is ending soon.")
            if self.data.get("import_error"):
                issues.append("A diary replacement failed. The previous valid diary was kept.")
        message = "\n\n".join(issues)
        if message == self.last_warning:
            return
        self.last_warning = message
        key = f"{DOMAIN}_{self.entry.entry_id}"
        if message:
            persistent_notification.async_create(self.hass, message, "Office meeting lighting", key)
        else:
            persistent_notification.async_dismiss(self.hass, key)

    def clear_boundary(self):
        if self.boundary is not None:
            self.boundary()
            self.boundary = None

    def schedule_boundary(self, now, *values):
        self.clear_boundary()
        future = [value for value in values if value is not None and value > now]
        if future:
            self.boundary = async_track_point_in_utc_time(
                self.hass, self.request_refresh, at(min(future))
            )

    @callback
    def publish(self):
        for listener in tuple(self.listeners):
            listener()


def at(timestamp):
    return datetime.fromtimestamp(timestamp, UTC)


def light_matches(light, power, data):
    if light.state != ("on" if power else "off"):
        return False
    tolerances = {"brightness": 3, "color_temp_kelvin": 50}
    for key, intended in data.items():
        readback = light.attributes.get(key)
        if not isinstance(readback, int | float) or abs(readback - intended) > tolerances[key]:
            return False
    return True
