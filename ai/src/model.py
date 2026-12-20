"""
Waste Classification Neural Network Architecture for Smart Recycling Bin
Istanbul Okan University - Engineering Design Project (P02)

Transfer-learning classifier. v2 uses ConvNeXt-Tiny (accuracy); v1 used MobileNetV3-Small (speed).
Both checkpoint formats load through WasteClassifier.
- Classifies items into the 4 target bins (PAPER, PLASTIC, GLASS, METAL) + OTHER
- Computes softmax probabilities, class predictions, and response times
"""

import os
import time
import torch
import torch.nn as nn
from torchvision import models, transforms
from PIL import Image
from typing import Dict, Tuple, Optional, List


CLASSES = ["PAPER", "PLASTIC", "GLASS", "METAL", "OTHER"]
CLASS_LABELS_TR = {
    "PAPER": "Kağıt",
    "PLASTIC": "Plastik",
    "GLASS": "Cam",
    "METAL": "Metal",
    "OTHER": "Diğer"
}

BIN_COLORS = {
    "PAPER": (30, 136, 229),     # Blue (BGR: 229, 136, 30)
    "PLASTIC": (251, 192, 45),   # Yellow
    "GLASS": (67, 160, 71),      # Green
    "METAL": (117, 117, 117),    # Gray
    "OTHER": (211, 47, 47)       # Red
}


def get_inference_transforms(img_size: int = 224):
    """Standard ImageNet evaluation transforms (resize to 256/224 of the crop, center crop)."""
    return transforms.Compose([
        transforms.Resize(round(img_size * 256 / 224)),
        transforms.CenterCrop(img_size),
        transforms.ToTensor(),
        transforms.Normalize(
            mean=[0.485, 0.456, 0.406],
            std=[0.229, 0.224, 0.225]
        )
    ])


def get_training_transforms():
    """Data augmentation transforms for training."""
    return transforms.Compose([
        transforms.RandomResizedCrop(224, scale=(0.7, 1.0)),
        transforms.RandomHorizontalFlip(),
        transforms.RandomRotation(15),
        transforms.ColorJitter(brightness=0.2, contrast=0.2),
        transforms.ToTensor(),
        transforms.Normalize(
            mean=[0.485, 0.456, 0.406],
            std=[0.229, 0.224, 0.225]
        )
    ])


def create_model(num_classes: int = len(CLASSES), pretrained: bool = True,
                 arch: str = "mobilenet_v3_small") -> nn.Module:
    """
    Builds the classifier network with a head for the 5 recycling classes.

    arch="convnext_tiny": v2 model (higher accuracy, ~28M parameters).
    arch="mobilenet_v3_small": original lightweight v1 model.
    """
    if arch == "convnext_tiny":
        weights = models.ConvNeXt_Tiny_Weights.DEFAULT if pretrained else None
        model = models.convnext_tiny(weights=weights)
        in_features = model.classifier[2].in_features
        model.classifier[2] = nn.Linear(in_features, num_classes)
        return model

    if arch != "mobilenet_v3_small":
        raise ValueError(f"Unknown architecture: {arch}")
    weights = models.MobileNet_V3_Small_Weights.DEFAULT if pretrained else None
    model = models.mobilenet_v3_small(weights=weights)

    # Replace classifier head for 5 recycling classes
    in_features = model.classifier[0].in_features
    model.classifier = nn.Sequential(
        nn.Linear(in_features, 1024),
        nn.Hardswish(),
        nn.Dropout(p=0.3),
        nn.Linear(1024, num_classes)
    )
    return model


def load_checkpoint(path: str, device="cpu"):
    """
    Returns (arch, img_size, state_dict). Supports the v2 format
    {"arch", "img_size", "state_dict", ...} and the v1 format (a bare MobileNetV3 state_dict).
    """
    ckpt = torch.load(path, map_location=device, weights_only=True)
    if isinstance(ckpt, dict) and "state_dict" in ckpt and "arch" in ckpt:
        # Deploy checkpoints may be stored in float16 to keep the file small.
        state_dict = {k: v.float() if v.is_floating_point() else v for k, v in ckpt["state_dict"].items()}
        return ckpt["arch"], int(ckpt.get("img_size", 224)), state_dict
    return "mobilenet_v3_small", 224, ckpt


class WasteClassifier:
    """
    Inference and prediction wrapper for the Smart Recycling Bin.
    """
    def __init__(self, model_path: Optional[str] = None, device: str = "cpu"):
        self.device = torch.device(device)
        checkpoint_path = (
            model_path
            if model_path is not None and os.path.isfile(model_path)
            else None
        )
        arch, img_size, state_dict = "mobilenet_v3_small", 224, None
        if checkpoint_path is not None:
            arch, img_size, state_dict = load_checkpoint(checkpoint_path, self.device)
        self.arch = arch
        self.model = create_model(
            num_classes=len(CLASSES),
            pretrained=checkpoint_path is None,
            arch=arch
        )

        if state_dict is not None:
            self.model.load_state_dict(state_dict)
            print(f"Loaded trained weights ({arch}) from: {checkpoint_path}")

        self.model.to(self.device)
        self.model.eval()
        self.transform = get_inference_transforms(img_size)

    @torch.no_grad()
    def predict(self, image_input) -> Dict:
        """
        Runs waste classification on a PIL Image, file path, or OpenCV numpy array.
        Returns prediction details including target bin, confidence %, and latency (ms).
        """
        start_time = time.perf_counter()

        # Handle different image input types
        if isinstance(image_input, str):
            image = Image.open(image_input).convert("RGB")
        elif hasattr(image_input, "convert"):
            image = image_input.convert("RGB")
        else:
            # OpenCV numpy image BGR -> RGB PIL
            image = Image.fromarray(image_input[:, :, ::-1])

        tensor = self.transform(image).unsqueeze(0).to(self.device)

        output = self.model(tensor)
        probabilities = torch.softmax(output, dim=1)[0]
        conf, pred_idx = torch.max(probabilities, dim=0)

        latency_ms = (time.perf_counter() - start_time) * 1000.0

        predicted_class = CLASSES[pred_idx.item()]
        confidence = conf.item()

        all_probs = {
            CLASSES[i]: round(probabilities[i].item() * 100, 1)
            for i in range(len(CLASSES))
        }

        return {
            "predicted_bin": predicted_class,
            "label_tr": CLASS_LABELS_TR[predicted_class],
            "confidence": round(confidence, 4),
            "confidence_pct": round(confidence * 100, 1),
            "latency_ms": round(latency_ms, 2),
            "all_probabilities": all_probs,
            "meets_kpi": latency_ms < 2000.0  # Sorting Response Time <= 2 seconds
        }
