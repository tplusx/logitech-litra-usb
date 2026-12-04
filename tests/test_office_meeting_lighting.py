import logging
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import Mock
from zoneinfo import ZoneInfo

from custom_components.office_meeting_lighting.diary import (
    MAX_BYTES,
    DiaryError,
    Snapshot,
    changes,
    parse_snapshot,
)
from custom_components.office_meeting_lighting.policy import (
    Meeting,
    lighting_windows,
    profile,
    qualifying,
    time_value,
)

FIXTURES = Path(__file__).parent / "fixtures" / "calendars"
NOW = datetime(2026, 4, 6, tzinfo=UTC)
LONDON = ZoneInfo("Europe/London")


def calendar(*events, extra=""):
    return (
        "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Synthetic Tests//EN\r\n"
        + extra
        + "".join(events)
        + "END:VCALENDAR\r\n"
    ).encode()


def event(*fields, start="DTSTART:20260406T090000Z", end="DTEND:20260406T100000Z"):
    return "\r\n".join(
        (
            "BEGIN:VEVENT",
            "UID:example@example.invalid",
            "DTSTAMP:20260320T110000Z",
            start,
            end,
            *fields,
            "END:VEVENT",
            "",
        )
    )


class TestDiary(unittest.TestCase):
    def test_replacement_diff(self):
        previous = parse_snapshot((FIXTURES / "previous.ics").read_bytes(), now=NOW)
        replacement = parse_snapshot((FIXTURES / "replacement.ics").read_bytes(), now=NOW)
        self.assertEqual(
            changes(previous, replacement),
            {
                "count": 3,
                "added": 2,
                "removed": 2,
                "changed": 1,
            },
        )
        self.assertEqual(changes(replacement, replacement)["changed"], 0)

    def test_minimisation_and_explicit_titles(self):
        data = calendar(
            event(
                "SUMMARY:Private synthetic title",
                "DESCRIPTION:Private synthetic notes",
                "ATTENDEE:mailto:attendee@example.invalid",
                "URL:https://meeting.example.invalid/",
            )
        )
        log = logging.getLogger("ical")
        handler = Mock(spec=logging.Handler)
        handler.level = logging.DEBUG
        old_level = log.level
        log.addHandler(handler)
        log.setLevel(logging.DEBUG)
        try:
            redacted = parse_snapshot(data, now=NOW)
            kept = parse_snapshot(data, keep_titles=True, now=NOW)
        finally:
            log.removeHandler(handler)
            log.setLevel(old_level)
        handler.handle.assert_not_called()
        self.assertEqual(redacted.calendar.events[0].summary, "Busy")
        self.assertEqual(kept.calendar.events[0].summary, "Private synthetic title")
        for value in ("Private synthetic notes", "@example.invalid", "meeting.example.invalid"):
            self.assertNotIn(value, redacted.ics)
            self.assertNotIn(value, kept.ics)
        self.assertEqual(Snapshot.from_data(kept.data()).data(), kept.data())

    def test_coverage_and_valid_empty(self):
        diary = parse_snapshot(calendar(), "2026-04-06", "2026-04-06", now=NOW)
        self.assertTrue(diary.covers(NOW.date()))
        self.assertFalse(diary.covers((NOW + timedelta(days=1)).date()))
        self.assertEqual(diary.events(NOW, NOW + timedelta(days=1)), [])
        busy = parse_snapshot(calendar(event()), "2026-04-07", "2026-04-08", now=NOW)
        self.assertEqual(busy.events(NOW, NOW + timedelta(days=1)), [])
        self.assertIsNone(parse_snapshot(calendar(event()), now=NOW).coverage_end)

    def test_invalid_diary_cannot_masquerade_as_empty(self):
        for payload in (
            b"not a calendar",
            b"",
            b"x" * (MAX_BYTES + 1),
            calendar(event(), extra="METHOD:CANCEL\r\n"),
            calendar(event().replace("UID:", "X-UID:")),
            calendar(event("RRULE:FREQ=MINUTELY")),
        ):
            with self.subTest(payload=payload[:40]), self.assertRaises(DiaryError):
                parse_snapshot(payload, now=NOW)
        with self.assertRaises(DiaryError):
            parse_snapshot(calendar(), "2026-04-07", "2026-04-06", now=NOW)

    def test_duplicates_and_conflicting_copies(self):
        old = event("SEQUENCE:0", "SUMMARY:First")
        latest = event("SEQUENCE:2", "SUMMARY:Moved", start="DTSTART:20260406T093000Z")
        result = parse_snapshot(calendar(latest, old, latest), keep_titles=True, now=NOW)
        self.assertEqual([item.summary for item in result.calendar.events], ["Moved"])
        with self.assertRaises(DiaryError):
            parse_snapshot(
                calendar(old, old.replace("First", "Conflict")), keep_titles=True, now=NOW
            )

    def test_recurrence_across_bst_with_moves_and_cancellations(self):
        repeating = event(
            "RRULE:FREQ=WEEKLY;COUNT=4",
            start="DTSTART;TZID=Europe/London:20260323T090000",
            end="DTEND;TZID=Europe/London:20260323T100000",
        )
        moved = event(
            "RECURRENCE-ID;TZID=Europe/London:20260330T090000",
            "SEQUENCE:1",
            start="DTSTART;TZID=Europe/London:20260330T103000",
            end="DTEND;TZID=Europe/London:20260330T113000",
        )
        cancelled = event(
            "RECURRENCE-ID;TZID=Europe/London:20260406T090000",
            "STATUS:CANCELLED",
            "SEQUENCE:1",
            start="DTSTART;TZID=Europe/London:20260406T090000",
            end="DTEND;TZID=Europe/London:20260406T100000",
        )
        diary = parse_snapshot(calendar(repeating, moved, cancelled), now=NOW)
        events = diary.events(NOW - timedelta(days=16), NOW + timedelta(days=14))
        self.assertEqual(
            [item.start.astimezone(UTC) for item in events],
            [
                datetime(2026, 3, 23, 9, tzinfo=UTC),
                datetime(2026, 3, 30, 9, 30, tzinfo=UTC),
                datetime(2026, 4, 13, 8, tzinfo=UTC),
            ],
        )


