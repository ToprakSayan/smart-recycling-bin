"""Pretends to be the ESP32, so the app can run without hardware.

Same interface as SerialTransport in app/esp_bridge.py: write_line() and read_line().
"""

from collections import deque


class FakeEsp:
    def __init__(self):
        self._outbox = deque(["READY"])
        self.tared = False
        self.holding = False
        self.sorted_bins = []       # every bin an item was sent to
        self.mechanism_works = True # False: SORT gets no DONE, like a stuck conveyor

    # what a person would do to the real bin

    def drop_item(self, weight_g: int, metal: bool = False) -> None:
        self._outbox.append("ITEM")
        self._outbox.append(f"W:{weight_g},M:{int(metal)}")
        self.holding = True

    def send_error(self, code: str) -> None:
        self._outbox.append(f"ERR:{code}")

    # transport interface, used by EspBridge

    def write_line(self, line: str) -> None:
        command, _, arg = line.partition(":")
        if command == "SORT":
            if not arg.isdigit() or not 1 <= int(arg) <= 4:
                self._outbox.append("ERR:BIN")
                return
            bin_no = int(arg)
            if not self.mechanism_works:
                return
            self.sorted_bins.append(bin_no)
            self.holding = False
            self._outbox.append(f"DONE:{bin_no}")
        elif command == "HOLD":
            self.holding = True
        elif command == "TARE":
            self.tared = True
        elif command == "PING":
            self._outbox.append("PONG")
        else:
            self._outbox.append("ERR:UNKNOWN")

    def read_line(self) -> str | None:
        return self._outbox.popleft() if self._outbox else None
