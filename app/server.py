"""HTTP and WebSocket server for the smart-bin application."""

from __future__ import annotations

import argparse
import json
import logging
import queue
import sqlite3
import threading
import time
import uuid
from collections import deque
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory
from flask_sock import Sock
from PIL import Image, UnidentifiedImageError
from werkzeug.exceptions import RequestEntityTooLarge

from app.camera import OpenCVCamera, UploadedImageCamera
from app.cycle import Cycle
from app.db import DB_PATH, Database
from app.esp_bridge import EspBridge, SerialTransport
from app.fake_esp import FakeEsp


ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT / "web"
CAPTURES_DIR = Path(__file__).resolve().parent / "captures"
CLASSES = ("paper", "plastic", "glass", "metal", "other")
SORTABLE_CLASSES = CLASSES[:-1]
logger = logging.getLogger(__name__)


class RecordingCamera:
    """Wrap a camera adapter and retain the latest captured image for saving after the cycle."""

    def __init__(self, camera):
        self._camera = camera
        self._lock = threading.Lock()
        self._last_image = None

    def capture(self):
        with self._lock:
            self._last_image = None
        image = self._camera.capture()
        with self._lock:
            self._last_image = image
        return image

    def take_last_image(self):
        with self._lock:
            image, self._last_image = self._last_image, None
        return image

    def close(self) -> None:
        close = getattr(self._camera, "close", None)
        if close is not None:
            close()


def save_photo(image, captures_dir: Path, item_id: int | None = None) -> str | None:
    """Save a PIL image as JPEG inside captures_dir and return its filename."""
    if not isinstance(image, Image.Image):
        return None
    captures_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    suffix = uuid.uuid4().hex[:8]
    prefix = f"item{item_id}_" if item_id is not None else ""
    filename = f"{prefix}{stamp}_{suffix}.jpg"
    path = captures_dir / filename
    image.convert("RGB").save(path, format="JPEG", quality=85)
    return filename


class EventHub:
    """Fan out cycle events to WebSocket clients and retain recent events."""

    def __init__(self):
        self._lock = threading.Lock()
        self._clients = set()
        self._history = deque(maxlen=50)
        self._last_status = None

    def publish(self, event: dict) -> None:
        with self._lock:
            if event.get("type") == "status":
                if event == self._last_status:
                    return
                self._last_status = event.copy()
            self._history.append(event.copy())
            clients = tuple(self._clients)

        for client in clients:
            try:
                client.put_nowait(event.copy())
            except queue.Full:
                try:
                    client.get_nowait()
                except queue.Empty:
                    pass
                client.put_nowait(event.copy())

    def subscribe(self):
        client = queue.Queue(maxsize=100)
        with self._lock:
            self._clients.add(client)
            history = tuple(self._history)
        return client, history

    def unsubscribe(self, client) -> None:
        with self._lock:
            self._clients.discard(client)


