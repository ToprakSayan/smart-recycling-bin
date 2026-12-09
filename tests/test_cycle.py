import threading
import time
import unittest

from app.cycle import Cycle
from app.esp_bridge import EspBridge
from app.fake_esp import FakeEsp


class FixedCamera:
    def capture(self):
        return "photo"


class FixedClassifier:
    def __init__(self, prediction):
        self.prediction = prediction

    def predict(self, image):
        return self.prediction


def make_cycle(prediction):
    esp = FakeEsp()
    events = []
    cycle = Cycle(EspBridge(esp), FixedCamera(), FixedClassifier(prediction), events.append)
    cycle.bridge.wait_for("READY")
    return esp, cycle, events


class CycleTests(unittest.TestCase):
    def test_confident_item_is_sorted_and_reported(self):
        esp, cycle, events = make_cycle({"class": "glass", "confidence": 0.91})
        esp.drop_item(210)
        result = cycle.run_once(timeout=1.0)
        self.assertEqual(esp.sorted_bins, [3])
        self.assertEqual([e["type"] for e in events], ["status", "status", "detected"])
        self.assertEqual(events[-1]["bin"], 3)
        self.assertEqual(set(result["timings_ms"]), {"photo", "ai", "decision_and_sort", "total"})

    def test_unsure_item_waits_for_the_user(self):
        esp, cycle, events = make_cycle(
            {"class": "paper", "confidence": 0.48, "scores": {"paper": 0.48, "plastic": 0.37}})
        esp.drop_item(8)
        cycle.run_once(timeout=1.0)
        self.assertEqual(events[-1], {"type": "ask", "id": 1, "options": ["paper", "plastic"]})
        self.assertTrue(esp.holding)

        self.assertEqual(cycle.answer("plastic"), 2)
        self.assertEqual(esp.sorted_bins, [2])
        self.assertEqual(events[-1]["reason"], "user")

    def test_other_is_held(self):
        esp, cycle, events = make_cycle({"class": "other", "confidence": 0.88})
        esp.drop_item(5)
        cycle.run_once(timeout=1.0)
        self.assertEqual(events[-1], {"type": "hold", "id": 1})
        self.assertEqual(esp.sorted_bins, [])

    def test_answer_without_a_waiting_item_fails(self):
        _, cycle, _ = make_cycle({"class": "glass", "confidence": 0.91})
        with self.assertRaises(RuntimeError):
            cycle.answer("glass")


class BrokenCamera:
    def capture(self):
        raise OSError("webcam unplugged")


class BrokenClassifier:
    def predict(self, image):
        raise ValueError("model file missing")


class FailureTests(unittest.TestCase):
    def make(self, camera=None, classifier=None):
        self.esp = FakeEsp()
        self.events = []
        self.cycle = Cycle(EspBridge(self.esp), camera or FixedCamera(),
                           classifier or FixedClassifier({"class": "glass", "confidence": 0.91}),
                           self.events.append, sort_timeout=0.05)
        self.cycle.bridge.wait_for("READY")

    def assert_held_with_error(self, result, step):
        self.assertEqual(result["error"].split(":")[0], step)
        self.assertEqual(self.events[-1]["type"], "error")
        self.assertEqual(self.events[-1]["step"], step)
        self.assertTrue(self.esp.holding)
        self.assertEqual(self.esp.sorted_bins, [])

    def test_camera_failure(self):
        self.make(camera=BrokenCamera())
        self.esp.drop_item(210)
        self.assert_held_with_error(self.cycle.run_once(timeout=1.0), "camera")

    def test_model_failure(self):
        self.make(classifier=BrokenClassifier())
        self.esp.drop_item(210)
        self.assert_held_with_error(self.cycle.run_once(timeout=1.0), "model")

    def test_stuck_mechanism(self):
        self.make()
        self.esp.mechanism_works = False
        self.esp.drop_item(210)
        self.assert_held_with_error(self.cycle.run_once(timeout=1.0), "sorting")

    def test_esp_error_while_waiting(self):
        self.make()
        self.esp.send_error("SCALE")
        result = self.cycle.run_once(timeout=1.0)
        self.assertEqual(result["error"], "esp: SCALE")
        self.assertEqual(self.events[-1]["step"], "esp")

    def test_damaged_weight_line_is_an_error_not_a_crash(self):
        self.make()
        self.esp._outbox.extend(["ITEM", "W:25,M"])
        result = self.cycle.run_once(timeout=1.0)
        self.assertTrue(result["error"].startswith("esp: bad reading"))
        self.assertEqual(self.events[-1]["step"], "esp")

    def test_answer_must_be_one_of_the_options(self):
        self.make(classifier=FixedClassifier(
            {"class": "paper", "confidence": 0.48, "scores": {"paper": 0.48, "plastic": 0.37}}))
        self.esp.drop_item(8)
        self.cycle.run_once(timeout=1.0)
        for wrong in ("metal", "banana"):
            with self.assertRaises(ValueError):
                self.cycle.answer(wrong)
        self.assertIsNotNone(self.cycle.pending)
        self.assertEqual(self.esp.sorted_bins, [])

    def test_failed_answer_can_be_retried(self):
        self.make(classifier=FixedClassifier(
            {"class": "paper", "confidence": 0.48, "scores": {"paper": 0.48, "plastic": 0.37}}))
        self.esp.drop_item(8)
        self.cycle.run_once(timeout=1.0)
        self.esp.mechanism_works = False
        self.assertIsNone(self.cycle.answer("paper"))
        self.assertIsNotNone(self.cycle.pending)
        self.esp.mechanism_works = True
        self.assertEqual(self.cycle.answer("paper"), 1)


class SlowEsp(FakeEsp):
    """SORT takes a while, like a real conveyor."""

    def write_line(self, line):
        if line.startswith("SORT"):
            time.sleep(0.2)
        super().write_line(line)


class DoubleTapTests(unittest.TestCase):
    def test_double_tap_on_the_answer_sorts_once(self):
        esp = SlowEsp()
        cycle = Cycle(EspBridge(esp), FixedCamera(), FixedClassifier(
            {"class": "paper", "confidence": 0.48, "scores": {"paper": 0.48, "plastic": 0.37}}),
            sort_timeout=1.0)
        cycle.bridge.wait_for("READY")
        esp.drop_item(8)
        cycle.run_once(timeout=1.0)

        results = []

        def tap():
            try:
                results.append(cycle.answer("plastic"))
            except RuntimeError:
                results.append("refused")

        taps = [threading.Thread(target=tap) for _ in range(2)]
        for t in taps:
            t.start()
        for t in taps:
            t.join()
        self.assertEqual(esp.sorted_bins, [2])
        self.assertEqual(sorted(results, key=str), [2, "refused"])
        self.assertIsNone(cycle.pending)


if __name__ == "__main__":
    unittest.main()
