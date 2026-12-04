"""Expose end-of-meeting and override options."""

from homeassistant.components.select import SelectEntity

from .entity import OfficeEntity


async def async_setup_entry(hass, entry, async_add_entities):
    manager = entry.runtime_data
    async_add_entities(
        [
            OfficeSelect(
                manager, "end_behaviour", "End of meeting", ["Switch off", "Restore previous"]
            ),
            OfficeSelect(
                manager,
                "override_mode",
                "Manual override expiry",
                ["Until resumed", "Until meeting ends", "For a set time"],
            ),
        ]
    )


class OfficeSelect(OfficeEntity, SelectEntity):
    def __init__(self, manager, key, name, choices):
        super().__init__(manager, key, name)
        self._attr_options = choices

    @property
    def current_option(self):
        return self.manager.settings[self.key]

    async def async_select_option(self, option):
        await self.manager.set_settings({self.key: option})
