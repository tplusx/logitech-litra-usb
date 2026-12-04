"""Expose the managed diary as a stable, privacy-preserving calendar."""

from datetime import datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from .diary import DiaryError, value
from .entity import OfficeEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([DiaryCalendar(entry.runtime_data)])


class DiaryCalendar(OfficeEntity, CalendarEntity):
    def __init__(self, manager):
        super().__init__(manager, "diary", "Diary")
        self.revision = manager.revision

    def refresh_state(self):
        super().refresh_state()
        if self.revision != self.manager.revision:
            self.revision = self.manager.revision
            self.async_update_event_listeners()

    @property
    def available(self):
        return self.manager.snapshot is not None

    @property
    def event(self):
        return self.manager.calendar_event

    @property
    def extra_state_attributes(self):
        return {"snapshot_revision": self.manager.revision}

    async def async_get_events(self, hass, start_date, end_date):
        snapshot = self.manager.snapshot
        if snapshot is None:
            return []
        try:
            events = await hass.async_add_executor_job(snapshot.events, start_date, end_date)
        except DiaryError:
            raise HomeAssistantError("The selected diary range could not be read") from None
        busy = (busy_event(event) for event in events if value(event.transparency) != "TRANSPARENT")
        return [event for event in busy if event is not None]


def busy_event(event):
    start = event.start
    end = event.end or start + timedelta(minutes=1)
    if isinstance(start, datetime) and start.tzinfo is None:
        start = start.replace(tzinfo=dt_util.DEFAULT_TIME_ZONE)
    if isinstance(end, datetime) and end.tzinfo is None:
        end = end.replace(tzinfo=dt_util.DEFAULT_TIME_ZONE)
    try:
        return CalendarEvent(
            start=start,
            end=end,
            summary="Busy",
            uid=event.uid,
            recurrence_id=str(event.recurrence_id) if event.recurrence_id else None,
        )
    except HomeAssistantError:
        # CalendarEntity validation is independent of the controller's
        # timestamp comparisons. One invalid display event cannot block it.
        return None
