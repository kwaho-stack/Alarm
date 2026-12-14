import datetime as dt
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import scheduler  # noqa: E402


class EventsTest(unittest.TestCase):
    def test_clean_lunar(self):
        out = scheduler.clean_lunar([
            {"id": "a", "title": " 할머니 생신 ", "color": "amber", "lm": 11, "ld": 3, "yearly": True, "ly": 2026},
            {"id": "b", "title": "고사", "lm": "10", "ld": 25, "yearly": False, "ly": 2026, "color": "<x>"},
            {"id": "c", "title": "해 없음", "lm": 1, "ld": 1, "yearly": False},        # 한 번만인데 해가 없으면 버림
            {"id": "d", "title": "잘못된 날", "lm": 13, "ld": 1, "yearly": True},
            {"id": "e", "title": "", "lm": 1, "ld": 1, "yearly": True},
            "not a dict",
        ])
        self.assertEqual(out, [
            {"id": "a", "title": "할머니 생신", "color": "amber", "lm": 11, "ld": 3, "yearly": True},
            {"id": "b", "title": "고사", "color": "", "lm": 10, "ld": 25, "yearly": False, "ly": 2026},
        ])
        self.assertEqual(scheduler.clean_lunar({"x": 1}), [])

    def test_lunar_roundtrip(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(scheduler, "data_dir", return_value=d):
            self.assertEqual(scheduler.load_lunar(), [])
            self.assertTrue(scheduler.save_lunar([{"id": "a", "title": "제사", "lm": 3, "ld": 30, "yearly": True}]))
            self.assertEqual(scheduler.load_lunar(), [{"id": "a", "title": "제사", "color": "", "lm": 3, "ld": 30, "yearly": True}])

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
                                                "time": "", "repeat": "", "alarm": False, "before": 0,
                                                "end": "", "days": []})
        self.assertEqual(len(out["2026-12-11"]), 2)
        self.assertEqual(len(out["2026-12-11"][1]["title"]), 40)
        self.assertEqual(out["2026-12-11"][1]["color"], "")
        self.assertEqual(scheduler.clean_events(None), {})

    def test_clean_memo(self):
        out = scheduler.clean_events({"2026-12-01": [
            {"id": "a", "title": "수영", "memo": "수경\n3번 레인"},
            {"id": "b", "title": "빈 메모", "memo": "  \n "},
            {"id": "c", "title": "긴 메모", "memo": "가" * 1200},
        ]})["2026-12-01"]
        self.assertEqual(out[0]["memo"], "수경\n3번 레인")
        self.assertNotIn("memo", out[1])          # 비어 있으면 칸 없음
        self.assertEqual(len(out[2]["memo"]), 1000)

    def test_clean_time_alarm(self):
        out = scheduler.clean_events({"2026-12-11": [
            {"id": "a", "title": "보고", "time": "14:00", "alarm": True, "before": 10, "repeat": "weekly", "color": "red"},
            {"id": "b", "title": "종일 알림", "time": "", "alarm": True},          # 시간 없으면 알림 없음
            {"id": "c", "title": "잘못된 값", "time": "25:00", "before": 7, "repeat": "daily"},
        ]})["2026-12-11"]
        self.assertEqual(out[0], {"id": "a", "title": "보고", "color": "red", "time": "14:00",
                                  "repeat": "weekly", "alarm": True, "before": 10, "end": "", "days": []})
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

    def test_clean_span_days(self):
        out = scheduler.clean_events({"2026-12-08": [
            {"id": "a", "title": "교육", "end": "2026-12-10"},
            {"id": "b", "title": "끝이 앞", "end": "2026-12-01"},                   # 시작보다 앞 → 하루짜리
            {"id": "c", "title": "요일", "repeat": "weekly", "days": [3, 1, 1, 9, "x"]},
            {"id": "d", "title": "요일 무시", "repeat": "", "days": [1]},
            {"id": "e", "title": "매년", "repeat": "yearly"},
        ]})["2026-12-08"]
        self.assertEqual(out[0]["end"], "2026-12-10")
        self.assertEqual(out[1]["end"], "")
        self.assertEqual(out[2]["days"], [1, 3])
        self.assertEqual(out[3]["days"], [])
        self.assertEqual(out[4]["repeat"], "yearly")

    def test_occurrences_span_and_repeat(self):
        ev = scheduler.clean_events({
            "2026-12-08": [{"id": "s", "title": "교육", "end": "2026-12-10"}],                        # 화~목
            "2026-12-07": [{"id": "w", "title": "월·수", "repeat": "weekly", "days": [1, 3]}],      # 월요일 시작
            "2026-12-09": [{"id": "y", "title": "기념일", "repeat": "yearly", "end": "2026-12-10"}],
            "2026-12-15": [{"id": "m", "title": "매월 이틀", "repeat": "monthly", "end": "2026-12-16"}],
        })
        ids = lambda d: [e["id"] for _b, e in scheduler.occurrences(ev, d)]
        self.assertEqual(ids(dt.date(2026, 12, 7)), ["w"])
        self.assertEqual(sorted(ids(dt.date(2026, 12, 9))), ["s", "w", "y"])
        self.assertEqual(ids(dt.date(2026, 12, 11)), [])
        self.assertEqual(ids(dt.date(2026, 12, 14)), ["w"])          # 다음 주 월요일
        self.assertEqual(ids(dt.date(2026, 12, 15)), ["m"])          # 화요일: 매주(월·수)는 없음
        self.assertEqual(ids(dt.date(2027, 1, 16)), ["m"])           # 매월 15~16일
        self.assertEqual(sorted(ids(dt.date(2027, 12, 10))), ["y"])  # 매년 12/9~12/10
        self.assertEqual(ids(dt.date(2027, 12, 11)), [])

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
