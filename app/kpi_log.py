"""Test log for Week 8: records every test item with its correct class, then reports the KPIs.

During a test, create a KpiLog and call record() after each item. Then:

    python -m app.kpi_log report docs/tests/week8.csv

Targets from the project sheet: sorting accuracy of at least 90%, sorting time under 2 seconds.
"""

import csv
import os
import sys
import time

from app.decision import BINS

FIELDS = ["time", "id", "true_class", "ai_class", "ai_conf", "final_class", "bin", "action",
          "reason", "weight_g", "metal", "total_ms", "photo_ms", "ai_ms", "sort_ms", "error"]

TARGET_ACCURACY = 0.90
TARGET_MS = 2000


class KpiLog:
    def __init__(self, path: str):
        new_file = not os.path.exists(path) or os.path.getsize(path) == 0
        folder = os.path.dirname(path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        self._file = open(path, "a", newline="", encoding="utf-8")
        self._writer = csv.DictWriter(self._file, FIELDS)
        if new_file:
            self._writer.writeheader()

    def record(self, result: dict, true_class: str, answered_class: str | None = None) -> None:
        """result: what Cycle.run_once() returned. answered_class: the user's choice if the bin asked."""
        decision = result.get("decision")
        prediction = result.get("prediction") or {}
        reading = result.get("reading")
        timings = result.get("timings_ms", {})
        if decision is None:
            action, final_class, bin_no, reason = "error", "", "", ""
        elif decision.action == "ask" and answered_class:
            action, final_class, bin_no, reason = "sort", answered_class, BINS[answered_class], "user"
        else:
            action, final_class, bin_no, reason = decision.action, decision.cls or "", decision.bin or "", decision.reason
        self._writer.writerow({
            "time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "id": result.get("id"),
            "true_class": true_class,
            "ai_class": prediction.get("class", ""),
            "ai_conf": prediction.get("confidence", ""),
            "final_class": final_class,
            "bin": bin_no,
            "action": action,
            "reason": reason,
            "weight_g": reading.weight_g if reading else "",
            "metal": int(reading.metal) if reading else "",
            "total_ms": timings.get("total", ""),
            "photo_ms": timings.get("photo", ""),
            "ai_ms": timings.get("ai", ""),
            "sort_ms": timings.get("decision_and_sort", ""),
            "error": result.get("error") or "",
        })
        self._file.flush()

    def close(self) -> None:
        self._file.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def is_correct(row: dict) -> bool:
    """Recyclable items must end in their bin; anything else must be kept out of the bins."""
    if row["true_class"] in BINS:
        return row["action"] == "sort" and row["final_class"] == row["true_class"]
    return row["action"] == "hold"


def summarize(rows: list[dict]) -> dict:
    items = len(rows)
    times = [float(r["total_ms"]) for r in rows if r["total_ms"] not in ("", None)]
    per_class = {}
    for r in rows:
        right, total = per_class.get(r["true_class"], (0, 0))
        per_class[r["true_class"]] = (right + is_correct(r), total + 1)
    return {
        "items": items,
        "sorting_accuracy": sum(map(is_correct, rows)) / items if items else 0.0,
        "ai_accuracy": sum(r["ai_class"] == r["true_class"] for r in rows) / items if items else 0.0,
        "per_class": per_class,
        "avg_ms": sum(times) / len(times) if times else 0.0,
        "max_ms": max(times) if times else 0.0,
        "under_target": sum(t < TARGET_MS for t in times) / len(times) if times else 0.0,
        "asked_user": sum(r["reason"] == "user" or r["action"] == "ask" for r in rows),
        "errors": sum(r["action"] == "error" for r in rows),
    }


def read_rows(path: str) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _mark(ok: bool) -> str:
    return "OK" if ok else "below target"


def report(path: str) -> str:
    s = summarize(read_rows(path))
    mark = _mark
    lines = [
        f"Items tested:       {s['items']}",
        f"Sorting accuracy:   {s['sorting_accuracy']:.0%}  (target {TARGET_ACCURACY:.0%}, {mark(s['sorting_accuracy'] >= TARGET_ACCURACY)})",
        f"AI alone:           {s['ai_accuracy']:.0%}  (before the weight and metal checks)",
        f"Average time:       {s['avg_ms']:.0f} ms  (max {s['max_ms']:.0f} ms)",
        f"Under 2 seconds:    {s['under_target']:.0%}  ({mark(s['under_target'] == 1.0)})",
        f"Asked the user:     {s['asked_user']}",
        f"Errors:             {s['errors']}",
        "Per class:",
    ]
    for cls, (right, total) in sorted(s["per_class"].items()):
        lines.append(f"  {cls:8} {right}/{total}")
    lines.append("Times are measured on the laptop, from the photo to the end of sorting.")
    return "\n".join(lines)


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "report":
        print("usage: python -m app.kpi_log report <file.csv>")
        sys.exit(1)
    print(report(sys.argv[2]))
