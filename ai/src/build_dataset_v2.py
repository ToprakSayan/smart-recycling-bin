"""
Build the v2 classification dataset for the Smart Recycling Bin (P02).

Sources (all mapped to PAPER / PLASTIC / GLASS / METAL / OTHER):
  - TrashNet          ../trashnet-master/data/dataset-resized.zip
  - RealWaste         ../realwaste-main/RealWaste            (CC BY-NC-SA 4.0)
  - Garbage-12        data/raw/downloads/garbage12/extracted (Kaggle "Garbage Classification",
                      12 classes, Mostafa Abla; mirrored on Hugging Face)

TACO crops are not used: they are small, low-resolution crops of litter in the wild,
unlike the single-item photos the bin chamber camera takes.

Steps:
  1. Collect images with their bin label and source.
  2. Compute a perceptual hash of each image and group near-duplicates
     (Hamming distance <= DUP_DIST). A whole group goes to one split, so the
     test set has no copies of training images (Garbage-12 reuses TrashNet photos).
  3. Cap very large OTHER sub-classes (clothes, shoes) so OTHER does not dominate.
  4. Split groups 70 / 15 / 15 per class (seed 42) and write images resized to
     a 320 px short side into data/processed/v2_dataset/{train,val,test}/CLASS.
"""

import argparse
import io
import json
import os
import random
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

import imagehash
from PIL import Image, ImageOps

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
WORKSPACE = os.path.abspath(os.path.join(PROJECT_ROOT, ".."))
CLASSES = ["PAPER", "PLASTIC", "GLASS", "METAL", "OTHER"]

TRASHNET_MAP = {"cardboard": "PAPER", "paper": "PAPER", "plastic": "PLASTIC",
                "glass": "GLASS", "metal": "METAL", "trash": "OTHER"}
REALWASTE_MAP = {"Cardboard": "PAPER", "Paper": "PAPER", "Plastic": "PLASTIC",
                 "Glass": "GLASS", "Metal": "METAL", "Food Organics": "OTHER",
                 "Miscellaneous Trash": "OTHER", "Textile Trash": "OTHER",
                 "Vegetation": "OTHER"}
GARBAGE12_MAP = {"paper": "PAPER", "cardboard": "PAPER", "plastic": "PLASTIC",
                 "brown-glass": "GLASS", "green-glass": "GLASS", "white-glass": "GLASS",
                 "metal": "METAL", "biological": "OTHER", "trash": "OTHER",
                 "battery": "OTHER", "clothes": "OTHER", "shoes": "OTHER"}
# Per sub-class caps (after dedup) so OTHER stays comparable to the other classes.
SUBCLASS_CAP = {("garbage12", "clothes"): 600, ("garbage12", "shoes"): 400}

DUP_DIST = 4
SHORT_SIDE = 320
IMG_EXT = (".jpg", ".jpeg", ".png", ".bmp", ".webp")


def load_image(item):
    if item["zip"]:
        with zipfile.ZipFile(item["zip"]) as zf:
            data = zf.read(item["path"])
        img = Image.open(io.BytesIO(data))
    else:
        img = Image.open(item["path"])
    img = ImageOps.exif_transpose(img)
    return img.convert("RGB")


def collect(garbage12_dir, tn_zip, rw_dir):
    items = []
    if os.path.isfile(tn_zip):
        with zipfile.ZipFile(tn_zip) as zf:
            for name in zf.namelist():
                parts = name.split("/")
                if parts[0] != "dataset-resized" or len(parts) != 3:
                    continue
                if not parts[2].lower().endswith(IMG_EXT):
                    continue
                if parts[1] in TRASHNET_MAP:
                    items.append(dict(zip=tn_zip, path=name, source="trashnet",
                                      sub=parts[1], label=TRASHNET_MAP[parts[1]]))
    else:
        print("WARNING: TrashNet zip not found:", tn_zip)

    for folder, label in REALWASTE_MAP.items():
        d = os.path.join(rw_dir, folder)
        if not os.path.isdir(d):
            print("WARNING: RealWaste folder not found:", d)
            continue
        for f in sorted(os.listdir(d)):
            if f.lower().endswith(IMG_EXT):
                items.append(dict(zip=None, path=os.path.join(d, f), source="realwaste",
                                  sub=folder, label=label))

    # Garbage-12: find the folder that holds the class sub-folders.
    root = None
    for dirpath, dirnames, _ in os.walk(garbage12_dir):
        if "brown-glass" in dirnames and "metal" in dirnames:
            root = dirpath
            break
    if root is None:
        print("WARNING: Garbage-12 class folders not found under", garbage12_dir)
    else:
        for folder, label in GARBAGE12_MAP.items():
            d = os.path.join(root, folder)
            if not os.path.isdir(d):
                continue
            for f in sorted(os.listdir(d)):
                if f.lower().endswith(IMG_EXT):
                    items.append(dict(zip=None, path=os.path.join(d, f), source="garbage12",
                                      sub=folder, label=label))
    return items


def compute_hash(item):
    try:
        img = load_image(item)
        if min(img.size) < 32:
            return None
        return int(str(imagehash.phash(img)), 16)
    except Exception as exc:  # unreadable or truncated file
        print("skip", item["path"], exc)
        return None