def create_app(
    cycle: Cycle,
    event_hub: EventHub,
    fake_esp=None,
    upload_camera=None,
    db: Database | None = None,
    captures_dir: Path | str | None = None,
) -> Flask:
    app = Flask(__name__)
    captures_path = (Path(captures_dir) if captures_dir is not None else CAPTURES_DIR).resolve()
    captures_path.mkdir(parents=True, exist_ok=True)
    database = db if db is not None else Database(":memory:")

    app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024
    app.config["CYCLE"] = cycle
    app.config["EVENT_HUB"] = event_hub
    app.config["FAKE_ESP"] = fake_esp
    app.config["UPLOAD_CAMERA"] = upload_camera
    app.config["DB"] = database
    app.config["CAPTURES_DIR"] = captures_path
    app.config["ITEMS_LOCK"] = threading.Lock()
    app.config["PENDING_DB_IDS"] = {}
    app.config["ANSWERED_EARLY_DB_IDS"] = {}
    sock = Sock(app)

    @app.errorhandler(RequestEntityTooLarge)
    def request_too_large(_error):
        return jsonify({"error": "Image uploads must be 10 MB or smaller"}), 413

    @app.get("/")
    def index():
        return send_from_directory(WEB_DIR, "index.html")

    @app.get("/photos/<filename>")
    def photos(filename: str):
        return send_from_directory(app.config["CAPTURES_DIR"], filename)

    @sock.route("/ws")
    def events(websocket):
        client, history = event_hub.subscribe()
        try:
            for event in history:
                websocket.send(json.dumps(event))
            while True:
                try:
                    event = client.get(timeout=15)
                except queue.Empty:
                    websocket.send(json.dumps({"type": "heartbeat"}))
                else:
                    websocket.send(json.dumps(event))
        finally:
            event_hub.unsubscribe(client)

    @app.get("/api/stats")
    def stats():
        return jsonify(app.config["DB"].stats())

    @app.get("/api/items")
    def items():
        try:
            limit = int(request.args.get("limit", "20"))
        except ValueError:
            return jsonify({"error": "limit must be an integer"}), 400
        if not 1 <= limit <= 100:
            return jsonify({"error": "limit must be between 1 and 100"}), 400
        recent = app.config["DB"].latest(limit)
        for item in recent:
            item["photo_url"] = f"/photos/{item['photo']}" if item.get("photo") else None
        return jsonify(recent)

    @app.post("/api/answer")
    def answer():
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return jsonify({"error": "JSON body is required"}), 400
        item_id = body.get("id")
        cls = body.get("class")
        pending = cycle.pending
        if pending is None or item_id != pending["id"]:
            return jsonify({"error": "No matching item is waiting for an answer"}), 409
        if cls not in pending["options"]:
            return jsonify({"error": "class must be one of the displayed options"}), 400

        pending_snapshot = dict(pending)
        try:
            bin_no = cycle.answer(cls)
        except RuntimeError:    # a double tap: the first answer is still being sorted, or is done
            return jsonify({"error": "This item is already being sorted"}), 409
        except ValueError:
            return jsonify({"error": "class must be one of the displayed options"}), 400
        if bin_no is None:
            return jsonify({"error": "The ESP32 did not confirm sorting; retry the answer"}), 502

        db_conn = app.config["DB"]
        try:
            with app.config["ITEMS_LOCK"]:
                db_id = app.config["PENDING_DB_IDS"].pop(item_id, None)
                if db_id is not None:
                    db_conn.update_final(db_id, cls, bin_no, "user", action="sort")
                else:
                    prediction = pending_snapshot.get("prediction") or {}
                    reading = pending_snapshot.get("reading")
                    db_id = db_conn.add_item(
                        photo=None,
                        predicted_class=prediction.get("class"),
                        confidence=prediction.get("confidence", 0.0),
                        weight_g=reading.weight_g if reading else None,
                        metal=reading.metal if reading else None,
                        action="sort",
                        final_class=cls,
                        bin_no=bin_no,
                        reason="user",
                    )
                    app.config["ANSWERED_EARLY_DB_IDS"][item_id] = db_id
        except sqlite3.Error:   # the item is already in its bin, so the screen must not show an error
            logger.exception("Could not save the answer for item %s: %s, bin %s", item_id, cls, bin_no)
        return jsonify({"success": True, "class": cls, "bin": bin_no})

    @app.post("/api/demo-item")
    def demo_item():
        fake = app.config["FAKE_ESP"]
        upload = app.config["UPLOAD_CAMERA"]
        if fake is None or upload is None:
            return jsonify({"error": "This endpoint is only available in fake mode"}), 404

        image_file = request.files.get("image")
        if image_file is None or not image_file.filename:
            return jsonify({"error": "Choose an image file"}), 400
        try:
            image = Image.open(image_file.stream).convert("RGB")
            image.load()
        except (UnidentifiedImageError, OSError, ValueError):
            return jsonify({"error": "The uploaded file is not a readable image"}), 400

        try:
            weight_g = int(request.form.get("weight_g", "0"))
        except ValueError:
            return jsonify({"error": "weight_g must be a non-negative integer"}), 400
        if weight_g < 0:
            return jsonify({"error": "weight_g must be a non-negative integer"}), 400
        metal_value = request.form.get("metal", "false").lower()
        if metal_value not in ("true", "false", "1", "0"):
            return jsonify({"error": "metal must be true or false"}), 400

        try:
            upload.submit(image)
        except RuntimeError as err:
            return jsonify({"error": str(err)}), 409
        fake.drop_item(weight_g, metal_value in ("true", "1"))
        return jsonify({"success": True}), 202

    return app


