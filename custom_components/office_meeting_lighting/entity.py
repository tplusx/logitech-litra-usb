"""Shared entity identity and local state subscription."""

from homeassistant.helpers.entity import Entity


class OfficeEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, manager, key, name):
        self.manager = manager
        self.key = key
        self._attr_unique_id = f"{manager.entry.entry_id}_{key}"
        self._attr_name = name
        self._attr_device_info = manager.device_info

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        listener = self.refresh_state
        self.manager.listeners.add(listener)
        self.async_on_remove(lambda: self.manager.listeners.discard(listener))

    def refresh_state(self):
        self.async_write_ha_state()
