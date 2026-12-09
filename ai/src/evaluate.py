"""
Evaluation and Metrics Generator for Smart Recycling Bin Project
Istanbul Okan University - Engineering Design Project (P02)

Computes the Key Performance Indicators (KPIs) specified in the project specification:
1. Classification Accuracy (Target: >= 90%)
2. Sorting Response Time (Target: <= 2.0 seconds)
3. Waste Separation Rate (Target: >= 80%)
4. Per-Class Precision, Recall, and F1-Score
5. Confusion Matrix calculation and visual export
"""

import os
import json
import time
from typing import Dict, List
import numpy as np

try:
    from src.model import CLASSES, CLASS_LABELS_TR
except ImportError:
    from model import CLASSES, CLASS_LABELS_TR


def calculate_metrics(y_true: List[str], y_pred: List[str], latencies_ms: List[float]) -> Dict:
    """
    Computes precision, recall, F1, accuracy, and confusion matrix.
    """
    class_to_idx = {c: i for i, c in enumerate(CLASSES)}
    n_classes = len(CLASSES)
    cm = np.zeros((n_classes, n_classes), dtype=int)

    for true_label, pred_label in zip(y_true, y_pred):
        if true_label in class_to_idx and pred_label in class_to_idx:
            cm[class_to_idx[true_label]][class_to_idx[pred_label]] += 1

    total_samples = len(y_true)
    correct = sum(cm[i][i] for i in range(n_classes))
    overall_accuracy = (correct / total_samples * 100.0) if total_samples > 0 else 0.0

    per_class_metrics = {}
    for i, cname in enumerate(CLASSES):
        tp = cm[i][i]
        fp = sum(cm[j][i] for j in range(n_classes)) - tp
        fn = sum(cm[i][j] for j in range(n_classes)) - tp

        prec = (tp / (tp + fp) * 100.0) if (tp + fp) > 0 else 0.0
        rec = (tp / (tp + fn) * 100.0) if (tp + fn) > 0 else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0

        per_class_metrics[cname] = {
            "label_tr": CLASS_LABELS_TR[cname],
            "support": int(sum(cm[i])),
            "precision": round(prec, 2),
            "recall": round(rec, 2),
            "f1_score": round(f1, 2)
        }

    # Recyclable separation rate (PAPER + PLASTIC + GLASS + METAL correctly separated)
    recyclable_classes = ["PAPER", "PLASTIC", "GLASS", "METAL"]
    rec_indices = [class_to_idx[c] for c in recyclable_classes]
    rec_correct = sum(cm[i][i] for i in rec_indices)
    rec_total = sum(sum(cm[i]) for i in rec_indices)
    separation_rate = (rec_correct / rec_total * 100.0) if rec_total > 0 else 0.0

    avg_latency = float(np.mean(latencies_ms)) if latencies_ms else 0.0
    p95_latency = float(np.percentile(latencies_ms, 95)) if latencies_ms else 0.0

    report = {
        "kpi_status": {
            "classification_accuracy": {
                "achieved": round(float(overall_accuracy), 2),
                "target": ">= 90.0%",
                "passed": bool(overall_accuracy >= 90.0)
            },
            "sorting_response_time_ms": {
                "achieved_avg": round(float(avg_latency), 2),
                "achieved_p95": round(float(p95_latency), 2),
                "target": "<= 2000 ms",
                "passed": bool(avg_latency <= 2000.0)
            },
            "waste_separation_rate": {
                "achieved": round(float(separation_rate), 2),
                "target": ">= 80.0%",
                "passed": bool(separation_rate >= 80.0)
            }
        },
        "overall_accuracy_pct": round(float(overall_accuracy), 2),
        "total_test_samples": total_samples,
        "per_class": per_class_metrics,
        "confusion_matrix": cm.tolist(),
        "classes": CLASSES
    }
    return report


def format_markdown_report(metrics: Dict) -> str:
    """Formats metrics as a professional markdown report."""
    kpi = metrics["kpi_status"]
    md = []
    md.append("# Istanbul Okan University - Smart Recycling Bin (P02)")
    md.append("## Image Processing & AI Classification Performance Report\n")

    md.append("### 1. Key Performance Indicators (KPIs)")
    md.append("| Metric | Target | Achieved | Status |")
    md.append("| :--- | :--- | :--- | :--- |")
    
    acc = kpi["classification_accuracy"]
    acc_status = "[PASS]" if acc["passed"] else "[IN PROGRESS]"
    md.append(f"| Classification Accuracy | {acc['target']} | **{acc['achieved']}%** | {acc_status} |")

    lat = kpi["sorting_response_time_ms"]
    lat_status = "[PASS]" if lat["passed"] else "[IN PROGRESS]"
    md.append(f"| Sorting Response Time | {lat['target']} | **{lat['achieved_avg']} ms** | {lat_status} |")

    sep = kpi["waste_separation_rate"]
    sep_status = "[PASS]" if sep["passed"] else "[IN PROGRESS]"
    md.append(f"| Waste Separation Rate | {sep['target']} | **{sep['achieved']}%** | {sep_status} |\n")

    md.append("### 2. Per-Class Classification Breakdown")
    md.append("| Compartment | Turkish Label | Support | Precision | Recall | F1-Score |")
    md.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
    for cname, stats in metrics["per_class"].items():
        md.append(f"| **{cname}** | {stats['label_tr']} | {stats['support']} | {stats['precision']}% | {stats['recall']}% | {stats['f1_score']}% |")
    
    md.append("\n### 3. Confusion Matrix")
    cm = np.array(metrics["confusion_matrix"])
    header = "| True \\ Pred | " + " | ".join(metrics["classes"]) + " |"
    sep_line = "| :--- | " + " | ".join([":---:"] * len(metrics["classes"])) + " |"
    md.append(header)
    md.append(sep_line)
    for i, cname in enumerate(metrics["classes"]):
        row_vals = " | ".join(str(cm[i][j]) for j in range(len(metrics["classes"])))
        md.append(f"| **{cname}** | {row_vals} |")

    return "\n".join(md)
