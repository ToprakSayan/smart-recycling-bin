"""
Training Script for Smart Recycling Bin Waste Classifier
Istanbul Okan University - Engineering Design Project (P02)

Trains a lightweight MobileNetV3 model on cropped TACO waste images:
- Uses Class-Weighted CrossEntropyLoss to tackle dataset imbalance
- Fine-tunes pretrained ImageNet features for rapid convergence (< 3-5 epochs)
- Validates after each epoch and saves the best model checkpoint
- Evaluates on test set and exports KPI compliance report
"""

import os
import json
import time
import argparse
import torch
import torch.nn as nn
from torch.utils.data import DataLoader
from torchvision import datasets
import numpy as np

try:
    from src.model import (
        create_model,
        CLASSES,
        CLASS_LABELS_TR,
        get_training_transforms,
        get_inference_transforms
    )
    from src.evaluate import calculate_metrics, format_markdown_report
except ImportError:
    from model import (
        create_model,
        CLASSES,
        CLASS_LABELS_TR,
        get_training_transforms,
        get_inference_transforms
    )
    from evaluate import calculate_metrics, format_markdown_report


PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def train_model(
    data_dir: str = os.path.join(PROJECT_ROOT, "data", "processed", "classification_crops"),
    output_model_dir: str = os.path.join(PROJECT_ROOT, "models"),
    epochs: int = 5,
    batch_size: int = 16,
    lr: float = 1e-3,
    device: str = "cpu",
    resume: bool = False
):
    os.makedirs(output_model_dir, exist_ok=True)
    device = torch.device(device)
    print(f"Using device: {device}")

    train_dir = os.path.join(data_dir, "train")
    val_dir = os.path.join(data_dir, "val")
    test_dir = os.path.join(data_dir, "test")

    train_tf = get_training_transforms()
    val_tf = get_inference_transforms()

    # Load datasets
    train_dataset = datasets.ImageFolder(train_dir, transform=train_tf)
    val_dataset = datasets.ImageFolder(val_dir, transform=val_tf) if os.path.exists(val_dir) else None
    test_dataset = datasets.ImageFolder(test_dir, transform=val_tf) if os.path.exists(test_dir) else None

    print(f"Loaded datasets -> Train: {len(train_dataset)} samples | Val: {len(val_dataset) if val_dataset else 0} | Test: {len(test_dataset) if test_dataset else 0}")
    print(f"Class to index mapping: {train_dataset.class_to_idx}")

    # Map dataset class indices to canonical CLASSES order
    dataset_idx_to_canonical = {}
    for folder_name, folder_idx in train_dataset.class_to_idx.items():
        if folder_name in CLASSES:
            dataset_idx_to_canonical[folder_idx] = CLASSES.index(folder_name)
        else:
            dataset_idx_to_canonical[folder_idx] = CLASSES.index("OTHER")

    # Compute class weights for imbalanced distribution
    class_counts = [0] * len(CLASSES)
    for _, target in train_dataset.samples:
        canon_idx = dataset_idx_to_canonical.get(target, 4)
        class_counts[canon_idx] += 1
    
    total_samples = len(train_dataset)
    weights = [total_samples / max(1, count * len(CLASSES)) for count in class_counts]
    class_weights_tensor = torch.tensor(weights, dtype=torch.float32).to(device)
    print(f"Computed Class Weights: {[round(w, 2) for w in weights]}")

    train_loader = DataLoader(train_dataset, batch_size=batch_size, shuffle=True, drop_last=False)
    val_loader = DataLoader(val_dataset, batch_size=batch_size, shuffle=False) if val_dataset else None
    test_loader = DataLoader(test_dataset, batch_size=batch_size, shuffle=False) if test_dataset else None

    best_weights_path = os.path.join(output_model_dir, "smart_bin_classifier.pth")
    if resume:
        if not os.path.isfile(best_weights_path):
            raise FileNotFoundError(f"Cannot resume; checkpoint not found: {best_weights_path}")
        if val_loader is None:
            raise ValueError("A validation split is required when resuming training.")
        initial_weights = torch.load(best_weights_path, map_location=device, weights_only=True)
    else:
        initial_weights = None

    model = create_model(num_classes=len(CLASSES), pretrained=not resume).to(device)
    if initial_weights is not None:
        model.load_state_dict(initial_weights)

    criterion = nn.CrossEntropyLoss(weight=class_weights_tensor)
    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs)

    best_val_acc = 0.0
    if resume:
        model.eval()
        val_correct = 0
        val_total = 0
        with torch.no_grad():
            for images, targets in val_loader:
                images = images.to(device)
                canon_targets = torch.tensor(
                    [dataset_idx_to_canonical[t.item()] for t in targets],
                    dtype=torch.long
                ).to(device)
                predictions = model(images).argmax(dim=1)
                val_correct += (predictions == canon_targets).sum().item()
                val_total += images.size(0)
        best_val_acc = (val_correct / val_total) * 100.0 if val_total else 0.0

    if resume:
        print(f"\n--- Resuming from checkpoint (Val Acc: {best_val_acc:.1f}%) ---")
    else:
        print("\n--- Starting Model Training ---")
    for epoch in range(1, epochs + 1):
        t0 = time.time()
        model.train()
        running_loss = 0.0
        correct = 0
        total = 0

        for images, targets in train_loader:
            images = images.to(device)
            # Re-map target indices to canonical CLASSES
            canon_targets = torch.tensor([dataset_idx_to_canonical[t.item()] for t in targets], dtype=torch.long).to(device)

            optimizer.zero_grad()
            outputs = model(images)
            loss = criterion(outputs, canon_targets)
            loss.backward()
            optimizer.step()

            running_loss += loss.item() * images.size(0)
            preds = outputs.argmax(dim=1)
            correct += (preds == canon_targets).sum().item()
            total += images.size(0)

        scheduler.step()
        epoch_loss = running_loss / total
        epoch_acc = (correct / total) * 100.0

        # Validation
        val_acc = 0.0
        if val_loader:
            model.eval()
            val_correct = 0
            val_total = 0
            with torch.no_grad():
                for images, targets in val_loader:
                    images = images.to(device)
                    canon_targets = torch.tensor([dataset_idx_to_canonical[t.item()] for t in targets], dtype=torch.long).to(device)
                    outputs = model(images)
                    preds = outputs.argmax(dim=1)
                    val_correct += (preds == canon_targets).sum().item()
                    val_total += images.size(0)
            val_acc = (val_correct / val_total) * 100.0 if val_total > 0 else 0.0

        elapsed = time.time() - t0
        print(f"Epoch [{epoch}/{epochs}] ({elapsed:.1f}s) | Train Loss: {epoch_loss:.4f} | Train Acc: {epoch_acc:.1f}% | Val Acc: {val_acc:.1f}%")

        if val_acc > best_val_acc:
            best_val_acc = val_acc
            torch.save(model.state_dict(), best_weights_path)
            print(f"  -> Best model saved to {best_weights_path} (Val Acc: {val_acc:.1f}%)")

    # Final Evaluation on Test Set
    if test_loader:
        print("\n--- Running Final Test Evaluation ---")
        model.load_state_dict(torch.load(best_weights_path, map_location=device, weights_only=True))
        model.eval()
        y_true = []
        y_pred = []
        latencies = []

        with torch.no_grad():
            for images, targets in test_loader:
                images = images.to(device)
                for i in range(images.size(0)):
                    single_img = images[i].unsqueeze(0)
                    t_start = time.perf_counter()
                    output = model(single_img)
                    lat_ms = (time.perf_counter() - t_start) * 1000.0
                    latencies.append(lat_ms)

                    pred_canon = output.argmax(dim=1).item()
                    true_canon = dataset_idx_to_canonical[targets[i].item()]

                    y_true.append(CLASSES[true_canon])
                    y_pred.append(CLASSES[pred_canon])

        metrics = calculate_metrics(y_true, y_pred, latencies)
        report_md = format_markdown_report(metrics)

        # Save reports
        report_file = os.path.join(output_model_dir, "classification_report.md")
        with open(report_file, "w", encoding="utf-8") as rf:
            rf.write(report_md)

        json_file = os.path.join(output_model_dir, "metrics.json")
        with open(json_file, "w", encoding="utf-8") as jf:
            json.dump(metrics, jf, indent=2)

        print("\n" + report_md)
        print(f"\nEvaluation reports saved to:\n  - {report_file}\n  - {json_file}")

    return best_weights_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train the recycling waste classifier.")
    parser.add_argument("--data-dir", default=os.path.join(PROJECT_ROOT, "data", "processed", "classification_crops"))
    parser.add_argument("--output-dir", default=os.path.join(PROJECT_ROOT, "models"))
    parser.add_argument("--epochs", type=int, default=5)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--resume", action="store_true", help="Continue from the current best checkpoint.")
    args = parser.parse_args()
    train_model(
        data_dir=args.data_dir,
        output_model_dir=args.output_dir,
        epochs=args.epochs,
        batch_size=args.batch_size,
        lr=args.lr,
        device=args.device,
        resume=args.resume
    )
