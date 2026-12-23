import sqlite3
import tempfile
import unittest
from pathlib import Path

from app.db import Database


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        self.addCleanup(self.db.close)

    def test_stats_count_sorted_held_pending_and_error_items(self):
        self.db.add_item("a.jpg", "plastic", 0.90, 25, False, action="sort", final_class="plastic", bin_no=2, reason="model")
        self.db.add_item("b.jpg", "paper", 0.80, 8, False, action="sort", final_class="paper", bin_no=1, reason="model")
        self.db.add_item("c.jpg", "other", 0.88, 5, False, action="hold", final_class="other", bin_no=None, reason="model")
        self.db.add_item("d.jpg", "paper", 0.48, 12, False, action="ask", final_class=None, bin_no=None, reason="low_confidence")
        self.db.add_item("e.jpg", "metal", 0.95, 18, True, action="error", error="sorting: no DONE from the ESP32")
        self.db.add_item(None, None, 0.0, None, None, action="error", error="camera: webcam unplugged")

        stats = self.db.stats()
        self.assertEqual(stats["total"], 6)
        self.assertEqual(stats["by_class"], {"paper": 1, "plastic": 1, "glass": 0, "metal": 0})
        self.assertEqual(stats["other"], 1)
        self.assertEqual(stats["errors"], 2)
        self.assertEqual(stats["corrected"], 0)

    def test_user_answer_tracks_correction_only_when_different_from_ai(self):
        first = self.db.add_item("a.jpg", "plastic", 0.55, 200, False, action="ask")
        second = self.db.add_item("b.jpg", "plastic", 0.55, 200, False, action="ask")

        self.assertTrue(self.db.update_final(first, "glass", 3, "user"))
        self.assertTrue(self.db.update_final(second, "plastic", 2, "user"))
        self.assertFalse(self.db.update_final(999, "glass", 3, "user"))

        self.assertEqual(self.db.stats()["corrected"], 1)
        self.assertEqual(self.db.stats()["by_class"]["glass"], 1)
        self.assertEqual(self.db.stats()["by_class"]["plastic"], 1)
        self.assertTrue(self.db.get_item(first)["user_corrected"])
        self.assertFalse(self.db.get_item(second)["user_corrected"])

    def test_latest_returns_newest_first_with_expected_types(self):
        self.db.add_item(
            "a.jpg", "plastic", 0.9, 25, False,
            action="sort", final_class="plastic", bin_no=2, reason="model",
            timings_ms={"total": 42.5},
        )
        self.db.add_item(
            None, None, None, None, None,
            action="error", error="camera: failed",
        )

        rows = self.db.latest(10)
        self.assertEqual([r["photo"] for r in rows], [None, "a.jpg"])
        self.assertIsNone(rows[0]["metal"])
        self.assertIsNone(rows[0]["class"])
        self.assertEqual(rows[0]["confidence"], 0.0)
        self.assertIs(rows[1]["metal"], False)
        self.assertEqual(rows[1]["class"], "plastic")
        self.assertEqual(rows[1]["timings_ms"], {"total": 42.5})

    def test_update_capture_preserves_finalized_decision(self):
        item_id = self.db.add_item(
            None, "paper", 0.48, 12, False,
            action="sort", final_class="plastic", bin_no=2, reason="user",
        )
        self.assertTrue(self.db.update_capture(item_id, photo="item1.jpg", timings_ms={"total": 91.0}))
        row = self.db.get_item(item_id)
        self.assertEqual(row["photo"], "item1.jpg")
        self.assertEqual(row["timings_ms"], {"total": 91.0})
        self.assertEqual(row["action"], "sort")
        self.assertEqual(row["final_class"], "plastic")
        self.assertTrue(row["user_corrected"])

    def test_persists_to_disk_and_creates_parent_directories(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db_path = Path(tmp.name) / "nested" / "recycling.db"

        db1 = Database(db_path)
        first_id = db1.add_item("first.jpg", "glass", 0.92, 210, False, action="sort", final_class="glass", bin_no=3, reason="model")
        db1.close()

        db2 = Database(db_path)
        self.addCleanup(db2.close)
        second_id = db2.add_item("second.jpg", "metal", 0.99, 15, True, action="sort", final_class="metal", bin_no=4, reason="metal_sensor")
        self.assertEqual((first_id, second_id), (1, 2))
        self.assertEqual(db2.stats()["total"], 2)
        self.assertEqual([r["id"] for r in db2.latest(10)], [2, 1])

    def test_writes_work_again_after_another_program_locked_the_database(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db_path = Path(tmp.name) / "recycling.db"
        db = Database(db_path)
        self.addCleanup(db.close)
        db._conn.execute("PRAGMA busy_timeout = 50")    # do not wait 5 s for the lock in a test
        first = db.add_item("a.jpg", "paper", 0.48, 12, False, action="ask")

        other = sqlite3.connect(db_path, isolation_level=None)
        self.addCleanup(other.close)
        other.execute("BEGIN IMMEDIATE")
        other.execute("UPDATE items SET weight_g = 13")
        with self.assertRaises(sqlite3.OperationalError):
            db.add_item("b.jpg", "glass", 0.9, 200, False, action="sort", final_class="glass", bin_no=3)
        with self.assertRaises(sqlite3.OperationalError):
            db.update_final(first, "plastic", 2, "user")
        self.assertEqual(db.stats()["total"], 1)        # the screen reads while the lock is held
        other.execute("COMMIT")

        self.assertTrue(db.update_final(first, "plastic", 2, "user"))
        db.add_item("c.jpg", "metal", 0.9, 15, True, action="sort", final_class="metal", bin_no=4)
        self.assertEqual(db.stats()["total"], 2)
        self.assertEqual(db.stats()["by_class"], {"paper": 0, "plastic": 1, "glass": 0, "metal": 1})


if __name__ == "__main__":
    unittest.main()
