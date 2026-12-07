"""Sensor fusion: combine the AI prediction with the weight and the metal sensor.

Rules from docs/protocol.md (section 2). The first matching rule wins:

1. metal sensor = 1                 -> metal
2. AI says glass, weight < 30 g     -> plastic (a glass bottle is over 150 g)
3. AI says plastic, weight > 150 g  -> ask the user: plastic or glass
4. confidence < 0.60                -> ask the user: the top two bin classes
                                       (hold if the model gave no bin class at all)
5. AI says other                    -> hold, the user takes it back
6. otherwise                        -> the AI's class
"""

from dataclasses import dataclass, field

BINS = {"paper": 1, "plastic": 2, "glass": 3, "metal": 4}

# first estimates, tuned with the week 8 tests
LIGHT_GLASS_G = 30
HEAVY_PLASTIC_G = 150
MIN_CONFIDENCE = 0.60


@dataclass
class Decision:
    action: str                 # "sort", "ask" or "hold"
    cls: str | None = None      # final class when action is "sort"
    bin: int | None = None
    reason: str = "model"       # model, metal_sensor, weight, low_confidence
    options: list[str] = field(default_factory=list)   # choices when action is "ask"


def decide(prediction: dict, weight_g: int, metal: bool) -> Decision:
    """prediction: {"class": "plastic", "confidence": 0.82, "scores": {...}} from the AI model."""
    cls = prediction["class"]
    confidence = prediction["confidence"]

    if metal:
        return _sort("metal", "metal_sensor")
    if cls == "glass" and weight_g < LIGHT_GLASS_G:
        return _sort("plastic", "weight")
    if cls == "plastic" and weight_g > HEAVY_PLASTIC_G:
        return Decision("ask", reason="weight", options=["plastic", "glass"])
    if confidence < MIN_CONFIDENCE:
        options = _top_two(prediction)
        if not options:     # no bin class among the scores, nothing sensible to offer
            return Decision("hold", cls=cls, reason="low_confidence")
        return Decision("ask", reason="low_confidence", options=options)
    if cls not in BINS:
        return Decision("hold", cls=cls)
    return _sort(cls, "model")


def _sort(cls: str, reason: str) -> Decision:
    return Decision("sort", cls=cls, bin=BINS[cls], reason=reason)


def _top_two(prediction: dict) -> list[str]:
    scores = prediction.get("scores") or {prediction["class"]: prediction["confidence"]}
    ranked = sorted((c for c in scores if c in BINS), key=scores.get, reverse=True)
    if len(ranked) == 1:    # only one bin class has a score: offer it and the next bin
        ranked.append(next(c for c in BINS if c != ranked[0]))
    return ranked[:2]
