"""The ESP32 firmware, compiled for this computer and tested before any part arrives.

- firmware/test/host_sim.cpp runs firmware/smart_bin/bin_controller.cpp with simulated sensors and
  talks over stdin/stdout like the USB serial port. Most tests here connect the app's EspBridge and
  Cycle to it, so the firmware and the app are checked against each other.
- CompiledTests builds and runs the C++ tests in firmware/test: controller_test.cpp (the state machine
  with a simulated clock, plus random runs) and board_test.cpp (the whole firmware with the real
  AccelStepper library on a simulated board).

Needs a C++ compiler: g++ or clang++ on the PATH, or `pip install ziglang`. Skipped otherwise.
"""

import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from app.cycle import Cycle
from app.esp_bridge import EspBridge, EspError, Reading

ROOT = Path(__file__).resolve().parent.parent
FIRMWARE = ROOT / "firmware"
DECISION_TIMEOUT_MS = 800       # shorter than on the board (10 s) so the timeout test is quick
_build_dir = None
SIM = None


def _compiler():
    for name in ("g++", "clang++"):
        path = shutil.which(name)
        if path:
            return [path]
    try:
        import ziglang  # noqa: F401
    except ImportError:
        return None
    return [sys.executable, "-m", "ziglang", "c++"]


def setUpModule():
    global _build_dir, SIM
    compiler = _compiler()
    if compiler is None:
        raise unittest.SkipTest("no C++ compiler (install g++ or `pip install ziglang`)")
    _build_dir = tempfile.TemporaryDirectory()
    SIM = Path(_build_dir.name) / ("host_sim.exe" if os.name == "nt" else "host_sim")
    subprocess.run(
        compiler + ["-std=c++17", "-O1", f"-DDECISION_TIMEOUT_MS={DECISION_TIMEOUT_MS}",
                    "-I", str(FIRMWARE / "smart_bin"), str(FIRMWARE / "test" / "host_sim.cpp"),
                    str(FIRMWARE / "smart_bin" / "bin_controller.cpp"), "-o", str(SIM)],
        check=True, capture_output=True, timeout=600)


def tearDownModule():
    if _build_dir is not None:
        _build_dir.cleanup()


