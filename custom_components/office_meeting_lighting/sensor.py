"""Diary freshness and meeting timing without event titles."""

from datetime import UTC, datetime

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity

from .entity import OfficeEntity

PROPERTIES = (
    ("automation_status", "Automation status", None),
    ("meeting_status", "Meeting status", None),
    ("freshness", "Calendar freshness", None),
    ("source", "Calendar source", None),
    ("import_count", "Imported events", None),
    ("last_import", "Last successful import", SensorDeviceClass.TIMESTAMP),
    ("coverage_start", "Coverage start", SensorDeviceClass.DATE),
    ("coverage_end", "Coverage end", SensorDeviceClass.DATE),
    ("next_start", "Next meeting start", SensorDeviceClass.TIMESTAMP),
    ("next_end", "Next meeting end", SensorDeviceClass.TIMESTAMP),
    ("minutes_to_meeting", "Minutes to next meeting", None),
    ("next_activation", "Next scheduled activation", SensorDeviceClass.TIMESTAMP),
    ("minutes_to_activation", "Minutes to activation", None),
    ("import_error", "Import error", None),
    ("override_until", "Manual override until", SensorDeviceClass.TIMESTAMP),
)


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([OfficeSensor(entry.runtime_data, *item) for item in PROPERTIES])


class OfficeSensor(OfficeEntity, SensorEntity):
    def __init__(self, manager, key, name, device_class):
        super().__init__(manager, key, name)
        self._attr_device_class = device_class
        if key.startswith("minutes_to"):
            self._attr_native_unit_of_measurement = "min"

    @property
    def native_value(self):
        manager = self.manager
        snapshot = manager.snapshot
        if self.key in {"coverage_start", "coverage_end"}:
            return getattr(snapshot, self.key) if snapshot else None
        if self.key == "last_import":
            stored = manager.data.get(self.key)
            return datetime.fromisoformat(stored) if stored else None
        if self.key == "import_count":
            return (
                sum(
                    getattr(event.status, "value", None) != "CANCELLED"
                    for event in snapshot.calendar.events
                )
                if snapshot
                else None
            )
        if self.key == "source":
            return (
                "Home Assistant calendar"
                if manager.config.get("source_calendar")
                else "Managed Outlook diary"
            )
        if self.key == "import_error":
            return manager.data.get("import_error") or "None"
        if self.key == "override_until":
            stored = manager.data.get(self.key)
            return datetime.fromtimestamp(stored, UTC) if stored else None
        return manager.display.get(self.key)
