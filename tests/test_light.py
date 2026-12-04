import unittest
from collections import deque

from litra_bridge.hid import (
    GET_BRIGHTNESS,
    GET_POWER,
    GET_TEMPERATURE,
    SET_BRIGHTNESS,
    SET_POWER,
    SET_TEMPERATURE,
    HidLight,
    report,
)
from litra_bridge.light import PRODUCTS, Command, LightState, parse_command

CAPS = PRODUCTS[0xC900]


class Lamp:
    """USB lamp simulator that returns HID packets and tracks its physical state."""

    def __init__(self, serial="example"):
        self.serial = serial
        self.power = 0
        self.lumens = 80
        self.kelvin = 4000
        self.writes = []
        self.replies = deque()
        self.connected = True
        self.closed = False

    def write(self, packet, timeout_ms):
        if not self.connected:
            raise OSError("USB disconnected")
        self.writes.append(packet)
        function = packet[3]
        value = int.from_bytes(packet[4:6], "big")
        if function == SET_POWER:
            self.power = packet[4]
        elif function == SET_BRIGHTNESS:
            self.lumens = value
        elif function == SET_TEMPERATURE:
            self.kelvin = value

        replies = {
            GET_POWER: self.power << 8,
            GET_BRIGHTNESS: self.lumens,
            GET_TEMPERATURE: self.kelvin,
        }
        self.replies.append(report(function, replies.get(function, 0)))
        return len(packet)

    def read(self, timeout_ms):
        return self.replies.popleft() if self.replies else b""

    def close(self):
        self.closed = True


class HidTests(unittest.TestCase):
    def setUp(self):
        self.lamp = Lamp()
        self.device = HidLight(self.lamp, CAPS)

    def test_wire_format_matches_glow_power_and_temperature(self):
        self.assertEqual(report(SET_POWER, 256), bytes.fromhex("11 ff 04 1c 01 00") + bytes(14))
        self.assertEqual(report(SET_TEMPERATURE, 4500)[4:6], bytes.fromhex("11 94"))

    def test_startup_reads_without_writing_settings(self):
        self.assertEqual(self.device.read_state(), LightState(False, 80, 4000))
        self.assertEqual(
            [packet[3] for packet in self.lamp.writes], [GET_POWER, GET_BRIGHTNESS, GET_TEMPERATURE]
        )

    def test_settings_precede_power_and_readback(self):
        self.assertEqual(self.device.apply(Command(True, 255, 4560)), LightState(True, 250, 4600))
        self.assertEqual(
            [packet[3] for packet in self.lamp.writes],
            [
                SET_BRIGHTNESS,
                SET_TEMPERATURE,
                SET_POWER,
                GET_POWER,
                GET_BRIGHTNESS,
                GET_TEMPERATURE,
            ],
        )
        self.assertEqual(self.device.apply(Command(False)), LightState(False, 250, 4600))

    def test_brightness_and_temperature_endpoints(self):
        self.assertEqual([CAPS.lumens(level) for level in (1, 255)], [20, 250])
        self.assertEqual([CAPS.brightness(level) for level in (20, 250)], [1, 255])
        self.assertEqual(
            [CAPS.kelvin(value) for value in (100, 2749, 2750, 10000)], [2700, 2700, 2800, 6500]
        )

    def test_rejects_bad_power_brightness_and_temperature_from_usb(self):
        for attr, value in (("power", 2), ("lumens", 251), ("kelvin", 6600)):
            with self.subTest(attr=attr):
                lamp = Lamp()
                setattr(lamp, attr, value)
                with self.assertRaises(OSError):
                    HidLight(lamp, CAPS).read_state()

    def test_skips_invalid_or_unrelated_packets(self):
        self.lamp.replies.extend(
            [b"\x11\xff\x04\x01\x01\x00", report(0x00, 256), report(0x81, 6500)]
        )
        self.assertFalse(self.device.read_state().on)

    def test_malformed_responses_do_not_produce_a_state(self):
        self.lamp.read = lambda _timeout: b""
        with self.assertRaisesRegex(OSError, "No matching HID response"):
            self.device.read_state()

    def test_short_writes_fail(self):
        self.lamp.write = lambda _packet, _timeout: 19
        with self.assertRaisesRegex(OSError, "Incomplete HID write"):
            self.device.read_state()


class CommandTests(unittest.TestCase):
    def test_zero_and_explicit_off(self):
        self.assertEqual(parse_command(b'{"state":"ON","brightness":0}'), Command(False))
        self.assertEqual(parse_command(b'{"state":"OFF","brightness":50}'), Command(False))

    def test_colour_only_does_not_request_power(self):
        self.assertEqual(parse_command(b'{"color_temp":4500}'), Command(None, kelvin=4500))

    def test_invalid_input(self):
        for payload in (
            b"invalid",
            b"[]",
            b"{}",
            b'{"state":null}',
            b'{"state":"TOGGLE"}',
            b'{"brightness":true}',
            b'{"brightness":null}',
            b'{"brightness":256}',
            b'{"brightness":-1}',
            b'{"color_temp":0}',
            b'{"color_temp":4500.5}',
            b'{"color_temp":"4500"}',
            b"x" * 2049,
            b"[" * 1000 + b"]" * 1000,
        ):
            with self.subTest(payload=payload[:64]), self.assertRaises(ValueError):
                parse_command(payload)
