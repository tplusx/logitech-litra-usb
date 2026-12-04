"""Apply the meeting profile without taking automatic ownership."""

from homeassistant.components.button import ButtonEntity

from .entity import OfficeEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([MeetingPreset(entry.runtime_data, "preset", "Meeting lighting preset")])


class MeetingPreset(OfficeEntity, ButtonEntity):
    async def async_press(self):
        await self.manager.preset()
