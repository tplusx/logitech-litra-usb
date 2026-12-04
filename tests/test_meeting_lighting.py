"""Render the blueprint templates and exercise the native calendar parser with fake data."""

import unittest
from ast import literal_eval
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml
from ical.calendar_stream import IcsCalendarStream
from jinja2 import Environment, StrictUndefined

ROOT = Path(__file__).resolve().parents[1]
BLUEPRINT = ROOT / "blueprints/automation/logitech_litra_usb/meeting_lighting_controller.yaml"
FIXTURES = Path(__file__).parent / "fixtures/calendars"
LONDON = ZoneInfo("Europe/London")
CALENDAR = "calendar.example_diary"
LIGHT = "light.example_desk"
OWNER = "input_boolean.example_meeting_ownership"


class BlueprintLoader(yaml.SafeLoader):
    """Replace selected blueprint inputs with synthetic entity IDs."""


BlueprintLoader.add_constructor("!input", lambda loader, node: (loader.construct_scalar(node),))
CONFIG = yaml.load(BLUEPRINT.read_text(encoding="utf-8"), Loader=BlueprintLoader)


def input_defaults(inputs):
    for name, config in inputs.items():
        if "input" in config:
            yield from input_defaults(config["input"])
        elif "default" in config:
            yield name, config["default"]


def as_datetime(value, default=None):
    try:
        return datetime.fromisoformat(value)
    except TypeError, ValueError:
        return default


def meeting(start, end, **metadata):
    return {
        "start": f"2026-12-04T{start}:00+00:00",
        "end": f"2026-12-04T{end}:00+00:00",
        "summary": "Synthetic meeting",
        **metadata,
    }


