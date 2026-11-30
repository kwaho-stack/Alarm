import datetime as dt
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import scheduler as sc  # noqa: E402

MON = dt.datetime(2026, 11, 30)   # 월요일(평일)
SAT = dt.datetime(2026, 12, 5)    # 토요일
XMAS = dt.datetime(2026, 12, 25)  # 금요일 · 성탄절


class T(unittest.TestCase):
    def test_day_info(self):
        self.assertFalse(sc.day_info(MON)["holiday"])
        self.assertEqual(sc.day_info(SAT), {"holiday": True, "reason": "토요일"})

    @unittest.skipIf(sc._holidays_lib is None, "holidays 라이브러리 없음")
    def test_public_holiday(self):
        self.assertTrue(sc.day_info(XMAS)["holiday"])
        self.assertTrue(sc.day_info(XMAS)["reason"])
        # 노동절은 공무원 근무일 → 평일
        self.assertFalse(sc.day_info(dt.datetime(2026, 5, 1))["holiday"])

    def test_weekday_evening_only(self):
        self.assertEqual(sc.due_slot(5, MON.replace(hour=19, minute=5, second=3), set()), MON.replace(hour=19, minute=5))
        self.assertIsNone(sc.due_slot(5, MON.replace(hour=19, minute=4, second=59), set()))
        self.assertIsNone(sc.due_slot(5, MON.replace(hour=17, minute=5), set()))
        self.assertIsNone(sc.due_slot(5, MON.replace(hour=10, minute=5), set()))
        self.assertIsNotNone(sc.due_slot(5, MON.replace(hour=23, minute=5), set()))

    def test_holiday_every_hour(self):
        for h in (0, 9, 13, 18, 23):
            self.assertIsNotNone(sc.due_slot(5, SAT.replace(hour=h, minute=6), set()), h)

    def test_custom_minute_and_grace(self):
        self.assertIsNone(sc.due_slot(30, MON.replace(hour=19, minute=5), set()))
        self.assertIsNotNone(sc.due_slot(30, MON.replace(hour=19, minute=39), set()))
        self.assertIsNone(sc.due_slot(30, MON.replace(hour=19, minute=41), set()))

    def test_once_only(self):
        now = MON.replace(hour=20, minute=6)
        at = sc.due_slot(5, now, set())
        self.assertIsNone(sc.due_slot(5, now, {sc.slot_key(at)}))

    def test_next_slot(self):
        self.assertEqual(sc.next_slot(5, MON.replace(hour=9)), MON.replace(hour=18, minute=5))
        self.assertEqual(sc.next_slot(5, MON.replace(hour=23, minute=30)), dt.datetime(2026, 12, 1, 18, 5))
        fri = dt.datetime(2026, 12, 4, 23, 30)
        self.assertEqual(sc.next_slot(5, fri), SAT.replace(hour=0, minute=5))

    def test_store(self):
        with tempfile.TemporaryDirectory() as d:
            st = sc.Store(d)
            self.assertEqual(st.get_minute(), 5)
            self.assertEqual(st.set_minute(99), 59)
            self.assertEqual(sc.Store(d).get_minute(), 59)
            st.set_minute(5)
            fired = []
            s = sc.Scheduler(st, fired.append)
            now = MON.replace(hour=18, minute=6)
            self.assertEqual(s.tick(now), MON.replace(hour=18, minute=5))
            self.assertIsNone(s.tick(now))
            self.assertIsNone(sc.Scheduler(sc.Store(d), fired.append).tick(now))
            self.assertEqual(len(fired), 1)


if __name__ == "__main__":
    unittest.main()
