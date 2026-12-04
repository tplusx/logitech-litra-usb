import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from litra_bridge.light import LOGITECH, PRODUCTS
from litra_bridge.usb import UsbBus, UsbCandidate
from usb.util import find_descriptor


class UsbTests(unittest.TestCase):
    def setUp(self):
        self.core = Mock()
        self.core.USBTimeoutError = TimeoutError
        self.util = Mock()
        self.util.find_descriptor.side_effect = find_descriptor
        self.bus = UsbBus(self.core, self.util)
        self.device = Mock(
            idVendor=LOGITECH, idProduct=0xC900, bus=1, address=6, port_numbers=(2, 3)
        )
        self.device.serial_number = "device"
        self.candidate = UsbCandidate(self.device, PRODUCTS[0xC900])

    def test_discovery_filters_vendor_and_product(self):
        devices = [
            self.device,
            SimpleNamespace(idVendor=LOGITECH, idProduct=0xC901),
            SimpleNamespace(idVendor=LOGITECH, idProduct=0xC903),
            SimpleNamespace(idVendor=0x23, idProduct=0xC900),
        ]
        self.core.find.side_effect = lambda *, find_all, idVendor, custom_match: (
            dev for dev in devices if dev.idVendor == idVendor and custom_match(dev)
        )
        self.assertEqual(self.bus.scan(), [self.candidate])
        self.assertEqual(self.candidate.port, "1-2.3")

    def set_endpoints(self, addresses, class_code=3, number=0, alternate=0):
        class Interface(list):
            bInterfaceClass = class_code
            bInterfaceNumber = number
            bAlternateSetting = alternate

        interface = Interface(
            SimpleNamespace(bEndpointAddress=address, bmAttributes=3) for address in addresses
        )
        self.device.get_active_configuration.return_value = [interface]

    def test_claims_expected_interface_without_reconfiguring_usb(self):
        self.set_endpoints([0x02, 0x82])
        connection = self.bus.open(self.candidate)
        self.device.set_configuration.assert_not_called()
        self.device.detach_kernel_driver.assert_called_once_with(0)
        self.util.claim_interface.assert_called_once_with(self.device, 0)
        self.device.read.return_value = [17, 255]
        self.assertEqual(connection.read(100), bytes([17, 255]))
        self.device.read.assert_called_once_with(0x82, 64, timeout=100)
        connection.write(b"payload", 200)
        self.device.write.assert_called_once_with(0x02, b"payload", timeout=200)
        connection.close()
        self.util.release_interface.assert_called_once_with(self.device, 0)
        self.device.attach_kernel_driver.assert_called_once_with(0)
        self.util.dispose_resources.assert_called_once_with(self.device)

    def test_rejects_wrong_class_or_endpoints_before_detaching_driver(self):
        for addresses, class_code in (([0x01, 0x81], 3), ([0x02, 0x82], 1)):
            self.set_endpoints(addresses, class_code)
            with self.subTest(addresses=addresses), self.assertRaises(OSError):
                self.bus.open(self.candidate)
        self.device.detach_kernel_driver.assert_not_called()

    def test_rejects_matching_endpoints_on_wrong_interface_or_alternate(self):
        for number, alternate in ((1, 0), (0, 1)):
            self.set_endpoints([0x02, 0x82], number=number, alternate=alternate)
            with self.subTest(number=number, alternate=alternate), self.assertRaises(OSError):
                self.bus.open(self.candidate)
        self.device.detach_kernel_driver.assert_not_called()

    def test_failed_claim_reattaches_kernel_driver(self):
        self.set_endpoints([0x02, 0x82])
        self.util.claim_interface.side_effect = PermissionError("USB access denied")
        with self.assertRaisesRegex(OSError, "USB access denied"):
            self.bus.open(self.candidate)
        self.device.attach_kernel_driver.assert_called_once_with(0)
        self.util.dispose_resources.assert_called_once_with(self.device)
