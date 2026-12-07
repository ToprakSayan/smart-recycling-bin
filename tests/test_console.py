import unittest

from app.esp_console import Console, find_esp_port
from app.fake_esp import FakeEsp


class PortDetection(unittest.TestCase):
    def test_picks_the_only_esp_like_port(self):
        ports = [("COM3", "Intel(R) Active Management Technology - SOL"),
                 ("COM5", "Silicon Labs CP210x USB to UART Bridge")]
        self.assertEqual(find_esp_port(ports), "COM5")

    def test_ch340_boards(self):
        self.assertEqual(find_esp_port([("COM7", "USB-SERIAL CH340")]), "COM7")

    def test_unsure_returns_none(self):
        self.assertIsNone(find_esp_port([]))
        self.assertIsNone(find_esp_port([("COM5", "CP210x"), ("COM6", "CH340")]))


class ConsoleWithFakeEsp(unittest.TestCase):
    def setUp(self):
        self.esp = FakeEsp()
        self.console = Console(self.esp, self.esp)
        self.assertEqual(self.console.poll(), ["READY"])

    def test_drop_and_sort(self):
        self.console.execute("drop 15 metal")
        self.assertEqual(self.console.poll(), ["ITEM", "W:15,M:1"])
        self.console.execute("sort:4")          # typed in lower case
        self.assertEqual(self.console.poll(), ["DONE:4"])

    def test_ping(self):
        self.console.execute("PING")
        self.assertEqual(self.console.poll(), ["PONG"])

    def test_drop_with_a_bad_number_explains_instead_of_crashing(self):
        self.assertIn("usage", self.console.execute("drop abc"))
        self.assertEqual(self.console.poll(), [])

    def test_drop_needs_the_fake(self):
        console = Console(self.esp, fake=None)
        self.assertIn("--fake", console.execute("drop 25"))


if __name__ == "__main__":
    unittest.main()
