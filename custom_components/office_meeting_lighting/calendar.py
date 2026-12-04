"""Expose the managed diary as a stable, privacy-preserving calendar."""

from datetime import timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.exceptions import HomeAssistantError

from .diary import DiaryError, value
from .entity import OfficeEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([DiaryCalendar(entry.runtime_data)])


class DiaryCalendar(OfficeEntity, CalendarEntity):
    def __init__(self, manager):
        super().__init__(manager, "diary", "Diary")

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
        return [busy_event(event) for event in events if value(event.transparency) != "TRANSPARENT"]


def busy_event(event):
    return CalendarEvent(
        start=event.start,
        end=event.end or event.start + timedelta(minutes=1),
        summary="Busy",
        uid=event.uid,
        recurrence_id=str(event.recurrence_id) if event.recurrence_id else None,
    )
