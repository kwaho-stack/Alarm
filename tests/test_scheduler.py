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

    def test_public_holiday(self):
        self.assertTrue(sc.day_info(XMAS)["holiday"])
        self.assertTrue(sc.day_info(XMAS)["reason"])
        # 노동절은 공무원 근무일 → 평일
        self.assertFalse(sc.day_info(dt.datetime(2026, 5, 1))["holiday"])

    def test_weekday_evening_to_morning(self):
        # 평일: 18시 ~ 다음 날 08시(0~8시, 18~23시)
        self.assertEqual(sc.due_slot(5, MON.replace(hour=19, minute=5, second=3), set()), MON.replace(hour=19, minute=5))
        self.assertIsNone(sc.due_slot(5, MON.replace(hour=19, minute=4, second=59), set()))
        self.assertIsNone(sc.due_slot(5, MON.replace(hour=17, minute=5), set()))
        self.assertIsNone(sc.due_slot(5, MON.replace(hour=10, minute=5), set()))
        self.assertIsNone(sc.due_slot(5, MON.replace(hour=9, minute=5), set()))
        self.assertIsNotNone(sc.due_slot(5, MON.replace(hour=23, minute=5), set()))
        for h in (0, 3, 8):
            self.assertIsNotNone(sc.due_slot(5, MON.replace(hour=h, minute=6), set()), h)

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
        self.assertEqual(sc.next_slot(5, MON.replace(hour=23, minute=30)), dt.datetime(2026, 12, 1, 0, 5))
        self.assertEqual(sc.next_slot(5, dt.datetime(2026, 12, 1, 8, 10)), dt.datetime(2026, 12, 1, 18, 5))
        fri = dt.datetime(2026, 12, 4, 23, 30)
        self.assertEqual(sc.next_slot(5, fri), SAT.replace(hour=0, minute=5))

    def test_day_override(self):
        # '평일 전환/휴일 전환': 그날만 바뀌고, 다시 누르면 원래대로(기록도 지워짐), 다시 켜도 유지
        today = dt.datetime.combine(dt.date.today(), dt.time())
        raw = sc.day_info(today, raw=True)["holiday"]
        with tempfile.TemporaryDirectory() as d:
            st = sc.Store(d)
            try:
                self.assertEqual(st.toggle_day(today), not raw)
                self.assertEqual(sc.day_info(today)["holiday"], not raw)
                self.assertEqual(len(sc.slots_on(today, 5)), len(sc.HOLIDAY_HOURS if not raw else sc.WEEKDAY_HOURS))
                sc.Store(d)
                self.assertEqual(sc.day_info(today)["holiday"], not raw)
                self.assertEqual(st.toggle_day(today), raw)
                self.assertEqual(sc._OVERRIDE, {})
            finally:
                sc._OVERRIDE.clear()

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

    def test_enable_toggle(self):
        with tempfile.TemporaryDirectory() as d:
            st = sc.Store(d)
            fired = []
            s = sc.Scheduler(st, fired.append)
            s.set_enabled(False)
            self.assertIsNone(s.tick(MON.replace(hour=18, minute=6)))
            # 18:07 에 다시 켜도 18:05 알람이 뒤늦게 울리지 않음
            s.set_enabled(True, MON.replace(hour=18, minute=7))
            self.assertIsNone(s.tick(MON.replace(hour=18, minute=8)))
            self.assertEqual(s.tick(MON.replace(hour=19, minute=5, second=2)), MON.replace(hour=19, minute=5))
            s.set_enabled(False)
            self.assertFalse(sc.Store(d).get_enabled())
            self.assertEqual(fired, [MON.replace(hour=19, minute=5)])

    def test_ot_capacity(self):
        # 2026-12: 둘째 금요일 11일, 넷째 금요일 25일
        self.assertEqual(sc.ot_capacity(dt.date(2026, 12, 1))["hours"], (31 - 2) * 4)
        self.assertEqual(sc.ot_capacity(dt.date(2026, 12, 12)), {"days": 20, "excluded": 1, "usable": 19,
                                                                "hours": 76, "month": 12, "last_day": 31})
        self.assertEqual(sc.ot_capacity(dt.date(2026, 12, 31))["hours"], 4)
        self.assertEqual(sc.ot_capacity(dt.date(2027, 2, 1))["last_day"], 28)
        self.assertFalse(sc.is_2nd_or_4th_friday(dt.date(2026, 12, 4)))   # 첫째 금요일
        self.assertTrue(sc.is_2nd_or_4th_friday(dt.date(2026, 12, 25)))


if __name__ == "__main__":
    unittest.main()
