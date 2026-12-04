"""Expose user-editable lighting and freshness settings."""

from homeassistant.components.number import NumberEntity, NumberMode

from .entity import OfficeEntity

CONTROLS = (
    ("brightness", "Meeting brightness", 1, 100, 1, "%"),
    ("kelvin", "Meeting colour temperature", 2000, 9000, 100, "K"),
    ("lead", "Start offset", 0, 120, 1, "min"),
    ("trail", "Finish offset", 0, 120, 1, "min"),
    ("gap", "Minimum off gap", 0, 120, 1, "min"),
    ("absence_grace", "Absence grace period", 0, 60, 1, "min"),
    ("override_minutes", "Manual override duration", 1, 720, 1, "min"),
    ("stale_days", "Diary update interval", 1, 90, 1, "d"),
    ("warn_days", "Coverage warning lead time", 0, 30, 1, "d"),
)


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([OfficeNumber(entry.runtime_data, *item) for item in CONTROLS])


class OfficeNumber(OfficeEntity, NumberEntity):
    _attr_mode = NumberMode.BOX

    def __init__(self, manager, key, name, minimum, maximum, step, unit):
        super().__init__(manager, key, name)
        self._attr_native_min_value = minimum
        self._attr_native_max_value = maximum
        self._attr_native_step = step
        self._attr_native_unit_of_measurement = unit

    @property
    def native_value(self):
        return self.manager.settings[self.key]

    async def async_set_native_value(self, value):
        await self.manager.set_settings({self.key: int(value)})
