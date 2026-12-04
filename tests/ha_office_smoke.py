"""Exercise native config flows, services, entity registration and Store in Core."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

from homeassistant import bootstrap, loader
from homeassistant.components.file_upload import _DATA, FileUploadData
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry
from homeassistant.util.yaml import load_yaml

from custom_components.office_meeting_lighting.const import DOMAIN

LIGHT = "light.synthetic_desk"
OCCUPANCY = "binary_sensor.synthetic_occupied"
SCHEDULE = "schedule.synthetic_working_hours"
EXTERNAL = "calendar.synthetic_fallback"
ATTRS = {
    "supported_color_modes": ["color_temp"],
    "min_color_temp_kelvin": 2700,
    "max_color_temp_kelvin": 6500,
    "brightness": 79,
    "color_temp_kelvin": 3200,
}


def diary(start, end, *, floating=False):
    fmt = "%Y%m%dT%H%M%SZ"
    event_fmt = fmt
    stamp = start
    if floating:
        zone = ZoneInfo("Europe/London")
        start, end = start.astimezone(zone), end.astimezone(zone)
        event_fmt = "%Y%m%dT%H%M%S"
    return "\r\n".join(
        [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//Synthetic Office Smoke//EN",
            "BEGIN:VEVENT",
            "UID:synthetic-office",
            f"DTSTAMP:{stamp:{fmt}}",
            f"DTSTART:{start:{event_fmt}}",
            f"DTEND:{end:{event_fmt}}",
            "SUMMARY:Synthetic review",
            "END:VEVENT",
            "END:VCALENDAR",
            "",
        ]
    )


async def settled(manager):
    async with asyncio.timeout(30):
        while manager.pending or (manager.task and not manager.task.done()):
            await asyncio.sleep(0.02)


async def uploaded(hass, text):
    if _DATA not in hass.data:
        hass.data[_DATA] = await FileUploadData.create(hass)
    data = hass.data[_DATA]
    token = uuid4().hex
    data.files[token] = "synthetic.ics"
    path = data.file_path(token)

    def write():
        path.parent.mkdir()
        path.write_text(text, encoding="utf-8", newline="")

    await hass.async_add_executor_job(write)
    return token


async def preview(hass, entry, text):
    options = hass.config_entries.options
    menu = await options.async_init(entry.entry_id)
    assert menu["type"] == "menu", menu
    upload = await options.async_configure(menu["flow_id"], {"next_step_id": "upload"})
    assert upload["step_id"] == "upload", upload
    return await options.async_configure(
        upload["flow_id"], {"file": await uploaded(hass, text), "keep_titles": True}
    )


async def main():
    hass = HomeAssistant("/config")
    loader.async_setup(hass)
    assert await bootstrap.async_from_config_dict(
        {
            "homeassistant": {"time_zone": "Europe/London"},
            "http": {"server_host": "127.0.0.1", "server_port": 8124},
            "light": {},
            "calendar": {},
        },
        hass,
    )
    await hass.async_start()
    try:
        await exercise(hass)
    finally:
        await hass.async_stop()


async def exercise(hass):
    hass.states.async_set(LIGHT, "on", ATTRS)
    hass.states.async_set(OCCUPANCY, "on")
    hass.states.async_set(SCHEDULE, "on")
    commands = []

    @callback
    def on(call):
        commands.append("on")
        hass.states.async_set(
            LIGHT, "on", ATTRS | {key: call.data[key] for key in ATTRS if key in call.data}
        )

    @callback
    def off(call):
        commands.append("off")
        hass.states.async_set(LIGHT, "off", ATTRS)

    hass.services.async_register("light", "turn_on", on)
    hass.services.async_register("light", "turn_off", off)
    flow = hass.config_entries.flow
    form = await flow.async_init(DOMAIN, context={"source": "user"})
    result = await flow.async_configure(
        form["flow_id"],
        {
            "name": "Office meeting lighting",
            "light": LIGHT,
            "occupancy": OCCUPANCY,
            "schedule": SCHEDULE,
        },
    )
    assert result["type"] == "create_entry", result
    entry = result["result"]
    await hass.async_block_till_done()
    manager = entry.runtime_data
    await settled(manager)
    registry = entity_registry.async_get(hass)
    calendar = registry.async_get_entity_id("calendar", DOMAIN, f"{entry.entry_id}_diary")
    assert calendar and hass.states.get(calendar)

    await verify_dashboard(hass, registry)
    now = datetime.now(UTC)
    active = diary(now - timedelta(minutes=15), now + timedelta(minutes=15), floating=True)
    future = diary(now + timedelta(hours=1), now + timedelta(hours=2))
    proposed = await preview(hass, entry, active)
    assert proposed["step_id"] == "confirm", proposed
    assert proposed["description_placeholders"]["count"] == "1"
    assert manager.snapshot is None and not commands
    confirmed = await hass.config_entries.options.async_configure(
        proposed["flow_id"], {"apply": True}
    )
    assert confirmed["type"] == "create_entry", confirmed
    await settled(manager)
    assert hass.states.is_state(calendar, "on"), hass.states.get(calendar)
    response = await hass.services.async_call(
        "calendar",
        "get_events",
        {
            "entity_id": calendar,
            "start_date_time": now.isoformat(),
            "end_date_time": (now + timedelta(hours=3)).isoformat(),
        },
        blocking=True,
        return_response=True,
    )
    assert response[calendar]["events"][0]["summary"] == "Busy", response

    await manager.set_settings({"automatic": True, "end_behaviour": "Restore previous"})
    await settled(manager)
    assert manager.data.get("ownership") == {"on": True, "brightness": 79, "kelvin": 3200}
    assert hass.states.get(LIGHT).attributes["brightness"] == 191
    assert await hass.config_entries.async_reload(entry.entry_id)
    manager = entry.runtime_data
    await settled(manager)
    assert manager.data["ownership"]["brightness"] == 79
    hass.states.async_set(SCHEDULE, "off")
    await hass.async_block_till_done()
    await settled(manager)
    assert manager.data.get("ownership") is None
    assert hass.states.get(LIGHT).attributes["brightness"] == 79

    hass.states.async_set(SCHEDULE, "on")
    await hass.async_block_till_done()
    await settled(manager)
    assert manager.data.get("ownership")
    await manager.override(True)
    await settled(manager)
    assert manager.data.get("ownership") is None
    count = len(commands)
    assert await hass.config_entries.async_reload(entry.entry_id)
    manager = entry.runtime_data
    await settled(manager)
    assert manager.display["automation_status"] == "Manual override"
    assert len(commands) == count

    failed = await preview(hass, entry, "This is not a diary")
    assert failed["errors"]["base"] == "invalid_file", failed
    assert manager.revision == 1 and manager.data["import_error"]
    proposed = await preview(hass, entry, future)
    assert proposed["description_placeholders"]["changed"] == "1", proposed
    confirmed = await hass.config_entries.options.async_configure(
        proposed["flow_id"], {"apply": True}
    )
    assert confirmed["type"] == "create_entry", confirmed
    await settled(manager)
    assert hass.states.is_state(calendar, "off") and manager.revision == 2
    assert manager.data["import_error"] is None and manager.data["manual"]
    menu = await hass.config_entries.options.async_init(entry.entry_id)
    rollback = await hass.config_entries.options.async_configure(
        menu["flow_id"], {"next_step_id": "rollback"}
    )
    assert rollback["step_id"] == "confirm", rollback
    assert (
        await hass.config_entries.options.async_configure(rollback["flow_id"], {"apply": True})
    )["type"] == "create_entry"
    await settled(manager)
    assert hass.states.is_state(calendar, "on") and manager.revision == 3
    assert len(commands) == count

    await manager.set_settings({"include": "recruiting"})
    await manager.override(False)
    await settled(manager)
    assert manager.data.get("ownership") is None
    await manager.set_settings({"include": "SYNTHETIC"})
    await settled(manager)
    assert manager.data.get("ownership")

    hass.states.async_set(OCCUPANCY, "unavailable")
    await hass.async_block_till_done()
    await settled(manager)
    assert manager.data.get("ownership") is None
    hass.states.async_set(OCCUPANCY, "on")
    await hass.async_block_till_done()
    await settled(manager)
    assert manager.data.get("ownership")

    hass.states.async_set(LIGHT, "unavailable")
    await hass.async_block_till_done()
    await settled(manager)
    assert manager.display["automation_status"] == "Light unavailable"
    assert manager.data.get("ownership")
    await manager.set_settings({"automatic": False})
    await settled(manager)
    assert manager.data.get("ownership")
    hass.states.async_set(LIGHT, "off", ATTRS)
    await hass.async_block_till_done()
    await settled(manager)
    assert manager.data.get("ownership") is None and hass.states.is_state(LIGHT, "on")

    @callback
    def external(_call):
        return {
            EXTERNAL: {
                "events": [
                    {
                        "start": (now - timedelta(minutes=15)).isoformat(),
                        "end": (now + timedelta(minutes=15)).isoformat(),
                        "summary": "Synthetic fallback",
                    }
                ]
            }
        }

    from homeassistant.core import SupportsResponse

    hass.services.async_register(
        "calendar", "get_events", external, supports_response=SupportsResponse.ONLY
    )
    hass.states.async_set(EXTERNAL, "on")
    hass.config_entries.async_update_entry(
        entry, data=dict(entry.data) | {"source_calendar": EXTERNAL}
    )
    assert await hass.config_entries.async_reload(entry.entry_id)
    manager = entry.runtime_data
    await manager.set_settings({"automatic": True, "end_behaviour": "Switch off"})
    await settled(manager)
    assert manager.display["calendar_available"] and manager.data.get("ownership")
    hass.states.async_set(EXTERNAL, "unavailable")
    await hass.async_block_till_done()
    await settled(manager)
    assert not manager.display["calendar_available"] and hass.states.is_state(LIGHT, "off")
    hass.states.async_set(EXTERNAL, "on")
    await hass.async_block_till_done()
    await settled(manager)
    assert manager.display["calendar_available"] and hass.states.is_state(LIGHT, "on")

    await manager.set_settings({"override_mode": "For a set time"})
    await manager.override(True)
    await settled(manager)
    assert manager.data["override_until"] > datetime.now(UTC).timestamp()
    async with manager.lock:
        await manager.save({"override_until": datetime.now(UTC).timestamp() - 1})
    manager.request_refresh()
    await settled(manager)
    assert not manager.data["manual"] and manager.data.get("ownership")
    print("Office Meeting Lighting Core smoke passed")


async def verify_dashboard(hass, registry):
    dashboard = await hass.async_add_executor_job(load_yaml, "/config/office-meeting-lighting.yaml")
    entities = set()
    for section in dashboard["views"][0]["sections"]:
        for card in section["cards"]:
            if "entity" in card:
                entities.add(card["entity"])
            entities.update(card.get("entities", []))
    entities.remove("light.replace_with_your_litra")
    missing = sorted(entity for entity in entities if not registry.async_get(entity))
    assert not missing, missing


if __name__ == "__main__":
    assert Path("/config/custom_components").is_dir()
    logging.basicConfig(level=logging.WARNING)

    async def run():
        async with asyncio.timeout(180):
            await main()

    asyncio.run(run())
