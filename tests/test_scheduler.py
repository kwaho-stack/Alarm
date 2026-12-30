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
            st.set_enabled(True)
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

    def test_first_run_is_off(self):
        # 처음 설치: 꺼짐 → 다시 켜도(다른 파일이 생겨도) 꺼짐 그대로, 켜면 켜진 채로 남음
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(sc.Store(d).get_enabled())
            open(os.path.join(d, "policy.json"), "w").close()
            self.assertFalse(sc.Store(d).get_enabled())
            sc.Store(d).set_enabled(True)
            self.assertTrue(sc.Store(d).get_enabled())
        # 전부터 쓰던 PC(켜짐 여부를 저장한 적 없음)는 쓰던 대로 켜짐
        for name, body in (("state.json", '{"fired": []}'), ("config.json", '{"minute": 7}')):
            with tempfile.TemporaryDirectory() as d:
                with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                    f.write(body)
                self.assertTrue(sc.Store(d).get_enabled())

    def test_enable_toggle(self):
        with tempfile.TemporaryDirectory() as d:
            st = sc.Store(d)
            st.set_enabled(True)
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

    def test_random(self):
        with tempfile.TemporaryDirectory() as d:
            st = sc.Store(d)
            st.set_enabled(True)
            fired = []
            s = sc.Scheduler(st, fired.append)
            s.set_random(True, MON.replace(hour=12))
            # 이틀(평일 → 평일)을 30초마다, 중간중간 껐다 켜며: 시간마다 정확히 1회, 0~55분
            now, end = MON.replace(hour=12), MON + dt.timedelta(days=2, hours=12)
            while now < end:
                if now.minute % 20 == 0 and now.second == 0:
                    s = sc.Scheduler(sc.Store(d), fired.append)
                at = s.tick(now)
                self.assertTrue(at is None or at == now)
                now += dt.timedelta(seconds=30)
            hours = [(MON + dt.timedelta(hours=h)) for h in range(12, 60)]
            want = [h for h in hours if h.hour in sc.WEEKDAY_HOURS]
            self.assertEqual([a.replace(minute=0) for a in fired], want)
            self.assertTrue(all(0 <= a.minute <= 55 for a in fired))
            self.assertGreater(len({a.minute for a in fired}), 10)
            self.assertTrue(sc.Store(d).get_random())

    def test_random_range(self):
        with tempfile.TemporaryDirectory() as d:
            st = sc.Store(d)
            st.set_enabled(True)
            st.set_random(True, MON)
            got = {st.pick(MON + dt.timedelta(hours=h)) for h in range(3000)}
            self.assertEqual(got, set(range(56)))

    def test_random_once_an_hour(self):
        with tempfile.TemporaryDirectory() as d:
            st = sc.Store(d)
            st.set_enabled(True)
            fired = []
            s = sc.Scheduler(st, fired.append)
            self.assertIsNotNone(s.tick(MON.replace(hour=18, minute=5)))
            # 이번 시간에 이미 작동했으면 랜덤을 켜도 이번 시간엔 또 작동하지 않음
            for m in range(6, 60):
                if m == 6:
                    s.set_random(True, MON.replace(hour=18, minute=6))
                self.assertIsNone(s.tick(MON.replace(hour=18, minute=m)))
            self.assertEqual(sc.next_slot(st.timing(), MON.replace(hour=18, minute=6), st.fired_snapshot()).hour, 19)
            # 잠자기로 앞 시각을 놓쳐도 가까운 두 시각이 잇달아 울리지 않음
            pick = lambda at: 55 if at.hour == 20 else 0
            self.assertEqual(sc.due_slot(pick, MON.replace(hour=21, minute=1), set()), MON.replace(hour=21))
            self.assertIsNone(sc.due_slot(pick, MON.replace(hour=21, minute=1), {"2026-11-30 21:00"}))

    def test_random_turn_on_off(self):
        # 시간 중간에 켜도 이번 시간을 건너뛰지 않음
        for m in (0, 20, 54):
            with tempfile.TemporaryDirectory() as d:
                st = sc.Store(d)
                st.set_enabled(True)
                st.set_minute(58)
                fired = []
                s = sc.Scheduler(st, fired.append)
                s.set_random(True, MON.replace(hour=18, minute=m))
                for k in range(m, 60):
                    s.tick(MON.replace(hour=18, minute=k))
                self.assertEqual(len(fired), 1, m)
                self.assertGreater(fired[0].minute, m - 1)
                # 끄면 정해 둔 분으로, 이번 시간에 이미 작동했으면 또 울리지 않음
                st.set_minute(5)
                s.set_random(False, MON.replace(hour=18, minute=12))
                self.assertIsNone(s.tick(MON.replace(hour=18, minute=12)))
                self.assertEqual(s.tick(MON.replace(hour=19, minute=5)), MON.replace(hour=19, minute=5))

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
