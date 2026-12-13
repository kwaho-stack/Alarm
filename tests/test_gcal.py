import base64
import datetime
import os
import sys
import tempfile
import unittest
import urllib.parse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import cloud  # noqa: E402
import gcal  # noqa: E402
import scheduler  # noqa: E402


class FakeGoogle:
    """구글 캘린더(기본 캘린더) 일정 목록 · 반복 회차 · 토큰 돌려주기만 흉내(메모리)."""

    def __init__(self):
        self.ev = {}          # id → 일정
        self.inst = {}        # 반복 id → 회차 목록
        self.calls = []

    def put(self, gid, **kw):
        self.ev[gid] = dict(kw, id=gid, status=kw.get("status", "confirmed"))

    def __call__(self, method, url, body=None, token=None, form=False, timeout=20):
        self.calls.append((method, url.split("?")[0]))
        if url.startswith(gcal.TOKEN_URL):
            return {"access_token": "at", "expires_in": 3600, "scope": gcal.SCOPE}
        if url.startswith(gcal.REVOKE_URL):
            return {}
        assert token == "at" and method == "GET"
        u = urllib.parse.urlsplit(url)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        base = urllib.parse.urlsplit(gcal.API).path
        if u.path == base:
            assert q["singleEvents"] == "false" and "timeMin" in q
            return {"items": list(self.ev.values())}
        gid = urllib.parse.unquote(u.path[len(base) + 1:].rsplit("/", 1)[0])
        return {"items": self.inst.get(gid, [])}


def local(s):
    """이 PC 시간대 기준 시각을 구글 모양(오프셋 붙은 문자열)으로 — 시간대를 못 바꾸는 Windows 에서도 같게."""
    return datetime.datetime.fromisoformat(s).astimezone().isoformat()


def find(evs, eid):
    for b, lst in evs.items():
        for e in lst:
            if e["id"] == eid:
                return b, e
    return None, None


class GImportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["LOCALAPPDATA"] = self.tmp.name
        self.g = FakeGoogle()
        self.c = cloud.Cloud()
        self.gi = gcal.GImport(self.c)
        self.gi.http = self.g
        self.changes = 0
        self.gi.on_change = lambda: setattr(self, "changes", self.changes + 1)

    def tearDown(self):
        self.tmp.cleanup()

    def test_ids_same_everywhere(self):
        # 폰 · 웹도 "g" + sha1(구글 번호) 앞 16자
        self.assertEqual(gcal.app_id_for("abc123"), "g6367c48dd193d56e")
        old = "gdk" + base64.b32hexencode(b"mk3x9z-abc").decode().lower().rstrip("=")
        self.assertTrue(gcal._old_copy(old))
        self.assertFalse(gcal._old_copy("abcdef123"))

    def test_rrule(self):
        d = datetime.date(2025, 3, 4)   # 화요일
        self.assertEqual(gcal.parse_rrule(None, d), ("", [], True))
        self.assertEqual(gcal.parse_rrule(["RRULE:FREQ=DAILY"], d), ("weekly", list(range(7)), True))
        self.assertEqual(gcal.parse_rrule(["RRULE:FREQ=WEEKLY;BYDAY=TU,TH"], d), ("weekly", [2, 4], True))
        self.assertEqual(gcal.parse_rrule(["RRULE:FREQ=WEEKLY;WKST=SU"], d), ("weekly", [2], True))
        self.assertEqual(gcal.parse_rrule(["RRULE:FREQ=MONTHLY;BYMONTHDAY=4"], d), ("monthly", [], True))
        self.assertEqual(gcal.parse_rrule(["RRULE:FREQ=YEARLY"], d), ("yearly", [], True))
        for r in ("RRULE:FREQ=WEEKLY;INTERVAL=2;BYDAY=TU", "RRULE:FREQ=DAILY;COUNT=5",
                  "RRULE:FREQ=WEEKLY;UNTIL=20250401T000000Z", "RRULE:FREQ=MONTHLY;BYDAY=2TU",
                  "RRULE:FREQ=MONTHLY;BYMONTHDAY=15"):
            self.assertFalse(gcal.parse_rrule([r], d)[2], r)

    def test_convert(self):
        c, ok = gcal.from_google({"summary": " 회의 ", "colorId": "9",
                                  "start": {"dateTime": local("2025-03-04T07:00:00")},
                                  "end": {"dateTime": local("2025-03-04T08:30:00")},
                                  "reminders": {"useDefault": False, "overrides": [{"method": "popup", "minutes": 12}]}})
        self.assertTrue(ok)
        self.assertEqual((c["base"], c["title"], c["color"], c["time"], c["etime"], c["alarm"], c["before"]),
                         ("2025-03-04", "회의", "blue", "07:00", "08:30", True, 10))
        c, _ = gcal.from_google({"summary": "여행", "start": {"date": "2025-03-04"}, "end": {"date": "2025-03-07"}})
        self.assertEqual((c["time"], c["end"]), ("", "2025-03-06"))
        c, _ = gcal.from_google({"summary": "밤샘", "start": {"dateTime": local("2025-03-04T22:00:00")},
                                 "end": {"dateTime": local("2025-03-05T00:00:00")}})
        self.assertEqual((c["end"], c["etime"]), ("", "23:59"))

    def test_import_adds_once(self):
        self.g.put("a1", summary="회의", start={"dateTime": local("2025-03-04T07:00:00")},
                   end={"dateTime": local("2025-03-04T08:00:00")})
        self.g.put("a2", summary="수영", start={"date": "2025-03-04"}, end={"date": "2025-03-05"},
                   recurrence=["RRULE:FREQ=WEEKLY;BYDAY=TU,TH"])
        self.g.put("a3", summary="지운 것", status="cancelled", start={"date": "2025-03-04"}, end={"date": "2025-03-05"})
        self.g.put("a2_2025", summary="한 회차만 바꿈", recurringEventId="a2",
                   start={"date": "2025-03-06"}, end={"date": "2025-03-07"})
        old = "gdk" + base64.b32hexencode(b"e1").decode().lower().rstrip("=")
        self.g.put(old, summary="예전 연동 복사본", start={"date": "2025-03-04"}, end={"date": "2025-03-05"})
        scheduler.save_events({"2025-03-01": [{"id": "e1", "title": "내 일정"}]})
        self.assertEqual(self.gi.import_with("at"), 2)
        evs = scheduler.load_events()
        b, e = find(evs, gcal.app_id_for("a1"))
        self.assertEqual((b, e["title"], e["gid"], e["etime"]), ("2025-03-04", "회의", "a1", "08:00"))
        b, e = find(evs, gcal.app_id_for("a2"))
        self.assertEqual((e["repeat"], e["days"]), ("weekly", [2, 4]))
        self.assertEqual(sum(len(v) for v in evs.values()), 3)
        self.assertEqual(self.changes, 1)
        # 다시 눌러도 그대로 · 새로 생긴 것만
        self.assertEqual(self.gi.import_with("at"), 0)
        self.g.put("a4", summary="새 일정", start={"date": "2025-04-01"}, end={"date": "2025-04-02"})
        self.assertEqual(self.gi.import_with("at"), 1)
        self.assertEqual(sum(len(v) for v in scheduler.load_events().values()), 4)

    def test_deleted_after_import_stays_deleted(self):
        self.g.put("a1", summary="회의", start={"date": "2025-03-04"}, end={"date": "2025-03-05"})
        self.assertEqual(self.gi.import_with("at"), 1)
        scheduler.save_events({})
        self.assertEqual(self.gi.import_with("at"), 0)
        self.assertEqual(scheduler.load_events(), {})

    def test_complex_repeat_becomes_instances(self):
        self.g.put("r1", summary="격주 회의", start={"dateTime": local("2025-03-04T09:00:00")},
                   end={"dateTime": local("2025-03-04T10:00:00")}, recurrence=["RRULE:FREQ=WEEKLY;INTERVAL=2"])
        self.g.inst["r1"] = [
            {"id": "r1_20250304", "summary": "격주 회의", "recurringEventId": "r1",
             "start": {"dateTime": local("2025-03-04T09:00:00")}, "end": {"dateTime": local("2025-03-04T10:00:00")}},
            {"id": "r1_20250318", "summary": "격주 회의", "recurringEventId": "r1", "status": "cancelled",
             "start": {"dateTime": local("2025-03-18T09:00:00")}, "end": {"dateTime": local("2025-03-18T10:00:00")}},
            {"id": "r1_20250401", "summary": "격주 회의(장소 바뀜)", "recurringEventId": "r1",
             "start": {"dateTime": local("2025-04-01T11:00:00")}, "end": {"dateTime": local("2025-04-01T12:00:00")}},
        ]
        self.assertEqual(self.gi.import_with("at"), 2)
        evs = scheduler.load_events()
        self.assertEqual(sorted(evs), ["2025-03-04", "2025-04-01"])
        self.assertEqual(find(evs, gcal.app_id_for("r1_20250401"))[1]["time"], "11:00")
        self.assertEqual(find(evs, gcal.app_id_for("r1_20250304"))[1]["repeat"], "")

    def test_run_revokes_and_reports(self):
        seen = []
        self.gi.on_status = seen.append
        self.g.put("a1", summary="회의", start={"date": "2025-03-04"}, end={"date": "2025-03-05"})
        info = self.gi.run("at")
        self.assertEqual(info["status"]["state"], "done")
        self.assertEqual(info["status"]["n"], 1)
        self.assertIn(("POST", gcal.REVOKE_URL), self.g.calls)

        def boom(*a, **k):
            if a[1].startswith(gcal.REVOKE_URL):
                return {}
            raise cloud.CloudError("offline", "offline")
        self.gi.http = boom
        self.assertEqual(self.gi.run("at")["status"]["state"], "error")

    def test_forget_old_link(self):
        self.c._write("gcal.json", {"rt": cloud._protect(b"old"), "ev": {}})
        self.gi.forget_old_link()
        self.assertIsNone(self.c._read("gcal.json", None))
        self.assertIn(("POST", gcal.REVOKE_URL), self.g.calls)

    def test_not_configured(self):
        old = gcal.CLIENT_SECRET
        gcal.CLIENT_SECRET = ""
        try:
            self.assertEqual(self.gi.start(open_browser=False)["status"]["state"], "error")
        finally:
            gcal.CLIENT_SECRET = old


if __name__ == "__main__":
    unittest.main()
