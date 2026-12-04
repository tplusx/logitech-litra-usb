"""Expose persistent automatic controls."""

from homeassistant.components.switch import SwitchEntity

from .entity import OfficeEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(
        [
            OfficeSwitch(entry.runtime_data, "automatic", "Automatic meeting lighting"),
            OfficeSwitch(entry.runtime_data, "manual", "Manual override"),
        ]
    )


class OfficeSwitch(OfficeEntity, SwitchEntity):
    @property
    def is_on(self):
        if self.key == "manual":
            return bool(self.manager.data.get("manual"))
        return self.manager.settings[self.key]

    async def async_turn_on(self, **kwargs):
        if self.key == "manual":
            await self.manager.override(True)
        else:
            await self.manager.set_settings({self.key: True})

    async def async_turn_off(self, **kwargs):
        if self.key == "manual":
            await self.manager.override(False)
        else:
            await self.manager.set_settings({self.key: False})
