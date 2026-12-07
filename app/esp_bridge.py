"""Serial link to the ESP32, following docs/protocol.md (section 1).

The bridge talks to a "transport" with two methods, write_line() and read_line().
SerialTransport is the real ESP32 on a USB port; app/fake_esp.py pretends to be one.
"""

import time
from dataclasses import dataclass

BAUD = 115200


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
    """

    def __init__(self, port: str, baud: int = BAUD):
        import serial  # only needed with real hardware

        self._serial = serial.serial_for_url(port, baud, timeout=0.1)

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
