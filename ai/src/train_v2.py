"""
Train the v2 waste classifier (ConvNeXt-Tiny, torchvision) on data/processed/v2_dataset.

- ImageNet-pretrained ConvNeXt-Tiny, new 5-class head
- Mixed precision on CUDA, AdamW, warmup + cosine schedule, label smoothing
- Best checkpoint chosen on the validation split; the test split is used once at the end
- Saves models/smart_bin_classifier.pth as a dict:
  {"arch": "convnext_tiny", "classes": [...], "img_size": 224, "state_dict": {...}}
"""

import argparse
import json
import math
import os
import time

import torch
import torch.nn as nn
from torch.utils.data import DataLoader
from torchvision import datasets, transforms

try:
    from src.model import CLASSES, create_model, get_inference_transforms
    from src.evaluate import calculate_metrics, format_markdown_report
except ImportError:
    from model import CLASSES, create_model, get_inference_transforms
    from evaluate import calculate_metrics, format_markdown_report

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
MEAN, STD = [0.485, 0.456, 0.406], [0.229, 0.224, 0.225]


def train_transforms(size):
    return transforms.Compose([
        transforms.RandomResizedCrop(size, scale=(0.45, 1.0)),
        transforms.RandomHorizontalFlip(),
        transforms.RandomVerticalFlip(p=0.2),
        transforms.RandomRotation(20),
        transforms.TrivialAugmentWide(),
        transforms.ToTensor(),
        transforms.Normalize(MEAN, STD),
        transforms.RandomErasing(p=0.2),
    ])


def check_classes(ds):
    assert ds.classes == sorted(CLASSES), ds.classes
    # ImageFolder sorts folders alphabetically; map to canonical CLASSES order.
    return torch.tensor([CLASSES.index(c) for c in ds.classes])


