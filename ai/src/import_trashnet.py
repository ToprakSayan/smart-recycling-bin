"""Import the TrashNet archive into the project's labeled image folders."""

import hashlib
import os
import zipfile


PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
TRASHNET_ZIP = os.path.join(
    os.path.dirname(PROJECT_ROOT), "trashnet-master", "data", "dataset-resized.zip"
)
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "data", "raw", "classification_images")
SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
CLASS_MAPPING = {
    "cardboard": "PAPER",
    "paper": "PAPER",
    "plastic": "PLASTIC",
    "glass": "GLASS",
    "metal": "METAL",
    "trash": "OTHER",
}


def import_trashnet(archive_path=TRASHNET_ZIP, output_dir=OUTPUT_DIR):
    """Extract supported TrashNet classes into the canonical class directories."""
    if not os.path.isfile(archive_path):
        raise FileNotFoundError(f"TrashNet archive not found: {archive_path}")

    imported = {class_name: 0 for class_name in set(CLASS_MAPPING.values())}
    seen_hashes = set()
    os.makedirs(output_dir, exist_ok=True)

    with zipfile.ZipFile(archive_path) as archive:
        for entry in archive.infolist():
            if entry.is_dir():
                continue
            parts = entry.filename.replace("\\", "/").split("/")
            if len(parts) != 3 or parts[0] != "dataset-resized":
                continue
            class_name = CLASS_MAPPING.get(parts[1].lower())
            extension = os.path.splitext(parts[2])[1].lower()
            if class_name is None or extension not in SUPPORTED_EXTENSIONS:
                continue

            image_bytes = archive.read(entry)
            if len(image_bytes) < 100:
                continue
            digest = hashlib.sha256(image_bytes).hexdigest()
            if digest in seen_hashes:
                continue
            seen_hashes.add(digest)

            class_dir = os.path.join(output_dir, class_name)
            os.makedirs(class_dir, exist_ok=True)
            target_path = os.path.join(class_dir, f"trashnet_{digest}{extension}")
            if not os.path.exists(target_path):
                with open(target_path, "wb") as target:
                    target.write(image_bytes)
            imported[class_name] += 1

    for class_name in sorted(imported):
        print(f"{class_name}: {imported[class_name]} TrashNet images")
    print(f"Imported image folders: {output_dir}")
    print("Note: TrashNet's 'trash' class is mapped to OTHER and may contain mixed materials.")
    return imported


if __name__ == "__main__":
    import_trashnet()
