import io
import threading
import time
import unittest

from PIL import Image

from app.camera import UploadedImageCamera
from app.cycle import Cycle
from app.decision import Decision
from app.esp_bridge import EspBridge, Reading
from app.fake_esp import FakeEsp
from app.server import EventHub, create_app, record_result, run_cycle_worker


class FixedCamera:
    def capture(self):
        return "photo"


class FixedClassifier:
    def predict(self, image):
        return {"class": "paper", "confidence": 0.9, "scores": {"paper": 0.9}}


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.fake = FakeEsp()
        self.upload_camera = UploadedImageCamera()
        self.events = EventHub()
        self.cycle = Cycle(EspBridge(self.fake), FixedCamera(), FixedClassifier(), self.events.publish)
        self.cycle.bridge.wait_for("READY")
        self.app = create_app(self.cycle, self.events, self.fake, self.upload_camera)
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
        self.cycle.pending = {
            "id": 7,
            "options": ["paper", "plastic"],
            "reading": Reading(weight_g=25, metal=False),
            "prediction": {"confidence": 0.5},
        }
        self.fake.holding = True
        self.app.config["ITEMS"].append({"id": 7, "class": "paper", "action": "ask"})
        response = self.client.post("/api/answer", json={"id": 7, "class": "plastic"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["bin"], 2)
        self.assertEqual(self.app.config["ITEMS"][0]["final_class"], "plastic")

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
        app = create_app(cycle, EventHub(), esp, UploadedImageCamera())
        esp.drop_item(8)
        cycle.run_once(timeout=1.0)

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
        app = create_app(cycle, EventHub())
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
