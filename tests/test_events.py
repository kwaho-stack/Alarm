import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import scheduler  # noqa: E402


class EventsTest(unittest.TestCase):
    def test_clean(self):
        data = {
            "2026-12-11": [{"id": "a", "title": " 팀 회식 ", "color": "green"},
                           {"id": "b", "title": "", "color": "blue"},
                           {"id": "c", "title": "x" * 99, "color": "<script>"}],
            "bad-key": [{"title": "무시"}],
            "2026-12-12": "not a list",
        }
        out = scheduler.clean_events(data)
        self.assertEqual(list(out), ["2026-12-11"])
        self.assertEqual(out["2026-12-11"][0], {"id": "a", "title": "팀 회식", "color": "green"})
        self.assertEqual(len(out["2026-12-11"]), 2)
        self.assertEqual(len(out["2026-12-11"][1]["title"]), 40)
        self.assertEqual(out["2026-12-11"][1]["color"], "")
        self.assertEqual(scheduler.clean_events(None), {})

    def test_save_load(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(scheduler, "data_dir", return_value=d):
            self.assertEqual(scheduler.load_events(), {})
            ev = {"2026-12-25": [{"id": "x1", "title": "가족 모임", "color": ""}]}
            self.assertTrue(scheduler.save_events(ev))
            self.assertEqual(scheduler.load_events(), ev)


if __name__ == "__main__":
    unittest.main()
