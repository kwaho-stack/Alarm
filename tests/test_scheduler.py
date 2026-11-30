import datetime as dt
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import scheduler as sc  # noqa: E402

MON = dt.datetime(2026, 11, 30)   # 월요일
SAT = dt.datetime(2026, 12, 5)    # 토요일


class T(unittest.TestCase):
    def setUp(self):
        self.cfg = sc.default_config()

    def test_defaults(self):
        self.assertEqual(self.cfg["weekday"]["minute"], 5)
        self.assertEqual(self.cfg["weekday"]["hours"], [18, 19, 20, 21, 22, 23])
        self.assertEqual(self.cfg["url"], sc.DEFAULT_URL)

    def test_weekday_fires_at_minute(self):
        self.assertIsNone(sc.due_slot(self.cfg, MON.replace(hour=19, minute=4, second=59), set()))
        at = sc.due_slot(self.cfg, MON.replace(hour=19, minute=5, second=2), set())
        self.assertEqual(at, MON.replace(hour=19, minute=5))

    def test_weekday_not_outside_hours(self):
        self.assertIsNone(sc.due_slot(self.cfg, MON.replace(hour=17, minute=5, second=1), set()))
        self.assertIsNone(sc.due_slot(self.cfg, MON.replace(hour=9, minute=5, second=1), set()))

    def test_once_only(self):
        now = MON.replace(hour=20, minute=6)
        at = sc.due_slot(self.cfg, now, set())
        self.assertIsNotNone(at)
        self.assertIsNone(sc.due_slot(self.cfg, now, {sc.slot_key(at)}))

    def test_grace_window(self):
        self.assertIsNotNone(sc.due_slot(self.cfg, MON.replace(hour=21, minute=14), set()))
        self.assertIsNone(sc.due_slot(self.cfg, MON.replace(hour=21, minute=16), set()))

    def test_unchecked_hour_and_disabled(self):
        self.cfg["weekday"]["hours"] = [18, 20]
        self.assertIsNone(sc.due_slot(self.cfg, MON.replace(hour=19, minute=5), set()))
        self.cfg["weekday"]["enabled"] = False
        self.assertIsNone(sc.due_slot(self.cfg, MON.replace(hour=20, minute=5), set()))

    def test_custom_minute(self):
        self.cfg["weekday"]["minute"] = 30
        self.assertIsNone(sc.due_slot(self.cfg, MON.replace(hour=19, minute=5), set()))
        self.assertIsNotNone(sc.due_slot(self.cfg, MON.replace(hour=19, minute=30), set()))

    def test_weekend_uses_weekend_schedule(self):
        self.cfg["weekend"]["hours"] = [10]
        self.cfg["weekend"]["minute"] = 0
        self.assertIsNotNone(sc.due_slot(self.cfg, SAT.replace(hour=10, minute=1), set()))
        self.assertIsNone(sc.due_slot(self.cfg, SAT.replace(hour=19, minute=5), set()))
        self.cfg["weekend"]["enabled"] = False
        self.assertIsNone(sc.due_slot(self.cfg, SAT.replace(hour=10, minute=1), set()))

    def test_midnight_grace(self):
        self.cfg["weekday"]["minute"] = 55
        now = dt.datetime(2026, 12, 1, 0, 2)   # 화 00:02 → 월 23:55 유예 내
        self.assertEqual(sc.due_slot(self.cfg, now, set()), MON.replace(hour=23, minute=55))

    def test_next_slot(self):
        self.assertEqual(sc.next_slot(self.cfg, MON.replace(hour=19, minute=5)), MON.replace(hour=20, minute=5))
        fri_late = dt.datetime(2026, 12, 4, 23, 30)
        self.assertEqual(sc.next_slot(self.cfg, fri_late), SAT.replace(hour=18, minute=5))

    def test_normalize(self):
        c = sc.normalize({"weekday": {"minute": 99, "hours": [3, 18, "19", "x"]}, "url": "  "})
        self.assertEqual(c["weekday"]["minute"], 59)
        self.assertEqual(c["weekday"]["hours"], [18, 19])   # 평일은 18~23 만 허용
        self.assertEqual(c["url"], sc.DEFAULT_URL)
        self.assertEqual(sc.normalize(None), sc.default_config())

    def test_store_and_tick_persist(self):
        with tempfile.TemporaryDirectory() as d:
            st = sc.Store(d)
            fired = []
            s = sc.Scheduler(st, lambda at, cfg: fired.append(at))
            now = MON.replace(hour=18, minute=6)
            self.assertEqual(s.tick(now), MON.replace(hour=18, minute=5))
            self.assertIsNone(s.tick(now))
            # 재시작해도 중복 발화 없음
            s2 = sc.Scheduler(sc.Store(d), lambda at, cfg: fired.append(at))
            self.assertIsNone(s2.tick(now))
            self.assertEqual(len(fired), 1)
            st.set({"weekday": {"minute": 7}})
            self.assertEqual(sc.Store(d).get()["weekday"]["minute"], 7)


if __name__ == "__main__":
    unittest.main()
