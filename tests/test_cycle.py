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


if __name__ == "__main__":
    unittest.main()
