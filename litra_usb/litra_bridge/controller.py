"""Reconcile attached lights with Home Assistant without persisting commands or state."""

import logging
from dataclasses import dataclass
from time import monotonic

from .hid import HidLight
from .light import LightState, parse_command
from .registry import light_id
from .usb import UsbCandidate

LOG = logging.getLogger(__name__)
MAX_COMMAND_AGE = 5


@dataclass
class ConnectedLight:
    key: str
    port_id: str
    device: HidLight
    state: LightState
    attached_at: float
    next_poll: float
    read_session: int | None


class Controller:
    def __init__(self, usb, mqtt, registry, settings, clock=monotonic):
        self.usb = usb
        self.mqtt = mqtt
        self.registry = registry
        self.settings = settings
        self.clock = clock
        self.next_scan = 0
        self.lights: dict[tuple[int, int], ConnectedLight] = {}
        self.usb_errors: set[tuple[int, int]] = set()
        self.scan_failed = False
        self.synced = None
        self.advertised: dict[str, LightState | None] = {}

    def _remove(self, address, reason: str) -> None:
        light = self.lights.pop(address)
        LOG.info("Litra Glow %s unavailable (%s)", light.key, reason)
        light.device.transport.close()

    def _identity(self, candidate: UsbCandidate, serial: str | None) -> tuple[str, str]:
        product = candidate.device.idProduct
        port = candidate.port or f"{candidate.address[0]}-address-{candidate.address[1]}"
        port_id = light_id(product, f"port:{self.registry.installation}:{port}")
        if serial is None:
            return port_id, port_id
        serial_id = light_id(product, f"serial:{serial}")
        owner = self.registry.duplicate_owners.get(serial_id)
        if owner is None:
            active_owner = next(
                (light for light in self.lights.values() if light.key == serial_id), None
            )
            if active_owner is not None:
                owner = active_owner.port_id
                self.registry.remember_duplicate_owner(serial_id, owner)
        if owner is not None and owner != port_id:
            return light_id(product, f"duplicate:{port_id}:{serial_id}"), port_id
        return serial_id, port_id

    def _attach(self, candidate: UsbCandidate) -> None:
        transport = None
        attached = False
        address = candidate.address
        try:
            transport = self.usb.open(candidate)
            device = HidLight(transport, candidate.capabilities)
            session = self.mqtt.session
            state = device.read_state()
            key, port_id = self._identity(candidate, transport.serial)
            now = self.clock()
            self.registry.remember(key)
            self.lights[address] = ConnectedLight(
                key, port_id, device, state, now, now + self.settings.poll_seconds, session
            )
            self.usb_errors.discard(address)
            attached = True
            LOG.info("Litra Glow %s found and read over USB", key)
        except OSError as error:
            if address not in self.usb_errors:
                LOG.warning("USB bus %s device %s: %s. Retrying", *address, error)
                self.usb_errors.add(address)
        finally:
            if transport is not None and not attached:
                transport.close()

    def _scan(self) -> None:
        try:
            candidates = self.usb.scan()
        except OSError as error:
            if not self.scan_failed:
                LOG.warning("Could not scan USB devices: %s. Retrying", error)
            self.scan_failed = True
            return
        self.scan_failed = False
        addresses = {candidate.address for candidate in candidates}
        self.usb_errors.intersection_update(addresses)
        for address in self.lights.keys() - addresses:
            self._remove(address, "disconnected")
        for candidate in candidates:
            if candidate.address not in self.lights:
                self._attach(candidate)

    def _poll(self) -> None:
        session = self.mqtt.session
        for address, light in list(self.lights.items()):
            session_changed = session is not None and session != light.read_session
            if not session_changed and self.clock() < light.next_poll:
                continue
            try:
                light.state = light.device.read_state()
                light.next_poll = self.clock() + self.settings.poll_seconds
                light.read_session = session
            except OSError as error:
                self._remove(address, str(error))

    def _sync(self) -> None:
        session = self.mqtt.session
        if session is None:
            return
        marker = session, self.mqtt.births
        full = self.synced != marker
        live = {light.key: light for light in self.lights.values()}
        # Mark missing lights offline before a new session marks the bridge online.
        for key in sorted(self.registry.known - live.keys()):
            if full or key not in self.advertised or self.advertised[key] is not None:
                if not self.mqtt.availability(key, False):
                    return
                self.advertised[key] = None
        for key, light in live.items():
            # A broker connection established during the USB pass needs a fresh read.
            if light.read_session != session:
                return
            published = self.advertised.get(key)
            caps = light.device.capabilities
            if full or published is None:
                if not self.mqtt.announce(key, caps, light.state):
                    return
            elif published != light.state and not self.mqtt.state(key, caps, light.state):
                return
            self.advertised[key] = light.state
        if full and self.mqtt.online() and self.mqtt.session == session:
            self.synced = marker

    def _commands(self) -> None:
        for _ in range(8):
            message = self.mqtt.next_command()
            if message is None:
                return
            if (
                self.synced is None
                or message.session != self.mqtt.session
                or message.session != self.synced[0]
                or self.clock() - message.received_at > MAX_COMMAND_AGE
                or self.advertised.get(message.key) is None
            ):
                continue
            for address, light in self.lights.items():
                if light.key != message.key or message.received_at < light.attached_at:
                    continue
                try:
                    command = parse_command(message.payload)
                except ValueError as error:
                    LOG.debug("Ignored MQTT command: %s", error)
                    break
                try:
                    light.state = light.device.apply(command)
                    light.next_poll = self.clock() + self.settings.poll_seconds
                except OSError as error:
                    self._remove(address, str(error))
                break

    def tick(self) -> None:
        if self.clock() >= self.next_scan:
            self._scan()
            self.next_scan = self.clock() + self.settings.scan_seconds
        self._poll()
        self._sync()
        self._commands()
        self._sync()

    def close(self) -> None:
        for light in self.lights.values():
            light.device.transport.close()
        self.lights.clear()
