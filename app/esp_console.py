"""Talk to the ESP32 by hand: see its messages and send protocol commands.

    python -m app.esp_console              # finds the ESP32 port by itself
    python -m app.esp_console --port COM5  # restarts the ESP32 (add --no-reset to keep it running)
    python -m app.esp_console --fake       # no hardware, the fake ESP32

Type a command from docs/protocol.md (SORT:2, TARE, HOLD, PING) and press Enter.
With --fake, "drop 25" or "drop 15 metal" puts an item in the chamber.
Type "quit" to leave.
"""

import argparse
import sys
import threading
import time

from app.esp_bridge import BAUD, SerialTransport
from app.fake_esp import FakeEsp

# USB to serial chips used on ESP32 boards
ESP_CHIPS = ("CP210", "CH340", "CH910", "USB-SERIAL", "USB SERIAL", "UART")


def find_esp_port(ports: list[tuple[str, str]]) -> str | None:
    """ports: (device, description) pairs. Returns the only one that looks like an ESP32, else None."""
    likely = [device for device, description in ports
              if any(chip in description.upper() for chip in ESP_CHIPS)]
    return likely[0] if len(likely) == 1 else None


def list_ports() -> list[tuple[str, str]]:
    from serial.tools import list_ports as pyserial_ports

    return [(p.device, p.description or "") for p in pyserial_ports.comports()]


class Console:
    def __init__(self, transport, fake: FakeEsp | None = None):
        self.transport = transport
        self.fake = fake

    def execute(self, line: str) -> str | None:
        """Runs one typed line. Returns a note for the user, or None."""
        words = line.split()
        if not words:
            return None
        if words[0].lower() == "drop":
            if self.fake is None:
                return "drop only works with --fake"
            try:
                weight_g = int(words[1]) if len(words) > 1 else 25
            except ValueError:
                return "usage: drop <grams> [metal], for example: drop 15 metal"
            metal = len(words) > 2 and words[2].lower() in ("metal", "1")
            self.fake.drop_item(weight_g, metal)
            return None
        self.transport.write_line(line.strip().upper())
        return None

    def poll(self) -> list[str]:
        """Every line the ESP32 has sent since the last call."""
        lines = []
        while line := self.transport.read_line():
            lines.append(line)
        return lines


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Talk to the ESP32 by hand.")
    parser.add_argument("--port", help="serial port, for example COM5")
    parser.add_argument("--baud", type=int, default=BAUD)
    parser.add_argument("--fake", action="store_true", help="use the fake ESP32, no hardware")
    parser.add_argument("--no-reset", action="store_true",
                        help="don't restart the ESP32 when connecting, to watch what it is doing now")
    args = parser.parse_args(argv)

    if args.fake:
        fake = FakeEsp()
        transport = fake
        print("Fake ESP32. Try: drop 25, then SORT:2")
    else:
        fake = None
        port = args.port
        if port is None:
            ports = list_ports()
            print("Serial ports:" if ports else "No serial ports found. Is the ESP32 plugged in?")
            for device, description in ports:
                print(f"  {device}  {description}")
            port = find_esp_port(ports)
            if port is None:
                print("Couldn't tell which one is the ESP32. Run again with --port, for example --port COM5")
                return 1
        transport = SerialTransport(port, args.baud, reset=not args.no_reset)
        restarted = "" if args.no_reset else " The ESP32 restarts now: wait for READY (ERR:SCALE without the scale)."
        print(f"Connected to {port} at {args.baud} baud.{restarted} Type PING to check the link.")

    console = Console(transport, fake)
    stop = threading.Event()

    def show_messages():
        while not stop.is_set():
            for line in console.poll():
                print(f"ESP32 > {line}")
            time.sleep(0.02)

    threading.Thread(target=show_messages, daemon=True).start()
    try:
        for line in sys.stdin:
            if line.strip().lower() in ("quit", "exit"):
                break
            note = console.execute(line)
            if note:
                print(note)
            time.sleep(0.05)   # let the answer print before the next prompt
    except KeyboardInterrupt:
        pass
    stop.set()
    return 0


if __name__ == "__main__":
    sys.exit(main())
