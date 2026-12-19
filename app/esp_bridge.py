"""Serial link to the ESP32, following docs/protocol.md (section 1).

The bridge talks to a "transport" with two methods, write_line() and read_line().
SerialTransport is the real ESP32 on a USB port; app/fake_esp.py pretends to be one.
"""

import time
from dataclasses import dataclass

BAUD = 115200
RESET_PULSE_S = 0.1  # how long the ESP32's EN (reset) pin is held low


class EspError(Exception):
    """The ESP32 sent an ERR:<code> line."""


@dataclass
class Reading:
    weight_g: int
    metal: bool


def parse_reading(line: str) -> Reading:
    """'W:25,M:0' -> Reading(weight_g=25, metal=False). A damaged line raises EspError."""
    try:
        fields = dict(part.split(":", 1) for part in line.split(","))
        return Reading(int(fields["W"]), fields["M"] == "1")
    except (KeyError, ValueError) as err:
        raise EspError(f"bad reading {line!r}") from err


class SerialTransport:
    """The real ESP32. Needs pyserial: pip install pyserial

    port is a port name such as "COM5" or "/dev/ttyUSB0", or a pyserial URL:
    "loop://" sends every line straight back, which is handy for testing.

    It restarts the ESP32 when it opens the port, like the upload tool does. The ESP32
    says READY only once, when it starts, and just opening the port doesn't restart it
    (tried on Windows with a CP2102 board: 1 restart in 7 opens). Without the restart
    the app would wait for a READY that was sent when the board was plugged in.
    reset=False keeps the ESP32 running, to watch what it is doing now.
    """

    def __init__(self, port: str, baud: int = BAUD, reset: bool = True):
        import serial  # only needed with real hardware

        self._serial = serial.serial_for_url(port, baud, timeout=0.1, do_not_open=True)
        # On ESP32 boards RTS drives EN (reset) and DTR drives GPIO 0. Both off before
        # opening, so that opening the port neither restarts the board by chance nor
        # starts it in its download mode (GPIO 0 low while EN goes high).
        self._serial.dtr = False
        self._serial.rts = False
        self._serial.open()
        if reset:
            self.reset()

    def reset(self) -> None:
        """Restart the ESP32 and throw away every line it sent before."""
        self._serial.dtr = False           # GPIO 0 high: run our program, not the download mode
        self._serial.rts = True            # EN low: the ESP32 stops
        time.sleep(RESET_PULSE_S)
        self._serial.reset_input_buffer()  # old lines, e.g. an ERR from before the restart
        self._serial.rts = False           # EN high: it starts again and says READY

    def write_line(self, line: str) -> None:
        self._serial.write((line + "\n").encode("ascii"))

    def read_line(self) -> str | None:
        raw = self._serial.readline()
        return raw.decode("ascii", errors="replace").strip() or None


class EspBridge:
    def __init__(self, transport):
        self.transport = transport

    def send(self, message: str) -> None:
        self.transport.write_line(message)

    def wait_for(self, prefix: str, timeout: float | None = 2.0) -> str:
        """Read lines until one starts with prefix. timeout=None waits forever."""
        deadline = None if timeout is None else time.monotonic() + timeout
        while deadline is None or time.monotonic() < deadline:
            line = self.transport.read_line()
            if not line:
                time.sleep(0.005)
                continue
            if line.startswith("ERR:"):
                raise EspError(line[4:])
            if line.startswith(prefix):
                return line
        raise TimeoutError(f"no {prefix} from the ESP32 in {timeout} s")

    def wait_item(self, timeout: float | None = None) -> Reading:
        """Blocks until an item is in the chamber, returns its weight and metal reading."""
        self.wait_for("ITEM", timeout)
        return parse_reading(self.wait_for("W:", 1.0))

    def sort(self, bin_no: int, timeout: float = 3.0) -> None:
        self.send(f"SORT:{bin_no}")
        line = self.wait_for("DONE:", timeout)
        if line != f"DONE:{bin_no}":
            raise EspError(f"asked for bin {bin_no}, got {line}")

    def hold(self) -> None:
        self.send("HOLD")

    def tare(self) -> None:
        self.send("TARE")

    def ping(self, timeout: float = 1.0) -> bool:
        self.send("PING")
        try:
            self.wait_for("PONG", timeout)
            return True
        except TimeoutError:
            return False
