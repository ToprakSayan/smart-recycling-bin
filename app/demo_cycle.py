"""End to end demo without hardware: the fake ESP32 plus sample AI predictions.

Run from the repository root:

    python -m app.demo_cycle
"""

from app.decision import decide
from app.esp_bridge import EspBridge
from app.fake_esp import FakeEsp

# (item, weight in grams, metal sensor, what the AI model might say)
SAMPLES = [
    ("Plastic bottle", 25, False,
     {"class": "plastic", "confidence": 0.82, "scores": {"plastic": 0.82, "glass": 0.12, "paper": 0.04, "metal": 0.02}}),
    ("Painted drink can", 15, True,
     {"class": "plastic", "confidence": 0.55, "scores": {"plastic": 0.55, "metal": 0.40, "glass": 0.03, "paper": 0.02}}),
    ("Glass jar", 210, False,
     {"class": "glass", "confidence": 0.91, "scores": {"glass": 0.91, "plastic": 0.07, "metal": 0.01, "paper": 0.01}}),
    ("Clear bottle seen as glass", 22, False,
     {"class": "glass", "confidence": 0.70, "scores": {"glass": 0.70, "plastic": 0.28, "metal": 0.01, "paper": 0.01}}),
    ("Crumpled paper", 8, False,
     {"class": "paper", "confidence": 0.48, "scores": {"paper": 0.48, "plastic": 0.37, "glass": 0.10, "metal": 0.05}}),
    ("Food wrapper", 5, False,
     {"class": "other", "confidence": 0.88, "scores": {"other": 0.88, "plastic": 0.08, "paper": 0.04}}),
]


def main():
    esp = FakeEsp()
    bridge = EspBridge(esp)
    bridge.wait_for("READY")
    bridge.tare()

    for name, weight_g, metal, prediction in SAMPLES:
        esp.drop_item(weight_g, metal)
        reading = bridge.wait_item(timeout=1.0)
        decision = decide(prediction, reading.weight_g, reading.metal)

        if decision.action == "sort":
            bridge.sort(decision.bin)
            result = f"bin {decision.bin} ({decision.cls})"
        elif decision.action == "ask":
            bridge.hold()
            result = "ask the user: " + " or ".join(decision.options)
        else:
            bridge.hold()
            result = "hold, not recyclable here"

        ai = f"{prediction['class']} {prediction['confidence']:.0%}"
        print(f"{name:27} {reading.weight_g:>4} g  metal={int(reading.metal)}  AI: {ai:13} -> {result}  [{decision.reason}]")

    print(f"\nItems sorted into bins: {esp.sorted_bins}")


if __name__ == "__main__":
    main()
