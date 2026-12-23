import io
import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from app.camera import UploadedImageCamera
from app.cycle import Cycle
from app.db import Database
from app.decision import Decision
from app.esp_bridge import EspBridge, Reading
from app.fake_esp import FakeEsp
from app.server import EventHub, RecordingCamera, create_app, record_result, run_cycle_worker


class FixedCamera:
    def capture(self):
        return "photo"


class FixedClassifier:
    def predict(self, image):
        return {"class": "paper", "confidence": 0.9, "scores": {"paper": 0.9}}


def wait_until(condition, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.01)
    return False


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.captures_dir = Path(self.tmp.name) / "captures"
        self.db = Database(":memory:")
        self.addCleanup(self.db.close)

        self.fake = FakeEsp()
        self.upload_camera = UploadedImageCamera()
        self.events = EventHub()
        self.cycle = Cycle(EspBridge(self.fake), FixedCamera(), FixedClassifier(), self.events.publish)
        self.cycle.bridge.wait_for("READY")
        self.app = create_app(
            self.cycle,
            self.events,
            self.fake,
            self.upload_camera,
            db=self.db,
            captures_dir=self.captures_dir,
        )
        self.client = self.app.test_client()

    def test_homepage_and_empty_stats_are_available(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Smart Recycling Bin", response.data)
        response.close()
        self.assertEqual(self.client.get("/api/stats").json["total"], 0)

    def test_fake_mode_accepts_an_image_and_sensor_reading(self):
        image_bytes = io.BytesIO()
        Image.new("RGB", (8, 8), "white").save(image_bytes, format="PNG")
        response = self.client.post(
            "/api/demo-item",
            data={
                "image": (io.BytesIO(image_bytes.getvalue()), "waste.png"),
                "weight_g": "25",
                "metal": "false",
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 202)
        self.assertEqual(self.fake.read_line(), "ITEM")
        self.assertEqual(self.upload_camera.capture().size, (8, 8))

    def test_answer_must_match_the_pending_options(self):
        self.cycle.pending = {"id": 7, "options": ["paper", "plastic"]}
        invalid = self.client.post("/api/answer", json={"id": 7, "class": "glass"})
        self.assertEqual(invalid.status_code, 400)
        stale = self.client.post("/api/answer", json={"id": 8, "class": "paper"})
        self.assertEqual(stale.status_code, 409)

    def test_answer_sorts_and_updates_item_record(self):
        reading = Reading(weight_g=25, metal=False)
        prediction = {"class": "paper", "confidence": 0.5}
        record_result(self.app, {
            "id": 7,
            "prediction": prediction,
            "decision": Decision("ask", reason="low_confidence", options=["paper", "plastic"]),
            "reading": reading,
        })
        self.cycle.pending = {
            "id": 7,
            "options": ["paper", "plastic"],
            "reading": reading,
            "prediction": prediction,
        }
        self.fake.holding = True
        response = self.client.post("/api/answer", json={"id": 7, "class": "plastic"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["bin"], 2)

        items = self.client.get("/api/items?limit=5").json
        self.assertEqual(items[0]["final_class"], "plastic")
        self.assertEqual(items[0]["action"], "sort")
        self.assertEqual(items[0]["reason"], "user")
        self.assertTrue(items[0]["user_corrected"])
        self.assertEqual(self.client.get("/api/stats").json["corrected"], 1)

    def test_recorded_items_appear_in_stats_and_recent_items(self):
        record_result(self.app, {
            "id": 1,
            "prediction": {"class": "glass", "confidence": 0.91},
            "decision": Decision("sort", cls="glass", bin=3, reason="model"),
            "reading": Reading(weight_g=210, metal=False),
            "timings_ms": {"total": 42.0},
        })
        stats = self.client.get("/api/stats").json
        self.assertEqual(stats["total"], 1)
        self.assertEqual(stats["by_class"]["glass"], 1)
        self.assertEqual(self.client.get("/api/items?limit=1").json[0]["id"], 1)

    def test_stats_count_only_what_was_really_sorted(self):
        reading = Reading(weight_g=30, metal=False)
        results = [
            {"id": 1, "prediction": {"class": "glass", "confidence": 0.91},
             "decision": Decision("sort", cls="glass", bin=3, reason="model"), "reading": reading},
            {"id": 2, "prediction": {"class": "other", "confidence": 0.88},
             "decision": Decision("hold", cls="other"), "reading": reading},
            {"id": 3, "prediction": {"class": "paper", "confidence": 0.48},
             "decision": Decision("ask", reason="low_confidence", options=["paper", "plastic"]),
             "reading": reading},
            {"id": 4, "prediction": {"class": "metal", "confidence": 0.95}, "decision": None,
             "reading": reading, "error": "sorting: no DONE from the ESP32"},
            {"id": 5, "prediction": None, "decision": None, "reading": reading,
             "error": "camera: webcam unplugged"},
        ]
        for result in results:
            record_result(self.app, result)
        stats = self.client.get("/api/stats").json
        self.assertEqual(stats["total"], 5)
        self.assertEqual(stats["by_class"], {"paper": 0, "plastic": 0, "glass": 1, "metal": 0})
        self.assertEqual((stats["other"], stats["errors"]), (1, 2))

    def test_photo_is_saved_and_served_for_captured_item(self):
        esp = FakeEsp()
        upload = UploadedImageCamera()
        camera = RecordingCamera(upload)
        cycle = Cycle(EspBridge(esp), camera, FixedClassifier(), EventHub().publish)
        cycle.bridge.wait_for("READY")
        db = Database(":memory:")
        self.addCleanup(db.close)
        app = create_app(cycle, EventHub(), esp, upload, db=db, captures_dir=self.captures_dir)
        client = app.test_client()

        # Upload an RGBA PNG to confirm JPEG conversion handles alpha channels cleanly.
        upload.submit(Image.new("RGBA", (16, 12), (20, 140, 60, 128)))
        esp.drop_item(12)
        result = cycle.run_once(timeout=1.0)
        record_result(app, result)

        item = client.get("/api/items?limit=1").json[0]
        self.assertIsNotNone(item["photo_url"])
        self.assertTrue(item["photo_url"].startswith("/photos/"))
        saved_file = self.captures_dir / item["photo"]
        self.assertTrue(saved_file.is_file())

        photo_response = client.get(item["photo_url"])
        self.assertEqual(photo_response.status_code, 200)
        with Image.open(io.BytesIO(photo_response.data)) as served:
            self.assertEqual(served.format, "JPEG")
            self.assertEqual(served.size, (16, 12))
        photo_response.close()

    def test_missing_photo_and_traversal_return_404(self):
        self.assertEqual(self.client.get("/photos/nonexistent.jpg").status_code, 404)
        self.assertEqual(self.client.get("/photos/../server.py").status_code, 404)

    def test_camera_failure_does_not_reuse_previous_photo(self):
        class FlakyCamera:
            def __init__(self):
                self.fail = False

            def capture(self):
                if self.fail:
                    raise RuntimeError("camera disconnected")
                return Image.new("RGB", (10, 10), "green")

        esp = FakeEsp()
        raw_camera = FlakyCamera()
        cycle = Cycle(EspBridge(esp), RecordingCamera(raw_camera), FixedClassifier(), EventHub().publish)
        cycle.bridge.wait_for("READY")
        db = Database(":memory:")
        self.addCleanup(db.close)
        app = create_app(cycle, EventHub(), esp, db=db, captures_dir=self.captures_dir)
        client = app.test_client()

        esp.drop_item(10)
        record_result(app, cycle.run_once(timeout=1.0))

        raw_camera.fail = True
        esp.drop_item(15)
        record_result(app, cycle.run_once(timeout=1.0))

        items = client.get("/api/items?limit=5").json
        self.assertIsNone(items[0]["photo_url"])
        self.assertIsNotNone(items[1]["photo_url"])

    def test_early_answer_before_record_result_is_not_lost(self):
        reading = Reading(weight_g=180, metal=False)
        prediction = {"class": "plastic", "confidence": 0.85}
        self.cycle.pending = {
            "id": 1,
            "options": ["plastic", "glass"],
            "reading": reading,
            "prediction": prediction,
        }
        self.fake.holding = True

        # Browser answers before run_cycle_worker reaches record_result().
        response = self.client.post("/api/answer", json={"id": 1, "class": "glass"})
        self.assertEqual(response.status_code, 200)

        record_result(self.app, {
            "id": 1,
            "prediction": prediction,
            "decision": Decision("ask", reason="weight", options=["plastic", "glass"]),
            "reading": reading,
            "image": Image.new("RGB", (12, 12), "blue"),
            "timings_ms": {"total": 55.0},
        })

        items = self.client.get("/api/items?limit=5").json
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["action"], "sort")
        self.assertEqual(items[0]["final_class"], "glass")
        self.assertEqual(items[0]["bin"], 3)
        self.assertEqual(items[0]["reason"], "user")
        self.assertTrue(items[0]["user_corrected"])
        self.assertIsNotNone(items[0]["photo_url"])
        self.assertEqual(items[0]["timings_ms"], {"total": 55.0})

    def test_sqlite_persists_across_restart_without_id_collision(self):
        class UnsureClassifier:
            def predict(self, image):
                return {"class": "paper", "confidence": 0.48, "scores": {"paper": 0.48, "plastic": 0.37}}

        db_path = Path(self.tmp.name) / "recycling.db"

        # Session 1: one sorted item.
        db1 = Database(db_path)
        esp1 = FakeEsp()
        cycle1 = Cycle(EspBridge(esp1), FixedCamera(), FixedClassifier(), EventHub().publish)
        cycle1.bridge.wait_for("READY")
        app1 = create_app(cycle1, EventHub(), esp1, db=db1, captures_dir=self.captures_dir)
        esp1.drop_item(12)
        record_result(app1, cycle1.run_once(timeout=1.0))
        db1.close()

        # Session 2: fresh Cycle starts at id=1 again, but SQLite assigns id=2.
        db2 = Database(db_path)
        self.addCleanup(db2.close)
        esp2 = FakeEsp()
        cycle2 = Cycle(EspBridge(esp2), FixedCamera(), UnsureClassifier(), EventHub().publish)
        cycle2.bridge.wait_for("READY")
        app2 = create_app(cycle2, EventHub(), esp2, db=db2, captures_dir=self.captures_dir)
        client2 = app2.test_client()

        esp2.drop_item(14)
        record_result(app2, cycle2.run_once(timeout=1.0))
        answer_resp = client2.post("/api/answer", json={"id": 1, "class": "plastic"})
        self.assertEqual(answer_resp.status_code, 200)

        items = client2.get("/api/items?limit=10").json
        self.assertEqual([item["id"] for item in items], [2, 1])
        self.assertEqual(items[0]["final_class"], "plastic")
        self.assertEqual(items[1]["final_class"], "paper")
        stats = client2.get("/api/stats").json
        self.assertEqual(stats["total"], 2)
        self.assertEqual(stats["by_class"], {"paper": 1, "plastic": 1, "glass": 0, "metal": 0})
        self.assertEqual(stats["corrected"], 1)

    def test_double_tap_on_the_answer_sorts_once(self):
        class SlowEsp(FakeEsp):
            def write_line(self, line):
                if line.startswith("SORT"):
                    time.sleep(0.2)     # a real conveyor needs time before DONE
                super().write_line(line)

        class UnsureClassifier:
            def predict(self, image):
                return {"class": "paper", "confidence": 0.48, "scores": {"paper": 0.48, "plastic": 0.37}}

        esp = SlowEsp()
        cycle = Cycle(EspBridge(esp), FixedCamera(), UnsureClassifier(), sort_timeout=1.0)
        cycle.bridge.wait_for("READY")
        db = Database(":memory:")
        self.addCleanup(db.close)
        app = create_app(cycle, EventHub(), esp, UploadedImageCamera(), db=db, captures_dir=self.captures_dir)
        esp.drop_item(8)
        record_result(app, cycle.run_once(timeout=1.0))

        codes = []

        def tap():
            with app.test_client() as client:
                codes.append(client.post("/api/answer", json={"id": 1, "class": "plastic"}).status_code)

        taps = [threading.Thread(target=tap) for _ in range(2)]
        for t in taps:
            t.start()
        for t in taps:
            t.join()
        self.assertEqual(sorted(codes), [200, 409])
        self.assertEqual(esp.sorted_bins, [2])

    def test_worker_keeps_sorting_when_the_database_fails(self):
        locked = mock.patch.object(self.db, "add_item", side_effect=sqlite3.OperationalError("database is locked"))
        stop = threading.Event()
        worker = threading.Thread(target=run_cycle_worker, args=(self.app, stop))
        self.addCleanup(worker.join, 2)
        self.addCleanup(stop.set)

        with locked as add_item, self.assertLogs("app.server", "ERROR"):
            worker.start()
            self.fake.drop_item(8)
            self.assertTrue(wait_until(lambda: add_item.called))
            self.fake.drop_item(9)
            self.assertTrue(wait_until(lambda: add_item.call_count == 2))
        self.assertTrue(worker.is_alive())

        self.fake.drop_item(10)     # the database works again
        self.assertTrue(wait_until(lambda: self.db.stats()["total"] == 1))
        self.assertEqual(self.fake.sorted_bins, [1, 1, 1])

    def test_answer_succeeds_when_the_database_fails(self):
        self.cycle.pending = {
            "id": 1,
            "options": ["paper", "plastic"],
            "reading": Reading(weight_g=12, metal=False),
            "prediction": {"class": "paper", "confidence": 0.48},
        }
        self.fake.holding = True
        locked = mock.patch.object(self.db, "add_item", side_effect=sqlite3.OperationalError("database is locked"))
        with locked, self.assertLogs("app.server", "ERROR"):
            response = self.client.post("/api/answer", json={"id": 1, "class": "plastic"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.fake.sorted_bins, [2])

    def test_invalid_demo_upload_is_rejected(self):
        response = self.client.post(
            "/api/demo-item",
            data={
                "image": (io.BytesIO(b"not an image"), "waste.png"),
                "weight_g": "25",
                "metal": "false",
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 400)

    def test_worker_waits_while_user_answer_is_pending(self):
        started = threading.Event()

        class PausingCycle:
            pending = None
            calls = 0

            def run_once(self, timeout=None):
                self.calls += 1
                self.pending = {"id": self.calls}
                started.set()
                return {"id": None}

        cycle = PausingCycle()
        db = Database(":memory:")
        self.addCleanup(db.close)
        app = create_app(cycle, EventHub(), db=db, captures_dir=self.captures_dir)
        stop = threading.Event()
        worker = threading.Thread(target=run_cycle_worker, args=(app, stop))
        worker.start()
        self.assertTrue(started.wait(1))
        time.sleep(0.1)
        self.assertEqual(cycle.calls, 1)
        stop.set()
        worker.join(timeout=1)
        self.assertFalse(worker.is_alive())


if __name__ == "__main__":
    unittest.main()
