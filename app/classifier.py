"""Waste classifier adapter used by the main application."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image


REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
MODEL_PATH = REPOSITORY_ROOT / "ai" / "models" / "smart_bin_classifier.pth"
AI_SRC = REPOSITORY_ROOT / "ai"

if str(AI_SRC) not in sys.path:
    sys.path.insert(0, str(AI_SRC))

from src.model import CLASSES, WasteClassifier  # noqa: E402  (needs the sys.path line above)


def _to_pil(image):
    if isinstance(image, Image.Image):
        return image.convert("RGB")
    if isinstance(image, (str, os.PathLike)):
        return Image.open(image).convert("RGB")
    if isinstance(image, np.ndarray):
        if image.ndim != 3 or image.shape[2] not in (3, 4):
            raise ValueError("image array must have shape (height, width, 3 or 4)")
        if image.shape[2] == 4:
            image = image[:, :, :3]
        return Image.fromarray(image[:, :, ::-1].copy()).convert("RGB")
    raise TypeError("Unsupported image input type")


class Classifier:
    """Loads the trained MobileNetV3 model and returns the app protocol shape."""

    def __init__(
        self,
        model_path: str | os.PathLike | None = None,
        device: str = "cpu",
    ):
        path = Path(model_path) if model_path is not None else MODEL_PATH
        if not path.is_file():
            raise FileNotFoundError(
                f"AI model weights not found: {path}. "
                "Copy smart_bin_classifier.pth into ai/models/."
            )

        self.device = device
        self.classifier = WasteClassifier(model_path=str(path), device=device)

    def predict(self, image) -> dict:
        pil_image = _to_pil(image)
        prediction = self.classifier.predict(pil_image)

        scores = {
            name.lower(): round(float(prediction["all_probabilities"][name]) / 100.0, 4)
            for name in CLASSES
        }
        return {
            "class": prediction["predicted_bin"].lower(),
            "confidence": round(float(prediction["confidence"]), 4),
            "scores": scores,
        }
