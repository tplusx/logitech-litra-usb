"""Linux USB HID transport through PyUSB and libusb."""

import logging
from dataclasses import dataclass

from .light import LOGITECH, PRODUCTS, Capabilities

LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class UsbCandidate:
    device: object
    capabilities: Capabilities

    @property
    def address(self) -> tuple[int, int]:
        return self.device.bus, self.device.address

    @property
    def port(self) -> str | None:
        if not self.device.port_numbers:
            return None
        return f"{self.device.bus}-" + ".".join(map(str, self.device.port_numbers))


class UsbBus:
    def __init__(self, core, util):
        self.core = core
        self.util = util

    def scan(self) -> list[UsbCandidate]:
        devices = self.core.find(
            find_all=True, idVendor=LOGITECH, custom_match=lambda dev: dev.idProduct in PRODUCTS
        )
        candidates = [UsbCandidate(dev, PRODUCTS[dev.idProduct]) for dev in devices]
        return sorted(candidates, key=lambda candidate: (candidate.port or "", candidate.address))

    def open(self, candidate: UsbCandidate):
        connection = UsbConnection(candidate, self.util, self.core.USBTimeoutError)
        try:
            connection.claim()
        except (OSError, ValueError, KeyError) as error:
            connection.close()
            raise OSError(f"Cannot claim the Glow's HID interface: {error}") from error
        return connection


class UsbConnection:
    def __init__(self, candidate: UsbCandidate, util, timeout_error):
        self.device = candidate.device
        self.capabilities = candidate.capabilities
        self.util = util
        self.timeout_error = timeout_error
        self.detached = False
        self.claimed = False
        self.input_endpoint = None

    @property
    def serial(self) -> str | None:
        try:
            serial = self.device.serial_number
        except OSError, ValueError:
            return None
        return (serial or "").strip() or None

    def claim(self) -> None:
        number = self.capabilities.interface
        # Do not reset the USB configuration. It may already be in use by the kernel.
        interface = self.util.find_descriptor(
            self.device.get_active_configuration(),
            bInterfaceNumber=number,
            bAlternateSetting=0,
            bInterfaceClass=3,
        )
        if interface is None:
            raise OSError("Expected a USB HID interface with alternate setting zero")
        endpoints = [
            endpoint.bEndpointAddress for endpoint in interface if endpoint.bmAttributes & 3 == 3
        ]
        inputs = [endpoint for endpoint in endpoints if endpoint & 0x80]
        if self.capabilities.output_endpoint not in endpoints or len(inputs) != 1:
            raise OSError("Unexpected HID interrupt endpoints")
        self.input_endpoint = inputs[0]
        if self.device.is_kernel_driver_active(number):
            self.device.detach_kernel_driver(number)
            self.detached = True
        self.util.claim_interface(self.device, number)
        self.claimed = True

    def write(self, packet: bytes, timeout_ms: int) -> int:
        return self.device.write(self.capabilities.output_endpoint, packet, timeout=timeout_ms)

    def read(self, timeout_ms: int) -> bytes:
        try:
            return bytes(self.device.read(self.input_endpoint, 64, timeout=timeout_ms))
        except self.timeout_error:
            return b""

    def close(self) -> None:
        number = self.capabilities.interface
        if self.claimed:
            try:
                self.util.release_interface(self.device, number)
            except OSError:
                LOG.debug("Could not release the USB interface")
            self.claimed = False
        if self.detached:
            try:
                self.device.attach_kernel_driver(number)
            except OSError:
                LOG.debug("Could not reattach the kernel HID driver")
            self.detached = False
        try:
            self.util.dispose_resources(self.device)
        except OSError:
            LOG.debug("Could not dispose of USB resources")
