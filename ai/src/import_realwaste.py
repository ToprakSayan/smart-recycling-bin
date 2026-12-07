"""Import RealWaste images into the project's canonical labeled image folders."""

import argparse
import hashlib
import os
import shutil


PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
REALWASTE_DIR = os.path.join(
    os.path.dirname(PROJECT_ROOT), "realwaste-main", "RealWaste"
)
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "data", "raw", "classification_images")
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
CLASS_MAPPING = {
    "Cardboard": "PAPER",
    "Paper": "PAPER",
    "Plastic": "PLASTIC",
    "Glass": "GLASS",
    "Metal": "METAL",
    "Food Organics": "OTHER",
    "Miscellaneous Trash": "OTHER",
    "Textile Trash": "OTHER",
    "Vegetation": "OTHER",
}


def import_realwaste(source_dir=REALWASTE_DIR, output_dir=OUTPUT_DIR):
    """Copy the RealWaste class folders to canonical classes, avoiding duplicate files."""
    if not os.path.isdir(source_dir):
        raise FileNotFoundError(f"RealWaste directory not found: {source_dir}")

    existing_hashes = {}
    for class_name in set(CLASS_MAPPING.values()):
        class_dir = os.path.join(output_dir, class_name)
        if not os.path.isdir(class_dir):
            continue
        for filename in os.listdir(class_dir):
            path = os.path.join(class_dir, filename)
            if not os.path.isfile(path):
                continue
            with open(path, "rb") as image_file:
                existing_hashes[hashlib.sha256(image_file.read()).hexdigest()] = class_name

    imported = {class_name: 0 for class_name in set(CLASS_MAPPING.values())}
    for source_class, target_class in CLASS_MAPPING.items():
        class_dir = os.path.join(source_dir, source_class)
        if not os.path.isdir(class_dir):
            raise FileNotFoundError(f"RealWaste class folder not found: {class_dir}")

        target_dir = os.path.join(output_dir, target_class)
        os.makedirs(target_dir, exist_ok=True)
        for filename in sorted(os.listdir(class_dir)):
            source_path = os.path.join(class_dir, filename)
            extension = os.path.splitext(filename)[1].lower()
            if not os.path.isfile(source_path) or extension not in IMAGE_EXTENSIONS:
                continue

            with open(source_path, "rb") as image_file:
                image_hash = hashlib.sha256(image_file.read()).hexdigest()
            previous_class = existing_hashes.get(image_hash)
            if previous_class:
                if previous_class != target_class:
                    raise ValueError(
                        f"Identical image appears in both {previous_class} and "
                        f"{target_class}: {source_path}"
                    )
                continue

            target_path = os.path.join(target_dir, f"realwaste_{image_hash}{extension}")
            shutil.copy2(source_path, target_path)
            existing_hashes[image_hash] = target_class
            imported[target_class] += 1

    for class_name in sorted(imported):
        print(f"{class_name}: {imported[class_name]} RealWaste images imported")
    print(f"Imported image folders: {output_dir}")
    print("License: CC BY-NC-SA 4.0; cite the RealWaste dataset and observe its license terms.")
    return imported


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Import RealWaste images into the project dataset.")
    parser.add_argument("--source-dir", default=REALWASTE_DIR)
    parser.add_argument("--output-dir", default=OUTPUT_DIR)
    args = parser.parse_args()
    import_realwaste(args.source_dir, args.output_dir)
