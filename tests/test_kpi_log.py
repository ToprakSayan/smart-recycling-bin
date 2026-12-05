import contextlib
import io
import os
import tempfile
import unittest

from app.kpi_log import read_rows, report, summarize


class KpiFromTheDemo(unittest.TestCase):
    def test_demo_log_gives_the_expected_kpis(self):
        from app import demo_cycle

        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "demo.csv")
            with contextlib.redirect_stdout(io.StringIO()):     # keep the test output clean
                demo_cycle.main(["--log", path])
            s = summarize(read_rows(path))
            text = report(path)

        self.assertEqual(s["items"], 6)
        self.assertEqual(s["sorting_accuracy"], 1.0)        # every item ends up right
        self.assertAlmostEqual(s["ai_accuracy"], 4 / 6)     # the can and the clear bottle fool the AI
        self.assertEqual(s["under_target"], 1.0)
        self.assertEqual(s["asked_user"], 1)
        self.assertEqual(s["errors"], 0)
        self.assertIn("Sorting accuracy:   100%", text)


if __name__ == "__main__":
    unittest.main()
