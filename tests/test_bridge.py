import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import paho.mqtt.client as paho
from litra_bridge.config import Broker, Settings
from litra_bridge.controller import Controller
from litra_bridge.hid import SET_BRIGHTNESS, SET_POWER, SET_TEMPERATURE
from litra_bridge.light import PRODUCTS
from litra_bridge.mqtt import MqttBridge
from litra_bridge.registry import Registry, light_id
from litra_bridge.usb import UsbCandidate
from test_light import Lamp

OK = SimpleNamespace(is_failure=False)
FAIL = SimpleNamespace(is_failure=True)


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.clock = 100
        clock_patch = patch("litra_bridge.mqtt.monotonic", side_effect=lambda: self.clock)
        clock_patch.start()
        self.addCleanup(clock_patch.stop)
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "devices.json"
        self.registry = Registry(self.path)
        self.client = Mock()
        self.client.subscribe.return_value = (paho.MQTT_ERR_SUCCESS, 1)
        self.client.publish.return_value = SimpleNamespace(rc=paho.MQTT_ERR_SUCCESS)
        self.module = SimpleNamespace(
            Client=Mock(return_value=self.client),
            CallbackAPIVersion=paho.CallbackAPIVersion,
            SubscribeOptions=paho.SubscribeOptions,
            MQTTv5=paho.MQTTv5,
            MQTT_ERR_SUCCESS=paho.MQTT_ERR_SUCCESS,
            ReasonCode=paho.ReasonCode,
            PacketTypes=paho.PacketTypes,
        )
        self.mqtt = MqttBridge(
            self.module, Broker("broker", 1883, "", ""), self.registry.installation, "homeassistant"
        )
        self.usb = Mock()
        self.usb.scan.return_value = []
        self.usb.open.side_effect = lambda candidate: candidate.device.lamp
        self.controller = Controller(
            self.usb, self.mqtt, self.registry, Settings(), clock=lambda: self.clock
        )
        self.addCleanup(lambda: self.controller.close())

    def connect(self):
        self.client.on_connect(self.client, None, None, OK, None)
        self.client.on_subscribe(self.client, None, 1, [OK, OK], None)

    def disconnect(self):
        self.client.on_disconnect(self.client, None, None, OK, None)

    def add_lamp(self, address=1, port=1, serial="light"):
        lamp = Lamp(serial)
        candidate = UsbCandidate(
            SimpleNamespace(
                idProduct=0xC900, bus=1, address=address, port_numbers=(port,), lamp=lamp
            ),
            PRODUCTS[0xC900],
        )
        self.usb.scan.return_value.append(candidate)
        return lamp

    def step(self, seconds=0):
        self.clock += seconds
        self.controller.tick()

    def command(self, key, payload=b'{"state":"ON"}', retained=False):
        self.receive(f"{self.mqtt.root}/{key}/set", payload, retained)

    def receive(self, topic, payload, retained=False):
        message = SimpleNamespace(topic=topic, payload=payload, retain=retained)
        self.client.on_message(self.client, None, message)

    def publications(self, suffix):
        return [
            (topic, payload)
            for call in self.client.publish.call_args_list
            for topic, payload in [call.args]
            if topic.endswith(suffix)
        ]

    def test_discovery_uses_home_assistant_json_light_and_confirmed_state(self):
        self.connect()
        self.add_lamp()
        self.step()
        key = light_id(0xC900, "serial:light")
        [(topic, discovery)] = self.publications("/config")
        self.assertEqual(topic, f"homeassistant/light/{key}/config")
        config = json.loads(discovery)
        self.assertEqual(config["schema"], "json")
        self.assertEqual(config["unique_id"], key)
        self.assertEqual(config["device"]["identifiers"], [key])
        self.assertEqual(config["availability_mode"], "all")
        self.assertTrue(config["color_temp_kelvin"])
        self.assertFalse(config["retain"])
        self.assertEqual(config["supported_color_modes"], ["color_temp"])
        self.assertEqual(json.loads(self.publications("/state")[0][1])["state"], "OFF")
        self.assertTrue(all(call.kwargs["retain"] for call in self.client.publish.call_args_list))

    def test_clean_session_last_will_and_retained_command_protection(self):
        self.mqtt.start()
        self.client.will_set.assert_called_once_with(
            self.mqtt.bridge_status, "offline", qos=1, retain=True
        )
        self.assertTrue(self.client.connect_async.call_args.kwargs["clean_start"])
        self.connect()
        command_topic, options = self.client.subscribe.call_args.args[0][0]
        self.assertEqual(command_topic, f"{self.mqtt.root}/+/set")
        self.assertEqual(options.retainHandling, 2)
        self.assertTrue(options.retainAsPublished)
        lamp = self.add_lamp()
        self.step()
        key = next(iter(self.registry.known))
        self.command(key, retained=True)
        self.step()
        self.assertEqual(lamp.power, 0)
        self.command(key)
        self.step()
        self.assertEqual(lamp.power, 1)

    def test_unplug_and_replug_without_entity_change_or_activation(self):
        self.connect()
        lamp = self.add_lamp()
        self.step()
        [(topic, _)] = self.publications("/config")
        key = next(iter(self.registry.known))
        self.usb.scan.return_value.clear()
        self.step(3)
        self.assertTrue(lamp.closed)
        self.assertEqual(self.publications(f"{key}/availability")[-1][1], "offline")
        self.command(key)
        replacement = self.add_lamp(address=2, port=4)
        self.step(3)
        self.assertEqual(self.publications(f"{key}/availability")[-1][1], "online")
        self.assertEqual([item[0] for item in self.publications("/config")], [topic, topic])
        self.assertEqual(replacement.power, 0)

    def test_button_changes_are_polled_without_issuing_set_commands(self):
        self.connect()
        lamp = self.add_lamp()
        self.step()
        lamp.power, lamp.lumens, lamp.kelvin = 1, 250, 2700
        self.step(2)
        self.assertEqual(
            json.loads(self.publications("/state")[-1][1]),
            {"state": "ON", "brightness": 255, "color_mode": "color_temp", "color_temp": 2700},
        )
        setters = {SET_POWER, SET_BRIGHTNESS, SET_TEMPERATURE}
        self.assertFalse(any(packet[3] in setters for packet in lamp.writes))

    def test_broker_reconnect_uses_fresh_readback_and_drops_old_commands(self):
        self.connect()
        lamp = self.add_lamp()
        self.step()
        key = next(iter(self.registry.known))
        self.command(key)
        self.disconnect()
        self.client.publish.reset_mock()
        lamp.kelvin = 5500
        self.step(2)
        self.client.publish.assert_not_called()
        self.connect()
        self.step()
        self.assertEqual(lamp.power, 0)
        self.assertEqual(json.loads(self.publications("/state")[-1][1])["color_temp"], 5500)
        [(topic, _)] = self.publications("/config")
        self.assertEqual(topic, f"homeassistant/light/{key}/config")

    def test_birth_rediscovery(self):
        self.connect()
        self.add_lamp()
        self.step()
        first = self.publications("/config")
        self.receive("homeassistant/status", b"online")
        self.step()
        self.assertEqual(self.publications("/config"), first * 2)
        self.assertEqual(len(self.publications("/state")), 2)

    def test_reconnect_reads_changes_before_the_next_scheduled_poll(self):
        self.connect()
        lamp = self.add_lamp()
        self.step()
        self.disconnect()
        lamp.lumens = 250
        lamp.kelvin = 6500
        self.client.publish.reset_mock()
        self.connect()
        self.step(0.1)
        [(_, payload)] = self.publications("/state")
        self.assertEqual(json.loads(payload)["color_temp"], 6500)
        self.assertEqual(json.loads(payload)["brightness"], 255)

    def test_distinct_lights_and_stable_port_fallback(self):
        self.connect()
        lamps = [
            self.add_lamp(address=1, port=1, serial="duplicate"),
            self.add_lamp(address=2, port=2, serial="duplicate"),
            self.add_lamp(address=3, port=3, serial=None),
        ]
        self.step()
        keys = [light.key for light in self.controller.lights.values()]
        self.assertEqual(len(set(keys)), 3)
        self.command(keys[1], b'{"state":"ON","brightness":255,"color_temp":6500}')
        self.step()
        self.assertEqual([lamp.power for lamp in lamps], [0, 1, 0])
        self.assertEqual(lamps[1].lumens, 250)
        self.usb.scan.return_value.pop()
        self.step(3)
        self.add_lamp(address=8, port=3, serial=None)
        self.step(3)
        self.assertEqual(self.controller.lights[(1, 8)].key, keys[2])

    def test_registry_reloads_and_missing_light_stays_unavailable_after_restart(self):
        self.connect()
        self.add_lamp()
        self.step()
        registry = Registry(self.path)
        key = next(iter(registry.known))
        self.assertEqual(registry.installation, self.registry.installation)
        self.controller.close()
        self.usb.scan.return_value.clear()
        self.controller = Controller(
            self.usb, self.mqtt, registry, Settings(), clock=lambda: self.clock
        )
        self.client.publish.reset_mock()
        self.disconnect()
        self.connect()
        self.step()
        self.assertEqual(
            self.publications("/availability"),
            [
                (f"{self.mqtt.root}/{key}/availability", "offline"),
                (self.mqtt.bridge_status, "online"),
            ],
        )

    def test_duplicate_serial_does_not_take_first_lights_identity_after_restart(self):
        self.connect()
        self.add_lamp(address=1, port=1, serial="duplicate")
        self.add_lamp(address=2, port=2, serial="duplicate")
        self.step()
        first_key = self.controller.lights[(1, 1)].key
        second_key = self.controller.lights[(1, 2)].key

        self.controller.close()
        self.usb.scan.return_value.clear()
        replacement = self.add_lamp(address=3, port=2, serial="duplicate")
        self.disconnect()
        self.connect()
        self.controller = Controller(
            self.usb, self.mqtt, Registry(self.path), Settings(), clock=lambda: self.clock
        )
        self.step(3)
        self.assertEqual(self.controller.lights[(1, 3)].key, second_key)
        self.command(first_key)
        self.step()
        self.assertFalse(replacement.power)
        self.command(second_key)
        self.step()
        self.assertTrue(replacement.power)
        self.usb.scan.return_value.clear()
        self.add_lamp(address=4, port=3, serial="duplicate")
        self.step(3)
        self.assertNotEqual(self.controller.lights[(1, 4)].key, first_key)

    def test_failed_usb_reads_go_offline_and_recover(self):
        self.connect()
        lamp = self.add_lamp()
        self.step()
        key = next(iter(self.registry.known))
        lamp.connected = False
        self.step(2)
        self.assertTrue(lamp.closed)
        self.assertEqual(self.publications(f"{key}/availability")[-1][1], "offline")
        lamp.connected = True
        self.step(1)
        self.assertEqual(self.publications(f"{key}/availability")[-1][1], "online")

    def test_refused_subscription_does_not_mark_bridge_available(self):
        self.client.on_subscribe(self.client, None, 1, [OK, FAIL], None)
        self.add_lamp()
        self.step()
        self.client.publish.assert_not_called()

    def test_graceful_stop_publishes_and_confirms_offline(self):
        self.connect()
        result = Mock()
        result.is_published.return_value = True
        self.client.publish.return_value = result
        self.mqtt.stop()
        self.client.publish.assert_called_once_with(
            self.mqtt.bridge_status, "offline", qos=1, retain=True
        )
        result.wait_for_publish.assert_called_once_with(2)
        self.client.disconnect.assert_called_once_with()
        self.client.loop_stop.assert_called_once_with()

    def test_unconfirmed_stop_requests_the_will(self):
        self.connect()
        result = Mock()
        result.is_published.return_value = False
        self.client.publish.return_value = result
        self.mqtt.stop()
        reason = self.client.disconnect.call_args.kwargs["reasoncode"]
        self.assertEqual(reason.value, 4)
