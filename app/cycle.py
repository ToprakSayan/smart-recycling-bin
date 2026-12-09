"""One sorting cycle: the glue between the ESP32, the camera, the AI model and the screen.

    item in the chamber (ESP32) -> photo -> AI prediction -> decision -> sort or hold -> screen event

The camera, the classifier and the screen are passed in, so each part can be swapped:
the real webcam or a sample image, Batuhan's model or sample predictions, the web page or print().

    camera.capture()          -> an image (any object the classifier understands)
    classifier.predict(image) -> {"class": "plastic", "confidence": 0.82, "scores": {...}}
    on_event(event)           -> receives the screen messages from docs/protocol.md (section 3)

If a part fails (camera, model, ESP32), the item is held in the chamber, the screen gets an
"error" event and the cycle returns, so the bin never freezes in front of the jury.
"""

import threading
import time
from itertools import count

from app.decision import BINS, decide
from app.esp_bridge import EspError

ESP_FAILURES = (EspError, TimeoutError)


class Cycle:
    def __init__(self, bridge, camera, classifier, on_event=None, sort_timeout: float = 5.0):
        self.bridge = bridge
        self.camera = camera
        self.classifier = classifier
        self.on_event = on_event or (lambda event: None)
        # How long to wait for DONE before calling it a failure. The chute needs up to about
        # 3.5 s for the farthest bin (firmware/README.md), so 5 s leaves room.
        self.sort_timeout = sort_timeout
        self._ids = count(1)
        self.pending = None     # item waiting for the user's answer
        self._answering = threading.Lock()  # one answer at a time, so a double tap sorts once

    def run_once(self, timeout: float | None = None) -> dict:
        """Waits for one item and handles it. Returns what happened, with step timings in ms.

        Raises TimeoutError only when no item arrives within timeout.
        """
        self.on_event({"type": "status", "state": "waiting"})
        try:
            reading = self.bridge.wait_item(timeout)
        except EspError as err:
            return self._fail(None, None, None, "esp", err, time.perf_counter())
        item_id = next(self._ids)
        started = time.perf_counter()
        self.on_event({"type": "status", "state": "analyzing"})

        try:
            image = self.camera.capture()
        except Exception as err:    # whatever the camera library raises
            return self._fail(item_id, reading, None, "camera", err, started)
        photo_done = time.perf_counter()
        try:
            prediction = self.classifier.predict(image)
        except Exception as err:    # whatever the model raises
            return self._fail(item_id, reading, None, "model", err, started)
        ai_done = time.perf_counter()
        decision = decide(prediction, reading.weight_g, reading.metal)

        try:
            if decision.action == "sort":
                self.bridge.sort(decision.bin, self.sort_timeout)
                event = {"type": "detected", "id": item_id, "class": decision.cls,
                         "conf": prediction["confidence"], "weight": reading.weight_g,
                         "metal": reading.metal, "bin": decision.bin, "reason": decision.reason}
            elif decision.action == "ask":
                self.bridge.hold()
                self.pending = {
                    "id": item_id,
                    "reading": reading,
                    "prediction": prediction,
                    "options": decision.options,
                }
                event = {"type": "ask", "id": item_id, "options": decision.options}
            else:
                self.bridge.hold()
                event = {"type": "hold", "id": item_id}
        except ESP_FAILURES as err:
            return self._fail(item_id, reading, prediction, "sorting", err, started)
        done = time.perf_counter()
        self.on_event(event)

        return {
            "id": item_id,
            "reading": reading,
            "prediction": prediction,
            "decision": decision,
            "error": None,
            "timings_ms": {
                "photo": _ms(started, photo_done),
                "ai": _ms(photo_done, ai_done),
                "decision_and_sort": _ms(ai_done, done),
                "total": _ms(started, done),
            },
        }

    def answer(self, cls: str) -> int | None:
        """The user picked a class on the screen for the held item. Returns the bin, or None if sorting failed.

        Raises RuntimeError when no item is waiting or another answer is still being sorted
        (a double tap on the phone), and ValueError when cls was not offered.
        A web server can reply 409 and 400 for these.
        """
        if not self._answering.acquire(blocking=False):
            raise RuntimeError("another answer is already being sorted")
        try:
            return self._sort_answer(cls)
        finally:
            self._answering.release()

    def _sort_answer(self, cls: str) -> int | None:
        if self.pending is None:
            raise RuntimeError("no item is waiting for an answer")
        item = self.pending
        if cls not in item["options"]:
            raise ValueError(f"{cls!r} is not one of the options {item['options']}")
        bin_no = BINS[cls]
        try:
            self.bridge.sort(bin_no, self.sort_timeout)
        except ESP_FAILURES as err:
            self.on_event({"type": "error", "id": item["id"], "step": "sorting", "message": str(err)})
            return None     # still pending, the answer can be sent again
        self.pending = None
        self.on_event({"type": "detected", "id": item["id"], "class": cls,
                       "conf": item["prediction"]["confidence"], "weight": item["reading"].weight_g,
                       "metal": item["reading"].metal, "bin": bin_no, "reason": "user"})
        return bin_no

    def _fail(self, item_id, reading, prediction, step, err, started) -> dict:
        try:
            self.bridge.hold()      # keep the item in the chamber
        except ESP_FAILURES:
            pass
        self.on_event({"type": "error", "id": item_id, "step": step, "message": str(err)})
        return {
            "id": item_id,
            "reading": reading,
            "prediction": prediction,
            "decision": None,
            "error": f"{step}: {err}",
            "timings_ms": {"total": _ms(started, time.perf_counter())},
        }


def _ms(start: float, end: float) -> float:
    return round((end - start) * 1000, 1)
