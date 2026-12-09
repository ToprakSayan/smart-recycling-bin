"""
TACO Image Downloader for Smart Recycling Bin Project
Downloads TACO dataset images concurrently using threaded HTTP requests.
Features:
- Resume capability: skips already downloaded images
- Uses 640px resized images by default for high speed (~50KB/image, ~75MB total for 1500 images)
- Multi-threaded parallel downloading
- Proper User-Agent headers to prevent HTTP 403 Forbidden
"""

import os
import sys
import json
import argparse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from tqdm import tqdm


PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DEFAULT_TARGET_DIR = os.path.join(PROJECT_ROOT, "data", "raw", "TACO")
DEFAULT_ANNOTATIONS = os.path.join(DEFAULT_TARGET_DIR, "annotations.json")


def download_single_image(image_info: dict, base_dir: str, use_640: bool = True, timeout: int = 15) -> tuple:
    """
    Downloads a single image from TACO URL.
    Returns (image_id, file_name, success, message)
    """
    file_name = image_info["file_name"]
    url = image_info["flickr_640_url"] if (use_640 and image_info.get("flickr_640_url")) else image_info["flickr_url"]
    
    if not url:
        return (image_info["id"], file_name, False, "No URL available")

    target_path = os.path.join(base_dir, file_name)
    target_dir = os.path.dirname(target_path)
    os.makedirs(target_dir, exist_ok=True)

    # Check if already exists and is non-empty
    if os.path.isfile(target_path) and os.path.getsize(target_path) > 1024:
        return (image_info["id"], file_name, True, "Already exists")

    temp_path = target_path + ".part"
    try:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            }
        )
        with urllib.request.urlopen(req, timeout=timeout) as response:
            with open(temp_path, "wb") as f:
                f.write(response.read())

        if os.path.exists(temp_path) and os.path.getsize(temp_path) > 500:
            os.replace(temp_path, target_path)
            return (image_info["id"], file_name, True, "Downloaded")
        else:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            return (image_info["id"], file_name, False, "Corrupted / Empty download")
    except Exception as e:
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception:
                pass
        return (image_info["id"], file_name, False, str(e))


def download_dataset(annotations_path: str = DEFAULT_ANNOTATIONS,
                     output_dir: str = DEFAULT_TARGET_DIR,
                     max_images: int = None,
                     num_workers: int = 10,
                     use_640: bool = True):
    """
    Downloads images listed in annotations_path into output_dir.
    """
    print(f"Loading annotations from: {annotations_path}")
    with open(annotations_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    images = data["images"]
    if max_images and max_images > 0:
        images = images[:max_images]

    total = len(images)
    print(f"Total images to process: {total} (using {num_workers} worker threads, 640px mode: {use_640})")
    print(f"Destination: {output_dir}")

    downloaded = 0
    skipped = 0
    failed = 0

    with ThreadPoolExecutor(max_workers=num_workers) as executor:
        futures = {
            executor.submit(download_single_image, img, output_dir, use_640): img["id"]
            for img in images
        }

        with tqdm(total=total, desc="Downloading TACO Images", unit="img") as pbar:
            for future in as_completed(futures):
                img_id, fname, success, msg = future.result()
                if success:
                    if msg == "Already exists":
                        skipped += 1
                    else:
                        downloaded += 1
                else:
                    failed += 1
                pbar.update(1)

    print("\n--- Download Summary ---")
    print(f"Newly Downloaded: {downloaded}")
    print(f"Already Existed:  {skipped}")
    print(f"Failed:           {failed}")
    print(f"Total Completed:  {downloaded + skipped} / {total}")
    return downloaded + skipped


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="TACO Multi-threaded Dataset Downloader")
    parser.add_argument("--annotations", default=DEFAULT_ANNOTATIONS, help="Path to annotations.json")
    parser.add_argument("--output_dir", default=DEFAULT_TARGET_DIR, help="Destination directory for images")
    parser.add_argument("--max_images", type=int, default=None, help="Limit number of images (default all)")
    parser.add_argument("--workers", type=int, default=12, help="Number of download worker threads")
    parser.add_argument("--original", action="store_true", help="Download original full-res instead of 640px")

    args = parser.parse_args()
    download_dataset(
        annotations_path=args.annotations,
        output_dir=args.output_dir,
        max_images=args.max_images,
        num_workers=args.workers,
        use_640=not args.original
    )
