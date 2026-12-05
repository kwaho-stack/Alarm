import datetime as dt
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
        self.assertEqual(out["2026-12-11"][0], {"id": "a", "title": "팀 회식", "color": "green",
                                                "time": "", "repeat": "", "alarm": False, "before": 0})
        self.assertEqual(len(out["2026-12-11"]), 2)
        self.assertEqual(len(out["2026-12-11"][1]["title"]), 40)
        self.assertEqual(out["2026-12-11"][1]["color"], "")
        self.assertEqual(scheduler.clean_events(None), {})

    def test_clean_time_alarm(self):
        out = scheduler.clean_events({"2026-12-11": [
            {"id": "a", "title": "보고", "time": "14:00", "alarm": True, "before": 10, "repeat": "weekly", "color": "red"},
            {"id": "b", "title": "종일 알림", "time": "", "alarm": True},          # 시간 없으면 알림 없음
            {"id": "c", "title": "잘못된 값", "time": "25:00", "before": 7, "repeat": "daily"},
        ]})["2026-12-11"]
        self.assertEqual(out[0], {"id": "a", "title": "보고", "color": "red", "time": "14:00",
                                  "repeat": "weekly", "alarm": True, "before": 10})
        self.assertFalse(out[1]["alarm"])
        self.assertEqual((out[2]["time"], out[2]["before"], out[2]["repeat"]), ("", 0, ""))

    def test_occurrences_repeat(self):
        ev = scheduler.clean_events({
            "2026-12-02": [{"id": "w", "title": "주간 회의", "time": "10:00", "repeat": "weekly"}],   # 수요일
            "2026-11-16": [{"id": "m", "title": "월례 보고", "repeat": "monthly"}],
            "2026-12-16": [{"id": "x", "title": "그날만", "time": "09:00"}],
        })
        got = [(b, e["id"]) for b, e in scheduler.occurrences(ev, dt.date(2026, 12, 16))]
        self.assertEqual(got, [("2026-11-16", "m"), ("2026-12-16", "x"), ("2026-12-02", "w")])
        self.assertEqual(scheduler.occurrences(ev, dt.date(2026, 12, 1)), [])    # 반복은 시작일 이전엔 없음

    def test_due_events(self):
        ev = scheduler.clean_events({"2026-12-05": [
            {"id": "a", "title": "보고", "time": "14:00", "alarm": True, "before": 10},
            {"id": "b", "title": "알림 없음", "time": "14:00"},
        ]})
        now = dt.datetime(2026, 12, 5, 13, 49)
        self.assertEqual(scheduler.due_events(ev, now, set()), [])
        due = scheduler.due_events(ev, dt.datetime(2026, 12, 5, 13, 50, 20), set())
        self.assertEqual([d[2]["id"] for d in due], ["a"])
        self.assertEqual(due[0][3], dt.datetime(2026, 12, 5, 14, 0))
        self.assertEqual(scheduler.due_events(ev, dt.datetime(2026, 12, 5, 13, 51), {due[0][0]}), [])   # 한 번만
        self.assertEqual(scheduler.due_events(ev, dt.datetime(2026, 12, 5, 13, 54), set()), [])         # 3분 지나면 안 함

    def test_save_load(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(scheduler, "data_dir", return_value=d):
            self.assertEqual(scheduler.load_events(), {})
            ev = scheduler.clean_events({"2026-12-25": [{"id": "x1", "title": "가족 모임", "color": ""}]})
            self.assertTrue(scheduler.save_events(ev))
            self.assertEqual(scheduler.load_events(), ev)


if __name__ == "__main__":
    unittest.main()
