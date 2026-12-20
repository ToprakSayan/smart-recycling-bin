"""
Export the trained v2 checkpoint for the app and check it end to end.

1. Writes a float16 copy (about half the size, under GitHub's 100 MB file limit):
   models/deploy/smart_bin_classifier.pth
2. Runs the whole test split through WasteClassifier on the CPU (the exact code
   path app/classifier.py uses) and reports accuracy and per-image latency.
"""

import argparse
import json
import os
import sys
import time

import torch

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, PROJECT_ROOT)
from src.model import CLASSES, WasteClassifier  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkpoint", default=os.path.join(PROJECT_ROOT, "models", "smart_bin_classifier.pth"))
    ap.add_argument("--out", default=os.path.join(PROJECT_ROOT, "models", "deploy", "smart_bin_classifier.pth"))
    ap.add_argument("--test-dir", default=os.path.join(PROJECT_ROOT, "data", "processed", "v2_dataset", "test"))
    args = ap.parse_args()

    ckpt = torch.load(args.checkpoint, map_location="cpu", weights_only=True)
    ckpt["state_dict"] = {k: v.half() if v.is_floating_point() else v for k, v in ckpt["state_dict"].items()}
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    torch.save(ckpt, args.out)
    print(f"saved {args.out} ({os.path.getsize(args.out) / 1e6:.1f} MB)")

    torch.set_num_threads(max(1, os.cpu_count() // 2))
    clf = WasteClassifier(model_path=args.out, device="cpu")
    correct, total, lat = 0, 0, []
    cm = [[0] * len(CLASSES) for _ in CLASSES]
    for true_cls in CLASSES:
        folder = os.path.join(args.test_dir, true_cls)
        for name in sorted(os.listdir(folder)):
            t = time.perf_counter()
            pred = clf.predict(os.path.join(folder, name))["predicted_bin"]
            lat.append((time.perf_counter() - t) * 1000)
            cm[CLASSES.index(true_cls)][CLASSES.index(pred)] += 1
            correct += pred == true_cls
            total += 1
    lat.sort()
    result = {"accuracy_pct": round(100.0 * correct / total, 2), "test_images": total,
              "latency_ms_avg": round(sum(lat) / len(lat), 1), "latency_ms_p95": round(lat[int(0.95 * len(lat))], 1),
              "confusion_matrix": cm, "classes": CLASSES,
              "note": "float16 deploy weights, WasteClassifier on CPU, full predict() incl. image loading"}
    print(json.dumps(result, indent=1))
    with open(os.path.join(os.path.dirname(args.out), "deploy_check.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, indent=1)


if __name__ == "__main__":
    main()