def group_duplicates(hashes):
    parent = list(range(len(hashes)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    # Banding: two hashes within distance <= 4 share at least one of 5 bands (pigeonhole).
    bands = [(0, 13), (13, 26), (26, 39), (39, 52), (52, 64)]
    for lo, hi in bands:
        buckets = defaultdict(list)
        mask = (1 << (hi - lo)) - 1
        for i, h in enumerate(hashes):
            buckets[(h >> lo) & mask].append(i)
        for idxs in buckets.values():
            if len(idxs) < 2 or len(idxs) > 2000:
                continue
            for a in range(len(idxs)):
                for b in range(a + 1, len(idxs)):
                    i, j = idxs[a], idxs[b]
                    if bin(hashes[i] ^ hashes[j]).count("1") <= DUP_DIST:
                        ri, rj = find(i), find(j)
                        if ri != rj:
                            parent[ri] = rj
    groups = defaultdict(list)
    for i in range(len(hashes)):
        groups[find(i)].append(i)
    return list(groups.values())


def save_resized(args):
    item, out_path = args
    img = load_image(item)
    w, h = img.size
    scale = SHORT_SIDE / min(w, h)
    if scale < 1:
        img = img.resize((round(w * scale), round(h * scale)), Image.BICUBIC)
    img.save(out_path, "JPEG", quality=93)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--garbage12-dir", default=os.path.join(PROJECT_ROOT, "data", "raw", "downloads", "garbage12", "extracted"))
    ap.add_argument("--trashnet-zip", default=os.path.join(WORKSPACE, "trashnet-master", "data", "dataset-resized.zip"))
    ap.add_argument("--realwaste-dir", default=os.path.join(WORKSPACE, "realwaste-main", "RealWaste"))
    ap.add_argument("--out", default=os.path.join(PROJECT_ROOT, "data", "processed", "v2_dataset"))
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    items = collect(args.garbage12_dir, args.trashnet_zip, args.realwaste_dir)
    print("collected:", len(items), Counter(i["source"] for i in items))

    with ThreadPoolExecutor(max_workers=12) as ex:
        hashes = list(ex.map(compute_hash, items))
    items = [dict(it, hash=h) for it, h in zip(items, hashes) if h is not None]

    groups = group_duplicates([it["hash"] for it in items])
    # A group with conflicting labels is ambiguous: drop it entirely.
    clean_groups, conflicts, dup_removed = [], 0, 0
    for g in groups:
        labels = {items[i]["label"] for i in g}
        if len(labels) > 1:
            conflicts += 1
            continue
        # Keep one representative per near-duplicate group (prefer TrashNet/RealWaste originals).
        g = sorted(g, key=lambda i: (items[i]["source"] == "garbage12", items[i]["path"]))
        dup_removed += len(g) - 1
        clean_groups.append(g[0])
    print(f"near-duplicate groups: {len(groups)} | removed copies: {dup_removed} | conflicting groups dropped: {conflicts}")

    rng = random.Random(args.seed)
    kept = [items[i] for i in clean_groups]
    by_sub = defaultdict(list)
    for it in kept:
        by_sub[(it["source"], it["sub"])].append(it)
    final = []
    for key, lst in sorted(by_sub.items()):
        rng.shuffle(lst)
        cap = SUBCLASS_CAP.get(key)
        final.extend(lst[:cap] if cap else lst)

    # Stratified split per (class, source) so every split has every source.
    splits = defaultdict(list)
    by_cs = defaultdict(list)
    for it in final:
        by_cs[(it["label"], it["source"])].append(it)
    for key, lst in sorted(by_cs.items()):
        lst.sort(key=lambda x: x["path"])
        rng.shuffle(lst)
        n = len(lst)
        n_test = round(n * 0.15)
        n_val = round(n * 0.15)
        splits["test"].extend(lst[:n_test])
        splits["val"].extend(lst[n_test:n_test + n_val])
        splits["train"].extend(lst[n_test + n_val:])

    jobs, manifest = [], []
    for split, lst in splits.items():
        for c in CLASSES:
            os.makedirs(os.path.join(args.out, split, c), exist_ok=True)
        for k, it in enumerate(lst):
            stem = os.path.splitext(os.path.basename(it["path"]))[0].replace(" ", "_")
            name = f"{it['source']}__{it['sub'].replace(' ', '_')}__{stem}_{k}.jpg"
            out_path = os.path.join(args.out, split, it["label"], name)
            jobs.append((it, out_path))
            manifest.append(dict(split=split, label=it["label"], source=it["source"],
                                 sub=it["sub"], file=os.path.relpath(out_path, args.out),
                                 original=it["path"] if not it["zip"] else it["zip"] + "::" + it["path"]))
    with ThreadPoolExecutor(max_workers=12) as ex:
        list(ex.map(save_resized, jobs))

    with open(os.path.join(args.out, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=1)

    for split in ("train", "val", "test"):
        cnt = Counter(m["label"] for m in manifest if m["split"] == split)
        print(split, sum(cnt.values()), {c: cnt[c] for c in CLASSES})
    print("source totals:", Counter(m["source"] for m in manifest))


if __name__ == "__main__":
    main()
