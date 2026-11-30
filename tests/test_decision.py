import unittest

from app.decision import decide


def prediction(cls, confidence, **scores):
    return {"class": cls, "confidence": confidence, "scores": scores or {cls: confidence}}


class DecisionRules(unittest.TestCase):
    def test_metal_sensor_wins(self):
        d = decide(prediction("plastic", 0.95), 15, metal=True)
        self.assertEqual((d.action, d.cls, d.bin, d.reason), ("sort", "metal", 4, "metal_sensor"))

    def test_light_glass_is_plastic(self):
        d = decide(prediction("glass", 0.80), 22, metal=False)
        self.assertEqual((d.cls, d.bin, d.reason), ("plastic", 2, "weight"))

    def test_heavy_plastic_asks_the_user(self):
        d = decide(prediction("plastic", 0.90), 200, metal=False)
        self.assertEqual((d.action, d.options), ("ask", ["plastic", "glass"]))

    def test_low_confidence_asks_top_two(self):
        d = decide(prediction("paper", 0.48, paper=0.48, plastic=0.37, glass=0.10, metal=0.05), 8, metal=False)
        self.assertEqual((d.action, d.reason, d.options), ("ask", "low_confidence", ["paper", "plastic"]))

    def test_other_is_held(self):
        d = decide(prediction("other", 0.88), 5, metal=False)
        self.assertEqual((d.action, d.bin), ("hold", None))

    def test_confident_prediction_is_sorted(self):
        d = decide(prediction("glass", 0.91), 210, metal=False)
        self.assertEqual((d.action, d.cls, d.bin, d.reason), ("sort", "glass", 3, "model"))


if __name__ == "__main__":
    unittest.main()
