"""One sorting cycle: the glue between the ESP32, the camera, the AI model and the screen.

    item in the chamber (ESP32) -> photo -> AI prediction -> decision -> sort or hold -> screen event

The camera, the classifier and the screen are passed in, so each part can be swapped:
the real webcam or a sample image, Batuhan's model or sample predictions, the web page or print().

    camera.capture()          -> an image (any object the classifier understands)
    classifier.predict(image) -> {"class": "plastic", "confidence": 0.82, "scores": {...}}
    on_event(event)           -> receives the screen messages from docs/protocol.md (section 3)
"""

import time
from itertools import count

from app.decision import BINS, decide


class Cycle:
    def __init__(self, bridge, camera, classifier, on_event=None):
        self.bridge = bridge
        self.camera = camera
        self.classifier = classifier
        self.on_event = on_event or (lambda event: None)
        self._ids = count(1)
        self.pending = None     # item waiting for the user's answer

    def run_once(self, timeout: float | None = None) -> dict:
        """Waits for one item and handles it. Returns what happened, with step timings in ms."""
        self.on_event({"type": "status", "state": "waiting"})
        reading = self.bridge.wait_item(timeout)
        item_id = next(self._ids)
        started = time.perf_counter()
        self.on_event({"type": "status", "state": "analyzing"})

        image = self.camera.capture()
        photo_done = time.perf_counter()
        prediction = self.classifier.predict(image)
        ai_done = time.perf_counter()
        decision = decide(prediction, reading.weight_g, reading.metal)

        if decision.action == "sort":
            self.bridge.sort(decision.bin)
            event = {"type": "detected", "id": item_id, "class": decision.cls,
                     "conf": prediction["confidence"], "weight": reading.weight_g,
                     "metal": reading.metal, "bin": decision.bin, "reason": decision.reason}
        elif decision.action == "ask":
            self.bridge.hold()
            self.pending = {"id": item_id, "reading": reading, "prediction": prediction}
            event = {"type": "ask", "id": item_id, "options": decision.options}
        else:
            self.bridge.hold()
            event = {"type": "hold", "id": item_id}
        done = time.perf_counter()
        self.on_event(event)

        return {
            "id": item_id,
            "reading": reading,
            "prediction": prediction,
            "decision": decision,
            "timings_ms": {
                "photo": _ms(started, photo_done),
                "ai": _ms(photo_done, ai_done),
                "decision_and_sort": _ms(ai_done, done),
                "total": _ms(started, done),
            },
        }

    def answer(self, cls: str) -> int:
        """The user picked a class on the screen for the item that was held. Returns the bin."""
        if self.pending is None:
            raise RuntimeError("no item is waiting for an answer")
        item, self.pending = self.pending, None
        bin_no = BINS[cls]
        self.bridge.sort(bin_no)
        self.on_event({"type": "detected", "id": item["id"], "class": cls,
                       "conf": item["prediction"]["confidence"], "weight": item["reading"].weight_g,
                       "metal": item["reading"].metal, "bin": bin_no, "reason": "user"})
        return bin_no


def _ms(start: float, end: float) -> float:
    return round((end - start) * 1000, 1)
