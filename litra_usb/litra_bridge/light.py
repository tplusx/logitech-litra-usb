"""Glow capabilities, light state and values exchanged with MQTT."""

import json
from dataclasses import dataclass


@dataclass(frozen=True)
class Capabilities:
    model: str
    interface: int
    output_endpoint: int
    min_lumens: int
    max_lumens: int
    min_kelvin: int
    max_kelvin: int
    kelvin_step: int

    def lumens(self, brightness: int) -> int:
        return self.min_lumens + round((brightness - 1) * (self.max_lumens - self.min_lumens) / 254)

    def brightness(self, lumens: int) -> int:
        return 1 + round((lumens - self.min_lumens) * 254 / (self.max_lumens - self.min_lumens))

    def kelvin(self, value: int) -> int:
        offset = min(self.max_kelvin, max(self.min_kelvin, value)) - self.min_kelvin
        return self.min_kelvin + self.kelvin_step * (
            (offset + self.kelvin_step // 2) // self.kelvin_step
        )


LOGITECH = 0x046D
PRODUCTS = {0xC900: Capabilities("Litra Glow", 0, 0x02, 20, 250, 2700, 6500, 100)}


@dataclass(frozen=True)
class LightState:
    on: bool
    lumens: int
    kelvin: int

    def payload(self, capabilities: Capabilities) -> dict:
        return {
            "state": "ON" if self.on else "OFF",
            "brightness": capabilities.brightness(self.lumens),
            "color_mode": "color_temp",
            "color_temp": self.kelvin,
        }


@dataclass(frozen=True)
class Command:
    power: bool | None
    brightness: int | None = None
    kelvin: int | None = None


MAX_COMMAND_BYTES = 2048


def parse_command(payload: bytes) -> Command:
    if len(payload) > MAX_COMMAND_BYTES:
        raise ValueError("MQTT command exceeds the size limit")
    try:
        data = json.loads(payload)
    except (ValueError, RecursionError) as error:
        raise ValueError("MQTT command must be valid JSON") from error
    if not isinstance(data, dict):
        raise ValueError("MQTT command must be a JSON object")
    state = data.get("state")
    brightness = data.get("brightness")
    kelvin = data.get("color_temp")
    if "state" in data and state not in ("ON", "OFF"):
        raise ValueError("MQTT state must be ON or OFF")
    if "brightness" in data and (type(brightness) is not int or not 0 <= brightness <= 255):
        raise ValueError("MQTT brightness must be an integer from 0 to 255")
    if "color_temp" in data and (type(kelvin) is not int or kelvin < 1):
        raise ValueError("MQTT colour temperature must be a positive whole number of Kelvin")
    if state == "OFF" or brightness == 0:
        return Command(False)
    if state is None and brightness is None and kelvin is None:
        raise ValueError("MQTT command contains no supported action")
    return Command(True if state == "ON" else None, brightness, kelvin)