class SimEsp:
    """Transport for EspBridge (write_line / read_line), plus the simulated chamber."""

    def __init__(self, *args):
        self._proc = subprocess.Popen([str(SIM), *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL, text=True, bufsize=1)
        self._lines = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self._proc.stdout:
            self._lines.put(line.strip())

    def write_line(self, line: str) -> None:
        self._proc.stdin.write(line + "\n")
        self._proc.stdin.flush()

    def read_line(self):
        try:
            return self._lines.get_nowait()
        except queue.Empty:
            return None

    def expect(self, wanted: str, timeout: float = 2.0) -> None:
        """The next line from the ESP must be `wanted`."""
        try:
            line = self._lines.get(timeout=timeout)
        except queue.Empty:
            raise AssertionError(f"expected {wanted!r}, got nothing") from None
        if line != wanted:
            raise AssertionError(f"expected {wanted!r}, got {line!r}")

    def silent_for(self, seconds: float) -> bool:
        try:
            line = self._lines.get(timeout=seconds)
        except queue.Empty:
            return True
        raise AssertionError(f"expected nothing, got {line!r}")

    def put(self, grams, metal=False, flat=False):
        self.write_line(f"#PUTFLAT {grams}" if flat else f"#PUT {grams} {int(metal)}")

    def remove(self):
        self.write_line("#REMOVE")

    def close(self):
        try:
            self.write_line("#QUIT")
        except OSError:
            pass
        try:
            self._proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self._proc.kill()
        self._proc.stdin.close()
        self._proc.stdout.close()


class FirmwareTest(unittest.TestCase):
    def start(self, *args):
        self.esp = SimEsp(*args)
        self.addCleanup(self.esp.close)
        self.bridge = EspBridge(self.esp)
        return self.esp

    def setUp(self):
        self.start()
        self.bridge.wait_for("READY", 3.0)


class Protocol(FirmwareTest):
    def test_ping(self):
        self.assertTrue(self.bridge.ping())

    def test_full_cycle(self):
        self.bridge.tare()
        self.esp.put(25)
        self.assertEqual(self.bridge.wait_item(timeout=3.0), Reading(25, False))
        self.bridge.sort(2)                     # raises unless DONE:2 comes back

    def test_metal_item(self):
        self.esp.put(15, metal=True)
        self.assertEqual(self.bridge.wait_item(timeout=3.0), Reading(15, True))

    def test_flat_item_the_ir_misses_is_found_by_the_scale(self):
        self.esp.put(40, flat=True)
        self.assertEqual(self.bridge.wait_item(timeout=3.0), Reading(40, False))

    def test_held_item_waits_for_the_users_answer(self):
        self.esp.put(8)
        self.bridge.wait_item(timeout=3.0)
        self.bridge.hold()
        self.assertTrue(self.esp.silent_for(DECISION_TIMEOUT_MS / 1000 + 0.3))   # no timeout once held
        self.bridge.sort(1)

    def test_held_item_taken_out_then_next_item(self):
        self.esp.put(5)
        self.bridge.wait_item(timeout=3.0)
        self.bridge.hold()
        self.esp.remove()
        time.sleep(1.0)                         # IR clear for 0.5 s and three light samples
        self.esp.put(30)
        self.assertEqual(self.bridge.wait_item(timeout=3.0), Reading(30, False))

    def test_no_answer_from_the_laptop_keeps_the_item(self):
        self.esp.put(20)
        self.bridge.wait_item(timeout=3.0)
        with self.assertRaisesRegex(EspError, "TIMEOUT"):
            self.bridge.wait_for("DONE:", 3.0)
        self.bridge.sort(3)                     # a late answer still sorts it

    def test_item_is_reported_once(self):
        self.esp.put(25)
        self.bridge.wait_item(timeout=3.0)
        self.bridge.sort(2)
        self.assertTrue(self.esp.silent_for(1.0))

    def test_stuck_item(self):
        self.esp.put(30)
        self.bridge.wait_item(timeout=3.0)
        self.esp.write_line("#STUCK")
        with self.assertRaisesRegex(EspError, "STUCK"):
            self.bridge.sort(2)

    def test_second_sort_while_sorting_is_refused(self):
        self.esp.put(30)
        self.bridge.wait_item(timeout=3.0)
        self.esp.write_line("SORT:2")
        self.esp.write_line("SORT:2")
        self.esp.expect("ERR:BUSY")
        self.esp.expect("DONE:2")

    def test_bad_messages(self):
        for sent, answer in (("SORT:7", "ERR:BIN"), ("SORT:x", "ERR:BIN"), ("SORT:2", "ERR:NO_ITEM"),
                             ("BLAH", "ERR:UNKNOWN"), ("ping", "PONG"), ("PING\r", "PONG"),
                             ("X" * 60, "ERR:UNKNOWN")):
            self.esp.write_line(sent)
            self.esp.expect(answer)

    def test_tare_needs_an_empty_chamber(self):
        self.esp.put(50)
        self.bridge.wait_item(timeout=3.0)
        self.esp.write_line("TARE")
        self.esp.expect("ERR:NOT_EMPTY")

    def test_status_for_manual_testing(self):
        self.esp.write_line("STATUS")
        self.esp.expect("STATUS:IDLE,G:0,M:0,IR:0")


class Startup(FirmwareTest):
    def setUp(self):
        pass        # each test starts the simulator itself

    def test_missing_scale(self):
        esp = self.start("--no-scale")
        esp.expect("ERR:SCALE")
        with self.assertRaisesRegex(EspError, "SCALE"):     # repeated every 2 s, never READY
            self.bridge.wait_for("READY", 2.5)

    def test_item_left_in_the_chamber(self):
        esp = self.start("--item", "50")
        esp.expect("ERR:NOT_EMPTY")
        esp.remove()
        esp.expect("READY")

    def test_chute_lost_after_a_reset_during_a_move(self):
        esp = self.start("--chute-lost")
        with self.assertRaisesRegex(EspError, "HOME"):      # never READY: it would sort to wrong bins
            self.bridge.wait_for("READY", 2.5)
        esp.write_line("HOME")                              # the chute was turned to bin 1 by hand
        esp.expect("HOMED")
        esp.expect("READY")


class FixedCamera:
    def capture(self):
        return "photo"


class FixedClassifier:
    def __init__(self, prediction):
        self.prediction = prediction

    def predict(self, image):
        return self.prediction


class WithTheApp(FirmwareTest):
    """The app's sorting cycle against the firmware."""

    def test_confident_item_is_sorted(self):
        cycle = Cycle(self.bridge, FixedCamera(), FixedClassifier({"class": "glass", "confidence": 0.91}))
        self.esp.put(210)
        result = cycle.run_once(timeout=3.0)
        self.assertIsNone(result["error"])
        self.assertEqual((result["decision"].bin, result["reading"]), (3, Reading(210, False)))

    def test_unsure_item_is_held_until_the_user_answers(self):
        cycle = Cycle(self.bridge, FixedCamera(), FixedClassifier(
            {"class": "paper", "confidence": 0.48, "scores": {"paper": 0.48, "plastic": 0.37}}))
        self.esp.put(8)
        self.assertEqual(cycle.run_once(timeout=3.0)["decision"].action, "ask")
        time.sleep(DECISION_TIMEOUT_MS / 1000 + 0.3)   # the user takes their time
        self.assertEqual(cycle.answer("plastic"), 2)

    def test_metal_sensor_overrules_the_model(self):
        cycle = Cycle(self.bridge, FixedCamera(), FixedClassifier({"class": "plastic", "confidence": 0.95}))
        self.esp.put(15, metal=True)
        result = cycle.run_once(timeout=3.0)
        self.assertEqual((result["decision"].bin, result["decision"].reason), (4, "metal_sensor"))


def _accelstepper_src():
    """AccelStepper's source folder: downloaded by `pio run`, or installed by the Arduino IDE."""
    candidates = [os.environ.get("ACCELSTEPPER_SRC", ""),
                  FIRMWARE / ".pio" / "libdeps" / "esp32dev" / "AccelStepper" / "src",
                  Path.home() / "Documents" / "Arduino" / "libraries" / "AccelStepper" / "src",
                  Path.home() / "Arduino" / "libraries" / "AccelStepper" / "src"]
    for folder in candidates:
        if folder and (Path(folder) / "AccelStepper.cpp").is_file():
            return Path(folder)
    return None


class CompiledTests(unittest.TestCase):
    """The C++ tests in firmware/test. Each prints one line per test and exits with 1 on a failure."""

    def build(self, name, sources, flags):
        exe = Path(_build_dir.name) / (name + (".exe" if os.name == "nt" else ""))
        subprocess.run(_compiler() + ["-std=c++17", "-O1", *flags, *map(str, sources), "-o", str(exe)],
                       check=True, capture_output=True, timeout=600)
        return exe

    def run_exe(self, exe, *args):
        result = subprocess.run([str(exe), *args], capture_output=True, text=True, timeout=600)
        self.assertEqual(result.returncode, 0, msg=result.stdout[-4000:])
        return result.stdout

    def test_controller_with_a_simulated_clock(self):
        exe = self.build("controller_test",
                         [FIRMWARE / "test" / "controller_test.cpp", FIRMWARE / "smart_bin" / "bin_controller.cpp"],
                         ["-I", str(FIRMWARE / "smart_bin")])
        self.assertIn(" 0 failed", self.run_exe(exe, "30"))   # 30 random runs

    def test_whole_firmware_on_a_simulated_board(self):
        accel = _accelstepper_src()
        if accel is None:
            self.skipTest("AccelStepper source not found: run `pio run` in firmware/ once, "
                          "or install AccelStepper in the Arduino IDE, or set ACCELSTEPPER_SRC")
        smart_bin = FIRMWARE / "smart_bin"
        exe = self.build("board_test",
                         [FIRMWARE / "test" / "board_test.cpp", smart_bin / "esp32_hardware.cpp",
                          smart_bin / "bin_controller.cpp", accel / "AccelStepper.cpp"],
                         ["-DARDUINO=100", "-I", str(FIRMWARE / "test" / "fake_arduino"), "-I", str(smart_bin),
                          "-I", str(accel)])
        # power on at 0, 15 s before micros() wraps (71.6 min), 20 s before millis() wraps (49.7 days)
        for start in ("0", "4279967296", "4294947296000"):
            with self.subTest(power_on_at_us=start):
                self.run_exe(exe, start)


if __name__ == "__main__":
    unittest.main()