@torch.no_grad()
def predict(model, loader, remap, device, tta=False):
    model.eval()
    y_true, y_pred = [], []
    for x, y in loader:
        x = x.to(device, non_blocking=True)
        with torch.autocast(device_type=device.type, dtype=torch.float16, enabled=device.type == "cuda"):
            logits = model(x).float().softmax(1)
            if tta:
                logits = logits + model(torch.flip(x, dims=[3])).float().softmax(1)
        y_pred.extend(logits.argmax(1).cpu().tolist())
        y_true.extend(remap[y].tolist())
    return y_true, y_pred


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=os.path.join(PROJECT_ROOT, "data", "processed", "v2_dataset"))
    ap.add_argument("--output-dir", default=os.path.join(PROJECT_ROOT, "models"))
    ap.add_argument("--arch", default="convnext_tiny")
    ap.add_argument("--epochs", type=int, default=15)
    ap.add_argument("--batch-size", type=int, default=32)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--img-size", type=int, default=224)
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print("device:", device, torch.cuda.get_device_name(0) if device.type == "cuda" else "")
    torch.backends.cudnn.benchmark = True

    eval_tf = get_inference_transforms(args.img_size)
    train_ds = datasets.ImageFolder(os.path.join(args.data_dir, "train"), train_transforms(args.img_size))
    val_ds = datasets.ImageFolder(os.path.join(args.data_dir, "val"), eval_tf)
    test_ds = datasets.ImageFolder(os.path.join(args.data_dir, "test"), eval_tf)
    remap = check_classes(train_ds)
    check_classes(val_ds), check_classes(test_ds)
    print(f"train {len(train_ds)} | val {len(val_ds)} | test {len(test_ds)}")

    counts = torch.bincount(remap[torch.tensor(train_ds.targets)], minlength=len(CLASSES)).float()
    class_w = (counts.sum() / (len(CLASSES) * counts)).to(device)
    print("train counts:", dict(zip(CLASSES, counts.int().tolist())), "weights:", [round(w, 2) for w in class_w.tolist()])

    kw = dict(num_workers=args.workers, pin_memory=True, persistent_workers=True)
    train_dl = DataLoader(train_ds, args.batch_size, shuffle=True, drop_last=True, **kw)
    val_dl = DataLoader(val_ds, 64, **kw)
    test_dl = DataLoader(test_ds, 64, **kw)

    model = create_model(arch=args.arch, pretrained=True).to(device).to(memory_format=torch.channels_last)
    criterion = nn.CrossEntropyLoss(weight=class_w, label_smoothing=0.1)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=0.05)
    steps = args.epochs * len(train_dl)
    warmup = len(train_dl)
    sched = torch.optim.lr_scheduler.LambdaLR(
        optimizer, lambda s: (s + 1) / warmup if s < warmup else 0.5 * (1 + math.cos(math.pi * (s - warmup) / (steps - warmup))))
    scaler = torch.amp.GradScaler(enabled=device.type == "cuda")

    os.makedirs(args.output_dir, exist_ok=True)
    best_path = os.path.join(args.output_dir, "smart_bin_classifier.pth")
    best_acc, history = 0.0, []
    for epoch in range(1, args.epochs + 1):
        t0 = time.time()
        model.train()
        tot_loss, correct, seen = 0.0, 0, 0
        for x, y in train_dl:
            x = x.to(device, non_blocking=True).to(memory_format=torch.channels_last)
            y = remap[y].to(device, non_blocking=True)
            with torch.autocast(device_type=device.type, dtype=torch.float16, enabled=device.type == "cuda"):
                out = model(x)
                loss = criterion(out, y)
            optimizer.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.unscale_(optimizer)
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(optimizer)
            scaler.update()
            sched.step()
            tot_loss += loss.item() * x.size(0)
            correct += (out.argmax(1) == y).sum().item()
            seen += x.size(0)
        yt, yp = predict(model, val_dl, remap, device)
        val_acc = 100.0 * sum(a == b for a, b in zip(yt, yp)) / len(yt)
        history.append(dict(epoch=epoch, loss=tot_loss / seen, train_acc=100.0 * correct / seen, val_acc=val_acc))
        print(f"Epoch {epoch}/{args.epochs} ({time.time() - t0:.0f}s) loss {tot_loss / seen:.4f} "
              f"train {100.0 * correct / seen:.2f}% val {val_acc:.2f}%", flush=True)
        if val_acc > best_acc:
            best_acc = val_acc
            torch.save({"arch": args.arch, "classes": CLASSES, "img_size": args.img_size,
                        "val_acc": val_acc, "epoch": epoch, "state_dict": model.state_dict()}, best_path)
            print(f"  -> saved best (val {val_acc:.2f}%)", flush=True)

    # Final, single test evaluation with the best validation checkpoint.
    ckpt = torch.load(best_path, map_location=device)
    model.load_state_dict(ckpt["state_dict"])
    yt, yp = predict(model, test_dl, remap, device)

    # Single-image CPU latency, as it will run in the app.
    cpu_model = create_model(arch=args.arch, pretrained=False)
    cpu_model.load_state_dict(ckpt["state_dict"])
    cpu_model.eval()
    lat = []
    with torch.no_grad():
        x = torch.randn(1, 3, args.img_size, args.img_size)
        for i in range(25):
            t = time.perf_counter()
            cpu_model(x)
            if i >= 5:
                lat.append((time.perf_counter() - t) * 1000)

    metrics = calculate_metrics([CLASSES[i] for i in yt], [CLASSES[i] for i in yp], lat)
    metrics["model"] = {"arch": args.arch, "img_size": args.img_size, "best_epoch": ckpt["epoch"],
                        "best_val_acc": round(ckpt["val_acc"], 2), "train_size": len(train_ds),
                        "val_size": len(val_ds), "test_size": len(test_ds), "history": history,
                        "latency_note": "single image, CPU, model forward only"}

    # Per-source test accuracy (from the file name prefix written by build_dataset_v2.py).
    per_src = {}
    for (path, _), t, p in zip(test_ds.samples, yt, yp):
        src = os.path.basename(path).split("__")[0]
        c, n = per_src.get(src, (0, 0))
        per_src[src] = (c + (t == p), n + 1)
    metrics["per_source_accuracy"] = {s: {"accuracy": round(100.0 * c / n, 2), "support": n} for s, (c, n) in per_src.items()}

    with open(os.path.join(args.output_dir, "metrics.json"), "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)
    report = format_markdown_report(metrics)
    report += "\n\n### Per-source test accuracy\n| Source | Support | Accuracy |\n| :--- | :---: | :---: |\n"
    for s, v in sorted(metrics["per_source_accuracy"].items()):
        report += f"| {s} | {v['support']} | {v['accuracy']}% |\n"
    report += (f"\n\nModel: {args.arch} @ {args.img_size}px, best epoch {ckpt['epoch']} "
               f"(val {ckpt['val_acc']:.2f}%). Train {len(train_ds)} / val {len(val_ds)} / test {len(test_ds)} images.\n")
    with open(os.path.join(args.output_dir, "classification_report.md"), "w", encoding="utf-8") as f:
        f.write(report)
    print(report)


if __name__ == "__main__":
    main()
