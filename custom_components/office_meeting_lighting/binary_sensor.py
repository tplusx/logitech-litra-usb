"""Expose equipment and ownership status."""

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity

from .entity import OfficeEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(
        [
            OfficeBinary(entry.runtime_data, "light_available", "Light availability"),
            OfficeBinary(entry.runtime_data, "calendar_available", "Calendar availability"),
            OfficeBinary(entry.runtime_data, "ownership", "Meeting light ownership"),
        ]
    )


class OfficeBinary(OfficeEntity, BinarySensorEntity):
    def __init__(self, manager, key, name):
        super().__init__(manager, key, name)
        if key.endswith("_available"):
            self._attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    @property
    def is_on(self):
        if self.key == "ownership":
            return self.manager.data.get("ownership") is not None
        return self.manager.display.get(self.key)