def record_result(app: Flask, result: dict) -> int | None:
    cycle_id = result.get("id")
    camera = getattr(app.config["CYCLE"], "camera", None)
    take_image = getattr(camera, "take_last_image", None)
    if cycle_id is None:
        if take_image is not None:
            take_image()
        return None

    image = result.get("image")
    if image is None and take_image is not None:
        image = take_image()

    photo = None
    if image is not None:
        try:
            photo = save_photo(image, app.config["CAPTURES_DIR"], item_id=cycle_id)
        except OSError:
            logger.warning("Could not save captured photo for item %s", cycle_id, exc_info=True)

    prediction = result.get("prediction") or {}
    decision = result.get("decision")
    reading = result.get("reading")
    timings = result.get("timings_ms") or {}
    action = decision.action if decision else "error"

    db_conn = app.config["DB"]
    with app.config["ITEMS_LOCK"]:
        early_db_id = app.config["ANSWERED_EARLY_DB_IDS"].pop(cycle_id, None)
        if early_db_id is not None:
            db_conn.update_capture(early_db_id, photo=photo, timings_ms=timings)
            return early_db_id

        db_id = db_conn.add_item(
            photo=photo,
            predicted_class=prediction.get("class"),
            confidence=prediction.get("confidence", 0.0),
            weight_g=reading.weight_g if reading else None,
            metal=reading.metal if reading else None,
            action=action,
            final_class=decision.cls if decision else None,
            bin_no=decision.bin if decision else None,
            reason=decision.reason if decision else None,
            error=result.get("error"),
            timings_ms=timings,
        )
        if action == "ask" and not result.get("error"):
            app.config["PENDING_DB_IDS"][cycle_id] = db_id
        return db_id


def run_cycle_worker(app: Flask, stop: threading.Event) -> None:
    cycle = app.config["CYCLE"]
    while not stop.is_set():
        while cycle.pending is not None and not stop.wait(0.05):
            pass
        if stop.is_set():
            return
        try:
            result = cycle.run_once(timeout=1.0)
        except TimeoutError:
            continue
        except Exception:
            logger.exception("Unexpected error in sorting cycle")
            app.config["EVENT_HUB"].publish(
                {"type": "error", "id": None, "step": "app", "message": "Unexpected sorting-cycle error"}
            )
            stop.wait(0.5)
            continue
        try:
            record_result(app, result)
        except Exception:   # a locked database or a full disk must not stop the bin
            logger.exception("Could not save item %s", result.get("id"))


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description="Run the smart recycling bin application.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--fake", action="store_true", help="use fake ESP and upload photos from the browser")
    mode.add_argument("--port", help="ESP32 serial port, for example COM5")
    parser.add_argument("--camera", type=int, default=0, help="USB camera index in real mode (default: 0)")
    parser.add_argument("--host", default="0.0.0.0", help="web server host (default: 0.0.0.0)")
    parser.add_argument("--web-port", type=int, default=8000, help="web server port (default: 8000)")
    parser.add_argument("--db", default=str(DB_PATH), help="SQLite database path (default: app/recycling.db)")
    parser.add_argument("--captures", default=str(CAPTURES_DIR), help="folder for saved photos (default: app/captures)")
    args = parser.parse_args(argv)

    if args.fake:
        transport = FakeEsp()
        raw_camera = UploadedImageCamera()
        fake_esp = transport
        upload_camera = raw_camera
    else:
        transport = SerialTransport(args.port)
        raw_camera = OpenCVCamera(args.camera)
        fake_esp = None
        upload_camera = None

    camera = RecordingCamera(raw_camera)
    bridge = EspBridge(transport)
    bridge.wait_for("READY", timeout=10)
    bridge.tare()
    from app.classifier import Classifier

    event_hub = EventHub()
    classifier = Classifier()
    cycle = Cycle(bridge, camera, classifier, event_hub.publish)
    db = Database(args.db)
    app = create_app(
        cycle,
        event_hub,
        fake_esp,
        upload_camera,
        db=db,
        captures_dir=args.captures,
    )

    stop = threading.Event()
    worker = threading.Thread(target=run_cycle_worker, args=(app, stop), daemon=True)
    worker.start()
    logger.info("Smart-bin app listening on http://%s:%s", args.host, args.web_port)
    try:
        app.run(host=args.host, port=args.web_port, threaded=True, use_reloader=False)
    finally:
        stop.set()
        worker.join(timeout=2)
        camera.close()
        db.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    main()
