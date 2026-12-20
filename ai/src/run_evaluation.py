"""
Runs Evaluation on the Test Set using the trained MobileNetV3 weights.
"""

import os
import json
import time
import argparse
import torch
from torch.utils.data import DataLoader
from torchvision import datasets

import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

from src.model import create_model, CLASSES, get_inference_transforms, load_checkpoint
from src.evaluate import calculate_metrics, format_markdown_report


PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))


def evaluate_trained_model(
    model_path: str = os.path.join(PROJECT_ROOT, "models", "smart_bin_classifier.pth"),
    test_dir: str = os.path.join(PROJECT_ROOT, "data", "processed", "v2_dataset", "test"),
    output_dir: str = os.path.join(PROJECT_ROOT, "models")
):
    device = torch.device("cpu")
    arch, img_size, state_dict = load_checkpoint(model_path, device)
    model = create_model(num_classes=len(CLASSES), pretrained=False, arch=arch)
    model.load_state_dict(state_dict)
    model.to(device)
    model.eval()

    val_tf = get_inference_transforms(img_size)
    test_dataset = datasets.ImageFolder(test_dir, transform=val_tf)

    dataset_idx_to_canonical = {}
    for folder_name, folder_idx in test_dataset.class_to_idx.items():
        if folder_name in CLASSES:
            dataset_idx_to_canonical[folder_idx] = CLASSES.index(folder_name)
        else:
            dataset_idx_to_canonical[folder_idx] = CLASSES.index("OTHER")

    y_true = []
    y_pred = []
    latencies = []

    print(f"Evaluating {len(test_dataset)} test samples...")
    with torch.no_grad():
        for i in range(len(test_dataset)):
            img_tensor, target = test_dataset[i]
            img_tensor = img_tensor.unsqueeze(0).to(device)
            t_start = time.perf_counter()
            output = model(img_tensor)
            lat_ms = (time.perf_counter() - t_start) * 1000.0
            latencies.append(lat_ms)

            pred_canon = output.argmax(dim=1).item()
            true_canon = dataset_idx_to_canonical[target]

            y_true.append(CLASSES[true_canon])
            y_pred.append(CLASSES[pred_canon])

    metrics = calculate_metrics(y_true, y_pred, latencies)
    report_md = format_markdown_report(metrics)

    report_file = os.path.join(output_dir, "classification_report.md")
    with open(report_file, "w", encoding="utf-8") as rf:
        rf.write(report_md)

    json_file = os.path.join(output_dir, "metrics.json")
    with open(json_file, "w", encoding="utf-8") as jf:
        json.dump(metrics, jf, indent=2)

    print("\n" + report_md)
    print(f"\nSaved evaluation reports to:\n  - {report_file}\n  - {json_file}")
    return metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Evaluate the trained recycling classifier.")
    parser.add_argument("--model", default=os.path.join(PROJECT_ROOT, "models", "smart_bin_classifier.pth"))
    parser.add_argument("--test_dir", default=os.path.join(PROJECT_ROOT, "data", "processed", "v2_dataset", "test"))
    parser.add_argument("--output_dir", default=os.path.join(PROJECT_ROOT, "models"))
    args = parser.parse_args()
    evaluate_trained_model(args.model, args.test_dir, args.output_dir)
