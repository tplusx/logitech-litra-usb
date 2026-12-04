import io
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import yaml
from litra_bridge import __version__
from litra_bridge.config import ConfigError, ServiceUnavailable, Settings, supervisor_broker

ROOT = Path(__file__).resolve().parents[1]


class ConfigTests(unittest.TestCase):
    def test_manifest_defaults_and_version_match_runtime(self):
        manifest = yaml.safe_load((ROOT / "litra_usb/config.yaml").read_text(encoding="utf-8"))
        repository = yaml.safe_load((ROOT / "repository.yaml").read_text(encoding="utf-8"))
        translations = yaml.safe_load(
            (ROOT / "litra_usb/translations/en.yaml").read_text(encoding="utf-8")
        )
        self.assertEqual(Settings.parse(manifest["options"]), Settings())
        self.assertEqual(set(manifest["schema"]), set(translations["configuration"]))
        self.assertEqual(manifest["version"], __version__)
        self.assertEqual(manifest["name"], repository["name"])
        self.assertEqual(manifest["services"], ["mqtt:want"])
        self.assertEqual(manifest["arch"], ["amd64"])
        self.assertIs(manifest["usb"], True)
        self.assertIs(manifest["init"], False)
        self.assertTrue(
            {
                "full_access",
                "privileged",
                "host_network",
                "docker_api",
                "homeassistant_api",
                "hassio_api",
                "map",
            }.isdisjoint(manifest)
        )
        self.assertEqual((ROOT / "LICENSE").read_bytes(), (ROOT / "litra_usb/LICENSE").read_bytes())

    def test_manual_mqtt_configuration(self):
        settings = Settings.parse(
            {
                "mqtt_host": "broker.local",
                "mqtt_port": 8883,
                "mqtt_tls": True,
                "mqtt_username": "litra",
                "mqtt_password": "test-password-123",
            }
        )
        self.assertEqual(settings.broker.port, 8883)
        self.assertTrue(settings.broker.tls)
        self.assertNotIn("test-password-123", repr(settings))
        self.assertEqual(Settings.parse({"mqtt_host": "::1"}).broker.host, "::1")

    def test_supervisor_cannot_override_the_python_base(self):
        dockerfile = (ROOT / "litra_usb/Dockerfile").read_text(encoding="utf-8")
        [base] = [line for line in dockerfile.splitlines() if line.startswith("FROM ")]
        self.assertTrue(base.startswith("FROM ghcr.io/home-assistant/base-python:"))
        self.assertNotIn("${", base)

    def test_invalid_settings(self):
        for options in (
            [],
            {"poll_seconds": True},
            {"poll_seconds": 0},
            {"scan_seconds": 61},
            {"log_level": "verbose"},
            {"discovery_prefix": "homeassistant/#"},
            {"discovery_prefix": "has spaces"},
            {"mqtt_host": "mqtt://broker"},
            {"mqtt_host": "broker:1883"},
            {"mqtt_host": "broker..local"},
            {"mqtt_port": 70000},
            {"mqtt_tls": "true"},
            {"mqtt_host": "x", "mqtt_password": "x"},
            {"mqtt_username": "litra"},
        ):
            with self.subTest(options=options), self.assertRaises(ConfigError):
                Settings.parse(options)

    @patch("litra_bridge.config.build_opener")
    def test_supervisor_mqtt_service(self, make_opener):
        opener = make_opener.return_value
        opener.open.return_value = io.BytesIO(
            b'{"result":"ok","data":{"host":"core-mosquitto","port":1883,'
            b'"username":"test-user","password":"test-pass"}}'
        )
        broker = supervisor_broker("simulation-token")
        request = opener.open.call_args.args[0]
        self.assertEqual(request.full_url, "http://supervisor/services/mqtt")
        self.assertEqual(request.headers["Authorization"], "Bearer simulation-token")
        self.assertEqual(broker.host, "core-mosquitto")
        self.assertEqual(broker.password, "test-pass")

    @patch("litra_bridge.config.build_opener")
    def test_supervisor_unavailable(self, make_opener):
        make_opener.return_value.open = MagicMock(side_effect=TimeoutError)
        with self.assertRaises(ServiceUnavailable):
            supervisor_broker("simulation-token")

    @patch("litra_bridge.config._SupervisorConnection")
    def test_prefers_supervisor_socket_with_no_token(self, connection_type):
        reply = io.BytesIO(
            b'{"result":"ok","data":{"host":"core-mosquitto","port":1883,'
            b'"username":"test-user","password":"test-pass"}}'
        )
        reply.status = 200
        connection = connection_type.return_value
        connection.getresponse.return_value = reply
        self.assertEqual(supervisor_broker("", "/run/api/supervisor.sock").host, "core-mosquitto")
        connection.request.assert_called_once_with("GET", "/services/mqtt")
        connection.close.assert_called_once_with()