class TestPolicy(unittest.TestCase):
    def test_filters(self):
        first = {
            "start": "2026-04-06T09:00:00+01:00",
            "end": "2026-04-06T10:00:00+01:00",
            "summary": "Engineering Review",
        }
        data = [
            first,
            first,
            first | {"transparency": "TRANSPARENT"},
            first | {"summary": "Cancelled review", "status": "CANCELLED"},
            first | {"summary": "Private review"},
            first | {"summary": "Placeholder"},
            {"start": "2026-04-06", "end": "2026-04-07", "summary": "All-day review"},
        ]
        self.assertEqual(
            qualifying(data, LONDON, True, "review", "PRIVATE"),
            [
                Meeting(time_value(first["start"], LONDON), time_value(first["end"], LONDON)),
            ],
        )

    def test_merge_with_offsets(self):
        meetings = [
            Meeting(1000, 1400),
            Meeting(1400, 1700),
            Meeting(1600, 1900),
            Meeting(2110, 2250),
            Meeting(2900, 3100),
        ]
        self.assertEqual(
            lighting_windows(meetings, 1, 1, 2),
            [
                Meeting(940, 2310),
                Meeting(2840, 3160),
            ],
        )

    def test_profile_respects_light_capabilities(self):
        self.assertEqual(profile({"supported_color_modes": ["onoff"]}, 191, 7000), {})
        self.assertEqual(
            profile({"supported_color_modes": ["brightness"]}, 191, 7000), {"brightness": 191}
        )
        self.assertEqual(
            profile(
                {"supported_color_modes": ["color_temp"], "max_color_temp_kelvin": 6500}, 191, 7000
            ),
            {"brightness": 191, "color_temp_kelvin": 6500},
        )
