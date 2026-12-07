import unittest

from app.esp_bridge import EspBridge, EspError, Reading, parse_reading
from app.fake_esp import FakeEsp


class Parsing(unittest.TestCase):
    def test_reading(self):
        self.assertEqual(parse_reading("W:25,M:0"), Reading(25, False))
        self.assertEqual(parse_reading("W:152,M:1"), Reading(152, True))

    def test_damaged_reading_is_an_esp_error(self):
        for line in ("W:25", "W:abc,M:0", "W 25 M 0"):
            with self.assertRaises(EspError):
                parse_reading(line)

    def test_fake_esp_rejects_a_bad_bin(self):
        esp = FakeEsp()
        esp.read_line()                 # READY
        esp.write_line("SORT:x")
        self.assertEqual(esp.read_line(), "ERR:BIN")


class BridgeWithFakeEsp(unittest.TestCase):
    def setUp(self):
        self.esp = FakeEsp()
        self.bridge = EspBridge(self.esp)
        self.bridge.wait_for("READY")

    def test_full_cycle(self):
        self.bridge.tare()
        self.esp.drop_item(25, metal=False)
        self.assertEqual(self.bridge.wait_item(timeout=1.0), Reading(25, False))
        self.bridge.sort(2)
        self.assertEqual(self.esp.sorted_bins, [2])
        self.assertTrue(self.esp.tared)

    def test_hold_keeps_the_item(self):
        self.esp.drop_item(5)
        self.bridge.wait_item(timeout=1.0)
        self.bridge.hold()
        self.assertTrue(self.esp.holding)
        self.assertEqual(self.esp.sorted_bins, [])

    def test_ping(self):
        self.assertTrue(self.bridge.ping())

    def test_bad_bin_raises(self):
        with self.assertRaises(EspError):
            self.bridge.sort(7)

    def test_no_item_times_out(self):
        with self.assertRaises(TimeoutError):
            self.bridge.wait_item(timeout=0.05)


try:
    import serial  # noqa: F401
    HAVE_PYSERIAL = True
except ImportError:
    HAVE_PYSERIAL = False


@unittest.skipUnless(HAVE_PYSERIAL, "pyserial is not installed")
class RealSerialTransport(unittest.TestCase):
    def test_loopback_port(self):
        from app.esp_bridge import SerialTransport

        transport = SerialTransport("loop://")      # pyserial's port that sends every line back
        transport.write_line("PING")
        self.assertEqual(transport.read_line(), "PING")


if __name__ == "__main__":
    unittest.main()
