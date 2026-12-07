"""Camera adapters used by the sorting cycle."""

from __future__ import annotations

from queue import Queue
from threading import Lock


class OpenCVCamera:
    """Capture RGB PIL images from a USB camera using OpenCV."""

    def __init__(self, camera_index: int = 0):
        import cv2

        self._cv2 = cv2
        self._capture = cv2.VideoCapture(camera_index)
        if not self._capture.isOpened():
            self._capture.release()
            raise RuntimeError(f"Could not open camera index {camera_index}")

    def capture(self):
        from PIL import Image

        ok, frame = self._capture.read()
        if not ok:
            raise RuntimeError("Could not capture an image from the USB camera")
        rgb = self._cv2.cvtColor(frame, self._cv2.COLOR_BGR2RGB)
        return Image.fromarray(rgb)

    def close(self) -> None:
        self._capture.release()


class UploadedImageCamera:
    """Supply uploaded images to the cycle in fake-ESP mode."""

    def __init__(self):
        self._images = Queue()
        self._lock = Lock()

    def submit(self, image) -> None:
        with self._lock:
            if not self._images.empty():
                raise RuntimeError("An uploaded image is already waiting to be processed")
            self._images.put(image)

    def capture(self):
        return self._images.get(timeout=5)