class BlueprintTests(unittest.TestCase):
    def setUp(self):
        self.environment = Environment(
            undefined=StrictUndefined, extensions=["jinja2.ext.loopcontrols"]
        )
        self.environment.globals.update(as_datetime=as_datetime, as_timestamp=datetime.timestamp)
        self.inputs = dict(input_defaults(CONFIG["blueprint"]["input"]))
        self.inputs.update(calendar_entity=CALENDAR, light_entity=LIGHT, ownership_helper=OWNER)
        self.state = {CALENDAR: "off", LIGHT: "off", OWNER: "off"}
        self.light_attributes = {
            "supported_color_modes": ["color_temp"],
            "min_color_temp_kelvin": 2700,
            "max_color_temp_kelvin": 6500,
        }

    def run_at(self, time, events, *, query_error=False, defer_off_readback=False):
        now = as_datetime(time if "T" in time else f"2026-12-04T{time}:00+00:00")
        variables = {key: self.inputs[value[0]] for key, value in CONFIG["variables"].items()}
        calls = []
        self.environment.globals.update(
            now=lambda: now.astimezone(LONDON),
            states=lambda entity: self.state.get(entity, "unknown"),
            is_state=lambda entity, value: self.state.get(entity) == value,
            has_value=lambda entity: (
                self.state.get(entity, "unknown") not in ("unknown", "unavailable")
            ),
            state_attr=lambda _entity, attr: self.light_attributes.get(attr),
        )
        self.environment.filters["timestamp_utc"] = lambda value: datetime.fromtimestamp(
            value, ZoneInfo("UTC")
        ).isoformat()

        def render(value):
            if isinstance(value, tuple):
                return self.inputs[value[0]]
            if isinstance(value, str) and ("{{" in value or "{%" in value):
                result = self.environment.from_string(value).render(variables).strip()
                try:
                    return literal_eval(result)
                except ValueError, SyntaxError:
                    return result
            if isinstance(value, dict):
                return {key: render(item) for key, item in value.items()}
            return value

        def condition(item):
            if item["condition"] == "template":
                return render(item["value_template"]) is True
            return self.state.get(render(item["entity_id"])) == item["state"]

        def execute(steps):
            for item in steps:
                if "condition" in item and not condition(item):
                    return
                if "variables" in item:
                    for key, value in item["variables"].items():
                        variables[key] = render(value)
                if "if" in item and all(map(condition, item["if"])):
                    execute(item["then"])
                if "choose" in item:
                    for choice in item["choose"]:
                        if all(map(condition, choice["conditions"])):
                            execute(choice["sequence"])
                            break
                if "action" not in item:
                    continue
                action = item["action"]
                args = render(item.get("data", {}))
                entity = render(item["target"]["entity_id"])
                calls.append((action, args))
                if action == "calendar.get_events":
                    if query_error:
                        self.assertTrue(item["continue_on_error"])
                    else:
                        start = as_datetime(args["start_date_time"]).timestamp()
                        end = as_datetime(args["end_date_time"]).timestamp()
                        selected = []
                        for event in events:
                            low, high = (as_datetime(event[key]) for key in ("start", "end"))
                            if low is None or high is None:
                                selected.append(event)
                                continue
                            low = low.replace(tzinfo=LONDON) if low.tzinfo is None else low
                            high = high.replace(tzinfo=LONDON) if high.tzinfo is None else high
                            if low.timestamp() < end and start < high.timestamp():
                                selected.append(event)
                        variables[item["response_variable"]] = {CALENDAR: {"events": selected}}
                elif action.endswith(".turn_on"):
                    self.state[entity] = "on"
                elif not (defer_off_readback and action == "light.turn_off"):
                    self.state[entity] = "off"

        execute(CONFIG["actions"])
        return [(action, data) for action, data in calls if action != "calendar.get_events"]

    def test_start_end_and_idempotence(self):
        events = [meeting("09:00", "09:30")]
        self.assertEqual(self.run_at("08:59", events), [])
        self.assertEqual(
            self.run_at("09:00", events),
            [
                ("input_boolean.turn_on", {}),
                ("light.turn_on", {"brightness_pct": 75, "color_temp_kelvin": 4500}),
            ],
        )
        self.assertEqual(self.run_at("09:15", events), [])
        self.assertEqual(
            self.run_at("09:30", events), [("light.turn_off", {}), ("input_boolean.turn_off", {})]
        )

    def test_overlapping_and_back_to_back_events(self):
        events = [meeting("09:00", "09:30"), meeting("09:24", "10:00"), meeting("10:00", "10:30")]
        self.run_at("09:00", events)
        for boundary in ("09:30", "10:00", "10:29"):
            with self.subTest(boundary=boundary):
                self.assertEqual(self.run_at(boundary, events), [])
                self.assertEqual(self.state[LIGHT], "on")
        self.run_at("10:30", events)
        self.assertEqual(self.state[LIGHT], "off")

    def test_offsets_and_gap_between_effective_windows(self):
        self.inputs.update(lead_minutes=5, trail_minutes=2, gap_minutes=3)
        events = [meeting("09:00", "09:30"), meeting("09:40", "10:00")]
        self.assertEqual(self.run_at("08:54", events), [])
        self.run_at("08:55", events)
        self.assertEqual(self.run_at("09:33", events), [])
        self.assertEqual(self.state[LIGHT], "on")
        self.run_at("10:02", events)
        self.assertEqual(self.state[LIGHT], "off")

    def test_does_not_bridge_an_irrelevant_or_distant_meeting(self):
        self.inputs.update(gap_minutes=5, exclude_keywords="training")
        events = [
            meeting("09:00", "09:30"),
            meeting("09:33", "09:45", summary="Training"),
            meeting("09:38", "10:30"),
        ]
        self.run_at("09:15", events)
        self.run_at("09:30", events)
        self.assertEqual(self.state[LIGHT], "off")
        self.run_at("09:38", events)
        self.assertEqual(self.state[LIGHT], "on")

    def test_filters_titles_status_and_all_day(self):
        self.inputs.update(include_keywords=" REVIEW , , stand-up ", exclude_keywords=" optional ")
        all_day = {"start": "2026-12-04", "end": "2026-12-05", "summary": "Review"}
        ignored = [
            all_day,
            meeting("09:00", "10:00", summary="Optional review"),
            meeting("09:00", "10:00", summary="Review", status="declined"),
            meeting("09:00", "10:00", summary="Review", status="cancelled"),
            meeting("09:00", "10:00", summary="Review", show_as="free"),
            meeting("09:00", "10:00", summary="Review", transparency="transparent"),
            meeting("09:00", "10:00", summary="Unrelated"),
        ]
        self.assertEqual(self.run_at("09:15", ignored), [])
        self.inputs["ignore_all_day"] = False
        self.assertTrue(self.run_at("09:15", ignored))

    def test_restart_and_readback_recovery(self):
        events = [meeting("09:00", "10:00")]
        self.state[OWNER] = "on"
        self.run_at("09:45", events)
        self.assertEqual(self.state[LIGHT], "on")
        self.state[LIGHT] = "unavailable"
        self.assertEqual(self.run_at("10:00", events), [])
        self.assertEqual(self.state[OWNER], "on")
        self.state[LIGHT] = "on"
        self.run_at("10:01", events, defer_off_readback=True)
        self.assertEqual(self.state[OWNER], "on")
        self.state[LIGHT] = "off"
        self.assertEqual(self.run_at("10:02", events), [("input_boolean.turn_off", {})])

    def test_calendar_failure_releases_only_owned_lights(self):
        self.state[LIGHT] = "on"
        self.state[CALENDAR] = "unavailable"
        self.assertEqual(self.run_at("09:30", []), [])
        self.state[OWNER] = "on"
        self.assertEqual(
            self.run_at("09:31", []), [("light.turn_off", {}), ("input_boolean.turn_off", {})]
        )
        self.state.update({CALENDAR: "off", LIGHT: "on", OWNER: "on"})
        self.assertEqual(
            self.run_at("09:32", [], query_error=True),
            [("light.turn_off", {}), ("input_boolean.turn_off", {})],
        )

    def test_schedule_and_enable_helper(self):
        self.inputs.update(
            working_schedule="schedule.office_hours", enable_helper="input_boolean.enabled"
        )
        events = [meeting("09:00", "10:00")]
        self.state.update({"schedule.office_hours": "off", "input_boolean.enabled": "on"})
        self.assertEqual(self.run_at("09:10", events), [])
        self.state["schedule.office_hours"] = "on"
        self.run_at("09:11", events)
        self.state["input_boolean.enabled"] = "off"
        self.run_at("09:12", events)
        self.assertEqual(self.state[LIGHT], "off")

    def test_dimmable_and_basic_light_compatibility(self):
        events = [meeting("09:00", "10:00")]
        self.light_attributes["supported_color_modes"] = ["brightness"]
        self.assertEqual(
            self.run_at("09:00", events)[-1], ("light.turn_on", {"brightness_pct": 75})
        )
        self.state[LIGHT] = "off"
        self.light_attributes["supported_color_modes"] = ["onoff"]
        self.assertEqual(self.run_at("09:01", events)[-1], ("light.turn_on", {}))


