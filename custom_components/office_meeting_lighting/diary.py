"""Validate, minimise and compare an integration-owned calendar snapshot."""

import hashlib
import itertools
import logging
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from functools import wraps
from pathlib import Path

from ical.calendar import Calendar
from ical.calendar_stream import IcsCalendarStream
from ical.event import Event
from ical.parsing.component import ParsedComponent, parse_content
from ical.parsing.property import ParsedProperty

MAX_BYTES = 2 * 1024 * 1024
MAX_RECORDS = 5000
MAX_EXPANDED = 10000
_PRIVATE_DIARY = ContextVar("private_diary", default=False)
EVENT_FIELDS = frozenset(
    {
        "dtstamp",
        "dtstart",
        "dtend",
        "duration",
        "recurrence-id",
        "rrule",
        "rdate",
        "exdate",
        "sequence",
        "status",
        "transp",
    }
)
TIMEZONE_FIELDS = {"dtstart", "tzoffsetfrom", "tzoffsetto", "rrule", "rdate"}


class DiaryError(ValueError):
    """A safe error to show to the user without quoting the imported file."""


def _show_ical_record(_record):
    return not _PRIVATE_DIARY.get()


# ical can log original event properties at DEBUG. Filter its loaded loggers
# only within our parser calls so the native calendar and other readers retain
# their normal logging. A regression test checks this with DEBUG enabled.
for _name in tuple(logging.Logger.manager.loggerDict):
    if _name == "ical" or _name.startswith("ical."):
        logging.getLogger(_name).addFilter(_show_ical_record)


