"""Compute meeting windows and profile changes without Home Assistant I/O."""

from dataclasses import dataclass
from datetime import date, datetime, time


def time_value(value, zone) -> float:
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    if isinstance(value, date) and not isinstance(value, datetime):
        value = datetime.combine(value, time.min)
    if value.tzinfo is None:
        value = value.replace(tzinfo=zone)
    return value.timestamp()


@dataclass(frozen=True, order=True)
class Meeting:
    start: float
    end: float


def qualifying(events, zone, ignore_all_day, include, exclude):
    includes = [word.strip().casefold() for word in include.split(",") if word.strip()]
    excludes = [word.strip().casefold() for word in exclude.split(",") if word.strip()]
    meetings = set()
    for event in events:
        start, end = event.get("start"), event.get("end")
        all_day = isinstance(start, date) and not isinstance(start, datetime)
        all_day |= isinstance(start, str) and len(start) == 10
        if all_day and ignore_all_day:
            continue
        if (
            str(event.get("status", "")).lower() in {"cancelled", "canceled", "declined", "free"}
            or str(event.get("show_as", "")).lower() == "free"
            or str(event.get("transparency", "")).lower() == "transparent"
        ):
            continue
        title = str(event.get("summary", "")).casefold()
        if (includes and not any(word in title for word in includes)) or any(
            word in title for word in excludes
        ):
            continue
        try:
            first, last = time_value(start, zone), time_value(end, zone)
        except AttributeError, TypeError, ValueError, OverflowError:
            continue
        if first < last:
            meetings.add(Meeting(first, last))
    return sorted(meetings)


def lighting_windows(meetings, lead, trail, gap):
    windows = []
    for meeting in meetings:
        window = Meeting(meeting.start - lead * 60, meeting.end + trail * 60)
        if windows and window.start <= windows[-1].end + gap * 60:
            windows[-1] = Meeting(windows[-1].start, max(windows[-1].end, window.end))
        else:
            windows.append(window)
    return windows


def profile(attributes, brightness, kelvin):
    modes = set(attributes.get("supported_color_modes") or ())
    data = {}
    if modes - {"onoff", "unknown"}:
        data["brightness"] = brightness
    if "color_temp" in modes and kelvin is not None:
        low = attributes.get("min_color_temp_kelvin") or 1000
        high = attributes.get("max_color_temp_kelvin") or 10000
        data["color_temp_kelvin"] = min(high, max(low, kelvin))
    return data
