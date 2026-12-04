"""Use Home Assistant's authenticated config and file-upload flows."""

import probatio
from homeassistant import config_entries
from homeassistant.components.file_upload import process_uploaded_file
from homeassistant.helpers import selector

from .const import DOMAIN
from .diary import DiaryError, read_upload


def entity(domain):
    return selector.EntitySelector(selector.EntitySelectorConfig(filter=[{"domain": domain}]))


def connections_config(defaults, *, initial=False):
    fields = {}
    if initial:
        fields[probatio.Required("name", default="Office meeting lighting")] = str
        fields[probatio.Required("light")] = entity("light")
    for key, domain in (
        ("source_calendar", "calendar"),
        ("occupancy", "binary_sensor"),
        ("schedule", "schedule"),
    ):
        description = {"suggested_value": defaults[key]} if defaults.get(key) else {}
        fields[probatio.Optional(key, description=description)] = entity(domain)
    return probatio.Schema(fields)


class OfficeConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if user_input is not None:
            self._async_abort_entries_match({"light": user_input["light"]})
            return self.async_create_entry(title=user_input["name"], data=user_input)
        return self.async_show_form(
            step_id="user", data_schema=connections_config({}, initial=True)
        )

    async def async_step_reconfigure(self, user_input=None):
        entry = self._get_reconfigure_entry()
        if user_input is not None:
            return self.async_update_reload_and_abort(
                entry,
                data={
                    "name": entry.data["name"],
                    "light": entry.data["light"],
                    **user_input,
                },
            )
        return self.async_show_form(
            step_id="reconfigure", data_schema=connections_config(entry.data)
        )

    @staticmethod
    def async_get_options_flow(config_entry):
        return DiaryOptions()


class DiaryOptions(config_entries.OptionsFlow):
    snapshot = None
    revision = None
    counts = None
    rollback = False

    @property
    def manager(self):
        return self.config_entry.runtime_data

    async def async_step_init(self, user_input=None):
        if not getattr(self.config_entry, "runtime_data", None):
            return self.async_abort(reason="unavailable")
        options = ["upload", "filters"]
        if self.manager.previous is not None:
            options.append("rollback")
        return self.async_show_menu(step_id="init", menu_options=options)

    async def async_step_upload(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                self.snapshot = await self.hass.async_add_executor_job(
                    self._read_file,
                    user_input["file"],
                    user_input.get("coverage_start"),
                    user_input.get("coverage_end"),
                    user_input["keep_titles"],
                )
            except DiaryError, OSError, ValueError:
                await self.manager.import_failed("File validation failed")
                errors["base"] = "invalid_file"
            else:
                self.revision, self.counts = self.manager.preview(self.snapshot)
                self.rollback = False
                return await self.async_step_confirm()
        return self.async_show_form(
            step_id="upload",
            errors=errors,
            data_schema=probatio.Schema(
                {
                    probatio.Required("file"): selector.FileSelector(
                        selector.FileSelectorConfig(accept=".ics")
                    ),
                    probatio.Optional("coverage_start"): selector.DateSelector(),
                    probatio.Optional("coverage_end"): selector.DateSelector(),
                    probatio.Required("keep_titles", default=False): bool,
                }
            ),
        )

    def _read_file(self, file_id, start, end, keep_titles):
        with process_uploaded_file(self.hass, file_id) as path:
            return read_upload(path, start, end, keep_titles)

    async def async_step_rollback(self, user_input=None):
        if self.manager.previous is None:
            return self.async_abort(reason="no_previous")
        self.snapshot = self.manager.previous
        self.revision, self.counts = self.manager.preview(self.snapshot)
        self.rollback = True
        return await self.async_step_confirm()

    async def async_step_confirm(self, user_input=None):
        if self.snapshot is None:
            return self.async_abort(reason="unavailable")
        if user_input is not None:
            if not user_input["apply"]:
                return self.async_abort(reason="cancelled")
            try:
                await self.manager.replace(self.snapshot, self.revision, rollback=self.rollback)
            except DiaryError:
                return self.async_abort(reason="changed")
            except OSError:
                await self.manager.import_failed("Could not save the replacement")
                return self.async_abort(reason="write_failed")
            return self.async_create_entry(title="", data=dict(self.config_entry.options))
        return self.async_show_form(
            step_id="confirm",
            data_schema=probatio.Schema({probatio.Required("apply", default=False): bool}),
            description_placeholders={
                **{key: str(value) for key, value in self.counts.items()},
                "coverage": (
                    f"{self.snapshot.coverage_start or 'unknown'} to "
                    f"{self.snapshot.coverage_end or 'unknown'}"
                ),
            },
        )

    async def async_step_filters(self, user_input=None):
        if user_input is not None:
            await self.manager.set_settings(user_input)
            return self.async_create_entry(title="", data=dict(self.config_entry.options))
        settings = self.manager.settings
        return self.async_show_form(
            step_id="filters",
            data_schema=probatio.Schema(
                {
                    probatio.Required("ignore_all_day", default=settings["ignore_all_day"]): bool,
                    probatio.Required("include", default=settings["include"]): str,
                    probatio.Required("exclude", default=settings["exclude"]): str,
                    probatio.Required("reminders", default=settings["reminders"]): bool,
                }
            ),
        )
