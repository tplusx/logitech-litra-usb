"""Logitech Litra Glow HID reports, adapted from axsb/litra-mqtt (MIT)."""

from time import monotonic

from .light import Capabilities, Command, LightState

HEADER = bytes.fromhex("11 ff 04")
REPORT_SIZE = 20
GET_POWER, GET_BRIGHTNESS, GET_TEMPERATURE = 0x01, 0x31, 0x81
SET_POWER, SET_BRIGHTNESS, SET_TEMPERATURE = 0x1C, 0x4C, 0x9C
QUERY_TIMEOUT_MS = 400
ACK_TIMEOUT_MS = 100


def report(function: int, value: int = 0) -> bytes:
    return (HEADER + bytes((function,)) + value.to_bytes(2, "big")).ljust(REPORT_SIZE, b"\0")


class HidLight:
    def __init__(self, transport, capabilities: Capabilities):
        self.transport = transport
        self.capabilities = capabilities

    def _exchange(self, function: int, value: int, timeout_ms: int) -> bytes | None:
        packet = report(function, value)
        if self.transport.write(packet, QUERY_TIMEOUT_MS) != REPORT_SIZE:
            raise OSError("Incomplete HID write")
        deadline = monotonic() + timeout_ms / 1000
        while (remaining := deadline - monotonic()) > 0:
            response = self.transport.read(max(1, round(remaining * 1000)))
            if not response:
                break
            # Ignore unsolicited button events and echoes for other functions.
            if len(response) >= REPORT_SIZE and response[:4] == packet[:4]:
                return response[4:6]
        return None

    def _query(self, function: int) -> bytes:
        result = self._exchange(function, 0, QUERY_TIMEOUT_MS)
        if result is None:
            raise OSError(f"No matching HID response for query 0x{function:02x}")
        return result

    def read_state(self) -> LightState:
        power = self._query(GET_POWER)[0]
        lumens = int.from_bytes(self._query(GET_BRIGHTNESS), "big")
        kelvin = int.from_bytes(self._query(GET_TEMPERATURE), "big")
        caps = self.capabilities
        if power not in (0, 1):
            raise OSError("Unexpected power value in HID response")
        if not caps.min_lumens <= lumens <= caps.max_lumens:
            raise OSError("Brightness in HID response is outside the Glow's range")
        if not caps.min_kelvin <= kelvin <= caps.max_kelvin:
            raise OSError("Colour temperature in HID response is outside the Glow's range")
        return LightState(bool(power), lumens, kelvin)

    def apply(self, command: Command) -> LightState:
        # Set light levels before switching on, to avoid a flash at the old levels.
        if command.brightness is not None:
            lumens = self.capabilities.lumens(command.brightness)
            self._exchange(SET_BRIGHTNESS, lumens, ACK_TIMEOUT_MS)
        if command.kelvin is not None:
            kelvin = self.capabilities.kelvin(command.kelvin)
            self._exchange(SET_TEMPERATURE, kelvin, ACK_TIMEOUT_MS)
        if command.power is not None:
            self._exchange(SET_POWER, 0x0100 if command.power else 0, ACK_TIMEOUT_MS)
        return self.read_state()
