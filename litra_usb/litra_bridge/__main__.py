"""Run the bridge as the S6-managed application process."""

import argparse
import logging
import os
import signal
from pathlib import Path
from threading import Event

from . import __version__
from .config import ConfigError, ServiceUnavailable, Settings, supervisor_broker
from .controller import Controller
from .mqtt import MqttBridge
from .registry import Registry
from .usb import UsbBus

LOG = logging.getLogger(__name__)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("/data"))
    parser.add_argument("--check", action="store_true", help="check options and the USB backend")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        settings = Settings.load(args.data / "options.json")
    except ConfigError as error:
        LOG.error("%s", error)
        return 1
    logging.getLogger().setLevel(settings.log_level.upper())

    import paho.mqtt.client as mqtt
    import usb.backend.libusb1
    import usb.core
    import usb.util

    if usb.backend.libusb1.get_backend() is None:
        LOG.error("The libusb backend is unavailable")
        return 1
    if args.check:
        LOG.info("App options and the libusb backend are valid")
        return 0

    stopping = Event()

    def stop(_signal, _frame):
        stopping.set()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    LOG.info("Starting Logitech Litra USB %s", __version__)

    broker = settings.broker
    while broker is None and not stopping.is_set():
        try:
            broker = supervisor_broker(
                os.environ.get("SUPERVISOR_TOKEN", ""), os.environ.get("SUPERVISOR_SOCKET", "")
            )
        except ServiceUnavailable:
            LOG.warning("Waiting for the Supervisor MQTT service. Is Mosquitto Broker running?")
            stopping.wait(15)
        except ConfigError as error:
            LOG.error("%s", error)
            return 1
    if stopping.is_set():
        return 0

    try:
        registry = Registry(args.data / "devices.json")
    except OSError, ValueError, KeyError, TypeError:
        LOG.error("Could not load or create the saved device registry in the app data directory")
        return 1
    bridge = MqttBridge(mqtt, broker, registry.installation, settings.discovery_prefix)
    controller = Controller(UsbBus(usb.core, usb.util), bridge, registry, settings)
    bridge.start()
    LOG.info("Scanning for Litra Glow lights")
    try:
        while not stopping.is_set():
            controller.tick()
            stopping.wait(0.05)
    finally:
        try:
            controller.close()
        finally:
            bridge.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
