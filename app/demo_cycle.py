"""End to end demo without hardware: the fake ESP32, a sample camera and sample AI predictions.

Run from the repository root:

    python -m app.demo_cycle
    python -m app.demo_cycle --log docs/tests/demo.csv      # also writes a test log
    python -m app.kpi_log report docs/tests/demo.csv        # then shows the KPIs
"""

import argparse

from app.cycle import Cycle
from app.esp_bridge import EspBridge
from app.fake_esp import FakeEsp
from app.kpi_log import KpiLog

# (item, correct class, weight in grams, metal sensor, what the AI model might say)
SAMPLES = [
    ("Plastic bottle", "plastic", 25, False,
     {"class": "plastic", "confidence": 0.82, "scores": {"plastic": 0.82, "glass": 0.12, "paper": 0.04, "metal": 0.02}}),
    ("Painted drink can", "metal", 15, True,
     {"class": "plastic", "confidence": 0.55, "scores": {"plastic": 0.55, "metal": 0.40, "glass": 0.03, "paper": 0.02}}),
    ("Glass jar", "glass", 210, False,
     {"class": "glass", "confidence": 0.91, "scores": {"glass": 0.91, "plastic": 0.07, "metal": 0.01, "paper": 0.01}}),
    ("Clear bottle seen as glass", "plastic", 22, False,
     {"class": "glass", "confidence": 0.70, "scores": {"glass": 0.70, "plastic": 0.28, "metal": 0.01, "paper": 0.01}}),
    ("Crumpled paper", "paper", 8, False,
     {"class": "paper", "confidence": 0.48, "scores": {"paper": 0.48, "plastic": 0.37, "glass": 0.10, "metal": 0.05}}),
    ("Food wrapper", "other", 5, False,
     {"class": "other", "confidence": 0.88, "scores": {"other": 0.88, "plastic": 0.08, "paper": 0.04}}),
]


class SampleCamera:
    """Stands in for the webcam: the 'photo' is just the name of the item in the chamber."""

    def __init__(self):
        self.current = None

    def capture(self):
        return self.current


class SampleClassifier:
    """Stands in for the AI model: looks up the prediction prepared for each sample."""

    def __init__(self, samples):
        self.predictions = {name: prediction for name, *_, prediction in samples}

    def predict(self, image):
        return self.predictions[image]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run sample items through the sorting cycle.")
    parser.add_argument("--log", help="also write a test log (CSV) for app.kpi_log")
    args = parser.parse_args(argv)

    esp = FakeEsp()
    bridge = EspBridge(esp)
    camera = SampleCamera()
    cycle = Cycle(bridge, camera, SampleClassifier(SAMPLES))
    log = KpiLog(args.log) if args.log else None
    bridge.wait_for("READY")
    bridge.tare()

    for name, true_class, weight_g, metal, prediction in SAMPLES:
        camera.current = name
        esp.drop_item(weight_g, metal)
        result = cycle.run_once(timeout=1.0)
        decision = result["decision"]
        answered = None

        if decision.action == "sort":
            outcome = f"bin {decision.bin} ({decision.cls})"
        elif decision.action == "ask":
            answered = true_class                 # in the real app the user taps a button
            bin_no = cycle.answer(answered)
            outcome = f"asked {' or '.join(decision.options)}, user chose {answered} -> bin {bin_no}"
        else:
            outcome = "hold, not recyclable here"

        if log:
            log.record(result, true_class, answered)
        ai = f"{prediction['class']} {prediction['confidence']:.0%}"
        print(f"{name:27} {weight_g:>4} g  metal={int(metal)}  AI: {ai:13} -> {outcome}  [{decision.reason}]")

    print(f"\nItems sorted into bins: {esp.sorted_bins}")
    if log:
        log.close()
        print(f"Test log written to {args.log}. KPIs: python -m app.kpi_log report {args.log}")


if __name__ == "__main__":
    main()
