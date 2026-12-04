"""Shared defaults and control bounds."""

DOMAIN = "office_meeting_lighting"
PLATFORMS = ["calendar", "sensor", "binary_sensor", "switch", "number", "select", "button"]
DEFAULTS = {
    "automatic": False,
    "brightness": 75,
    "kelvin": 4500,
    "lead": 0,
    "trail": 0,
    "gap": 0,
    "absence_grace": 0,
    "override_minutes": 60,
    "override_mode": "Until resumed",
    "end_behaviour": "Switch off",
    "ignore_all_day": True,
    "include": "",
    "exclude": "",
    "reminders": True,
    "stale_days": 7,
    "warn_days": 3,
}
