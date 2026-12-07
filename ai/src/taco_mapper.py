"""
TACO Dataset Category Mapper for Smart Recycling Bin Project
Istanbul Okan University - Engineering Design Course Project (P02)

Maps the 60 fine-grained categories of the TACO dataset to the 4 main smart recycling bins:
1. PAPER   (Kağıt - Mavi Kutu)
2. PLASTIC (Plastik - Sarı Kutu)
3. GLASS   (Cam - Yeşil Kutu)
4. METAL   (Metal - Gri Kutu)
5. OTHER   (Geri Dönüştürülemeyen / Ayrıştırılamayan)
"""

import os
import json
from typing import Dict, List, Tuple
from collections import Counter

# Canonical bin categories matching the smart bin hardware compartments
RECYCLING_BINS = {
    0: {"name": "PAPER", "label_tr": "Kağıt", "color_hex": "#1E88E5", "servo_channel": 1},
    1: {"name": "PLASTIC", "label_tr": "Plastik", "color_hex": "#FBC02D", "servo_channel": 2},
    2: {"name": "GLASS", "label_tr": "Cam", "color_hex": "#43A047", "servo_channel": 3},
    3: {"name": "METAL", "label_tr": "Metal", "color_hex": "#757575", "servo_channel": 4},
    4: {"name": "OTHER", "label_tr": "Diğer / Geri Dönüştürülemeyen", "color_hex": "#D32F2F", "servo_channel": 0}
}

# Detailed mapping from TACO category names to target bin names
TACO_NAME_TO_BIN = {
    # --- PAPER (Carton, Paper, Cardboard) ---
    "Normal paper": "PAPER",
    "Magazine paper": "PAPER",
    "Tissues": "PAPER",
    "Wrapping paper": "PAPER",
    "Paper bag": "PAPER",
    "Plastified paper bag": "PAPER",
    "Paper cup": "PAPER",
    "Paper straw": "PAPER",
    "Toilet tube": "PAPER",
    "Other carton": "PAPER",
    "Egg carton": "PAPER",
    "Drink carton": "PAPER",
    "Corrugated carton": "PAPER",
    "Meal carton": "PAPER",
    "Pizza box": "PAPER",

    # --- PLASTIC ---
    "Clear plastic bottle": "PLASTIC",
    "Other plastic bottle": "PLASTIC",
    "Plastic bottle cap": "PLASTIC",
    "Disposable plastic cup": "PLASTIC",
    "Foam cup": "PLASTIC",
    "Other plastic cup": "PLASTIC",
    "Plastic lid": "PLASTIC",
    "Other plastic": "PLASTIC",
    "Plastic film": "PLASTIC",
    "Six pack rings": "PLASTIC",
    "Garbage bag": "PLASTIC",
    "Other plastic wrapper": "PLASTIC",
    "Single-use carrier bag": "PLASTIC",
    "Polypropylene bag": "PLASTIC",
    "Crisp packet": "PLASTIC",
    "Spread tub": "PLASTIC",
    "Tupperware": "PLASTIC",
    "Disposable food container": "PLASTIC",
    "Foam food container": "PLASTIC",
    "Other plastic container": "PLASTIC",
    "Plastic glooves": "PLASTIC",
    "Plastic utensils": "PLASTIC",
    "Plastic straw": "PLASTIC",
    "Styrofoam piece": "PLASTIC",
    "Squeezable tube": "PLASTIC",

    # --- GLASS ---
    "Glass bottle": "GLASS",
    "Broken glass": "GLASS",
    "Glass cup": "GLASS",
    "Glass jar": "GLASS",

    # --- METAL ---
    "Aluminium foil": "METAL",
    "Aluminium blister pack": "METAL",
    "Drink can": "METAL",
    "Food Can": "METAL",
    "Aerosol": "METAL",
    "Metal bottle cap": "METAL",
    "Metal lid": "METAL",
    "Pop tab": "METAL",
    "Scrap metal": "METAL",

    # --- OTHER / NON-RECYCLABLE ---
    "Battery": "OTHER",
    "Carded blister pack": "OTHER",
    "Food waste": "OTHER",
    "Cigarette": "OTHER",
    "Shoe": "OTHER",
    "Rope & strings": "OTHER",
    "Unlabeled litter": "OTHER"
}

BIN_TO_ID = {
    "PAPER": 0,
    "PLASTIC": 1,
    "GLASS": 2,
    "METAL": 3,
    "OTHER": 4
}

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DEFAULT_ANNOTATIONS_PATH = os.path.join(PROJECT_ROOT, "data", "raw", "TACO", "annotations.json")


def load_taco_annotations(annotations_path: str) -> dict:
    """Loads TACO annotations JSON file."""
    if not os.path.exists(annotations_path):
        raise FileNotFoundError(f"Annotations file not found: {annotations_path}")
    with open(annotations_path, "r", encoding="utf-8") as f:
        return json.load(f)


def build_category_id_to_bin_map(categories: List[dict]) -> Dict[int, Tuple[int, str]]:
    """
    Builds lookup table: taco_category_id -> (bin_id, bin_name)
    """
    id_map = {}
    for cat in categories:
        cid = cat["id"]
        cname = cat["name"]
        bin_name = TACO_NAME_TO_BIN.get(cname, "OTHER")
        bin_id = BIN_TO_ID[bin_name]
        id_map[cid] = (bin_id, bin_name)
    return id_map


def get_dataset_stats(annotations_data: dict) -> dict:
    """
    Computes summary statistics for mapped classes.
    """
    categories = annotations_data.get("categories", [])
    annotations = annotations_data.get("annotations", [])
    images = annotations_data.get("images", [])

    id_to_bin = build_category_id_to_bin_map(categories)
    bin_counts = Counter()
    taco_counts = Counter()

    for ann in annotations:
        cid = ann["category_id"]
        bin_id, bin_name = id_to_bin.get(cid, (4, "OTHER"))
        bin_counts[bin_name] += 1
        taco_counts[cid] += 1

    return {
        "total_images": len(images),
        "total_annotations": len(annotations),
        "bin_distribution": dict(bin_counts),
        "categories_mapped": len(categories)
    }


if __name__ == "__main__":
    default_path = DEFAULT_ANNOTATIONS_PATH
    if os.path.exists(default_path):
        data = load_taco_annotations(default_path)
        stats = get_dataset_stats(data)
        print("=== TACO DATASET MAPPING STATS FOR SMART RECYCLING BIN ===")
        print(f"Total Images: {stats['total_images']}")
        print(f"Total Object Annotations: {stats['total_annotations']}")
        print("\nTarget Recycling Compartment Distribution:")
        for bin_name, count in sorted(stats["bin_distribution"].items(), key=lambda x: -x[1]):
            pct = (count / stats['total_annotations']) * 100
            print(f"  • {bin_name:<10}: {count:>4} instances ({pct:.1f}%)")
    else:
        print(f"Path not found: {default_path}")