class OutlookSnapshotTests(unittest.TestCase):
    def entries(self, filename):
        calendar = IcsCalendarStream.calendar_from_ics(
            (FIXTURES / filename).read_text(encoding="utf-8")
        )
        return list(
            calendar.timeline_tz(LONDON).overlapping(
                datetime(2026, 3, 19, tzinfo=LONDON), datetime(2026, 4, 12, tzinfo=LONDON)
            )
        )

    def test_snapshot_swap_removes_obsolete_and_rescheduled_times(self):
        old = {item.uid: item for item in self.entries("previous.ics")}
        new = self.entries("replacement.ics")
        self.assertIn("obsolete@example.invalid", old)
        self.assertNotIn("obsolete@example.invalid", {item.uid for item in new})
        [rescheduled] = [item for item in new if item.uid == "same-meeting@example.invalid"]
        self.assertEqual(rescheduled.start.hour, 13)
        self.assertEqual(old[rescheduled.uid].start.hour, 9)
        [cancelled] = [item for item in new if item.uid == "cancelled@example.invalid"]
        self.assertEqual(cancelled.status.value, "CANCELLED")

    def test_recurrence_exception_and_gmt_to_bst_transition(self):
        events = [
            item for item in self.entries("replacement.ics") if item.uid == "weekly@example.invalid"
        ]
        self.assertEqual(
            [item.start.astimezone(LONDON).isoformat() for item in events],
            ["2026-03-20T09:00:00+00:00", "2026-03-27T09:00:00+00:00", "2026-04-03T10:30:00+01:00"],
        )