def private_diary(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        token = _PRIVATE_DIARY.set(True)
        try:
            return function(*args, **kwargs)
        finally:
            _PRIVATE_DIARY.reset(token)

    return wrapped


@dataclass(frozen=True)
class Snapshot:
    calendar: Calendar
    ics: str
    import_time: datetime
    coverage_start: date | None = None
    coverage_end: date | None = None
    keep_titles: bool = False

    def data(self):
        return {
            "ics": self.ics,
            "import_time": self.import_time.isoformat(),
            "coverage_start": self.coverage_start.isoformat() if self.coverage_start else None,
            "coverage_end": self.coverage_end.isoformat() if self.coverage_end else None,
            "keep_titles": self.keep_titles,
        }

    @classmethod
    @private_diary
    def from_data(cls, data):
        return cls(
            IcsCalendarStream.calendar_from_ics(data["ics"]),
            data["ics"],
            datetime.fromisoformat(data["import_time"]),
            parse_date(data.get("coverage_start")),
            parse_date(data.get("coverage_end")),
            data.get("keep_titles", False),
        )

    def covers(self, day: date) -> bool:
        return (self.coverage_start is None or day >= self.coverage_start) and (
            self.coverage_end is None or day <= self.coverage_end
        )

    @private_diary
    def events(self, start: datetime, end: datetime):
        if not 0 < end.timestamp() - start.timestamp() <= 370 * 86400:
            raise DiaryError("Choose a calendar range of no more than 370 days")
        if self.coverage_start:
            earliest = datetime.combine(self.coverage_start, time.min, start.tzinfo)
            start = max(start, earliest)
        if self.coverage_end and self.coverage_end < date.max:
            latest = datetime.combine(self.coverage_end + timedelta(days=1), time.min, end.tzinfo)
            end = min(end, latest)
        if start.timestamp() >= end.timestamp():
            return []
        try:
            events = list(
                itertools.islice(
                    self.calendar.timeline_tz(start.tzinfo).overlapping(start, end),
                    MAX_EXPANDED + 1,
                )
            )
        except Exception:
            raise DiaryError("The calendar recurrence could not be read") from None
        if len(events) > MAX_EXPANDED:
            raise DiaryError("Too many occurrences in the calendar range")
        return [event for event in events if value(event.status) != "CANCELLED"]


def parse_date(value_: str | None) -> date | None:
    return date.fromisoformat(value_) if value_ else None


def value(enum) -> str:
    return str(getattr(enum, "value", enum) or "").upper()


def event_key(event: Event):
    return event.uid, str(event.recurrence_id or "")


def fingerprint(event: Event):
    return event.model_dump(exclude={"dtstamp", "sequence"}, mode="json")


def read_upload(path: Path, start, end, keep_titles=False):
    with path.open("rb") as stream:
        return parse_snapshot(stream.read(MAX_BYTES + 1), start, end, keep_titles)


def minimise(root, keep_titles):
    """Keep the original TZID parameters across the storage round trip."""
    calendar = ParsedComponent(
        name="vcalendar",
        properties=[
            ParsedProperty("version", "2.0"),
            ParsedProperty("prodid", "-//Office Diary//EN"),
        ],
    )
    calendar.properties.extend(prop for prop in root.properties if prop.name == "x-wr-timezone")
    for component in root.components:
        if component.name == "vtimezone":
            calendar.components.append(
                ParsedComponent(
                    "vtimezone",
                    [prop for prop in component.properties if prop.name == "tzid"],
                    [
                        ParsedComponent(
                            rule.name,
                            [prop for prop in rule.properties if prop.name in TIMEZONE_FIELDS],
                        )
                        for rule in component.components
                        if rule.name in {"standard", "daylight"}
                    ],
                )
            )
        if component.name != "vevent":
            continue
        props = [prop for prop in component.properties if prop.name in EVENT_FIELDS]
        uids = [prop.value for prop in component.properties if prop.name == "uid"]
        if len(uids) != 1 or not uids[0]:
            raise DiaryError("An event has no usable identifier")
        props.append(ParsedProperty("uid", hashlib.sha256(uids[0].encode()).hexdigest()))
        titles = [prop.value[:200] for prop in component.properties if prop.name == "summary"]
        props.append(ParsedProperty("summary", titles[0] if keep_titles and titles else "Busy"))
        if not any(prop.name == "transp" for prop in props) and any(
            prop.name == "x-microsoft-cdo-busystatus" and prop.value.upper() == "FREE"
            for prop in component.properties
        ):
            props.append(ParsedProperty("transp", "TRANSPARENT"))
        calendar.components.append(ParsedComponent("vevent", props))
    return calendar


@private_diary
def parse_snapshot(raw: bytes, start=None, end=None, keep_titles=False, now=None) -> Snapshot:
    if len(raw) > MAX_BYTES:
        raise DiaryError("The ICS file exceeds 2 MiB")
    try:
        first, last = parse_date(start), parse_date(end)
    except ValueError:
        raise DiaryError("Enter valid coverage dates") from None
    if first and last and last < first:
        raise DiaryError("Coverage end must be on or after coverage start")

    try:
        roots = parse_content(raw.decode("utf-8-sig"))
        if len(roots) != 1 or roots[0].name != "vcalendar":
            raise DiaryError("Upload one complete calendar")
        root = roots[0]
        if any(
            prop.name == "method" and prop.value.upper() != "PUBLISH" for prop in root.properties
        ):
            raise DiaryError("Upload a complete calendar export")
        nodes = [node for node in root.components if node.name == "vevent"]
        if not nodes and any(node.name == "vfreebusy" for node in root.components):
            raise DiaryError("The export contains free/busy blocks instead of diary events")
        if len(nodes) > MAX_RECORDS:
            raise DiaryError("The diary exceeds 5,000 event records")
        date_now = now or datetime.now(UTC)
        compact = minimise(root, keep_titles)
        nodes = [node for node in compact.components if node.name == "vevent"]
        if sum(any(prop.name == "rrule" for prop in node.properties) for node in nodes) > 256:
            raise DiaryError("The diary has more than 256 repeating series")
        calendar = IcsCalendarStream.calendar_from_ics(compact.ics())
        events = {}
        components = {}
        ranks = {}
        for event, component in zip(calendar.events, nodes, strict=True):
            rule = event.rrule
            if rule and (
                value(rule.freq) in {"SECONDLY", "MINUTELY", "HOURLY"}
                or rule.by_second
                or rule.by_minute
                or rule.by_hour
            ):
                raise DiaryError("The diary contains an unsupported high-frequency recurrence")
            if event.dtstart is None or "dtstamp" not in event.model_fields_set:
                raise DiaryError("An event has no usable start time or timestamp")
            if rule and event.dtstart.year < date_now.year - 10:
                raise DiaryError("A repeating series started more than ten calendar years ago")
            key = event_key(event)
            rank = event.sequence or 0, event.dtstamp.timestamp()
            if key in ranks and ranks[key] == rank:
                if fingerprint(event) != fingerprint(events[key]):
                    raise DiaryError("The diary contains conflicting copies of an event")
                continue
            if key not in ranks or ranks[key] < rank:
                events[key], ranks[key], components[key] = event, rank, component
        compact.components = [
            node for node in compact.components if node.name == "vtimezone"
        ] + list(components.values())
        ics = compact.ics()
        # Verify that the data we plan to keep can itself be read after a restart.
        cleaned = IcsCalendarStream.calendar_from_ics(ics)
    except DiaryError:
        raise
    except Exception:
        raise DiaryError("The ICS file could not be parsed safely") from None

    snapshot = Snapshot(cleaned, ics, date_now, first, last, keep_titles)
    # Exercise recurring events in the controller's working range before accepting.
    snapshot.events(
        snapshot.import_time - timedelta(days=1), snapshot.import_time + timedelta(days=14)
    )
    return snapshot


def changes(previous: Snapshot | None, new: Snapshot):
    def index(snapshot):
        return (
            {
                event_key(event): fingerprint(event)
                for event in snapshot.calendar.events
                if value(event.status) != "CANCELLED"
            }
            if snapshot
            else {}
        )

    old, current = index(previous), index(new)
    return {
        "count": len(current),
        "added": len(current.keys() - old.keys()),
        "removed": len(old.keys() - current.keys()),
        "changed": sum(old[key] != current[key] for key in old.keys() & current.keys()),
    }
