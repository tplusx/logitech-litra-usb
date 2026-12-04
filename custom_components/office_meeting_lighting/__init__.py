"""Set up a local diary and meeting-lighting controller."""

from .const import DOMAIN, PLATFORMS


async def async_setup_entry(hass, entry):
    from homeassistant.helpers.storage import Store

    from .manager import OfficeManager

    store = Store(
        hass,
        1,
        f"{DOMAIN}.{entry.entry_id}",
        private=True,
        atomic_writes=True,
        serialize_in_event_loop=False,
    )
    manager = OfficeManager(hass, entry, store)
    await manager.load()
    entry.runtime_data = manager
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    manager.start()
    return True


async def async_unload_entry(hass, entry):
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.stop()
    return True


async def async_remove_entry(hass, entry):
    from homeassistant.helpers.storage import Store

    await Store(hass, 1, f"{DOMAIN}.{entry.entry_id}", private=True).async_remove()
