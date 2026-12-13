import datetime
import os
import sys
import tempfile
import time
import unittest
import urllib.parse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import cloud  # noqa: E402
import gcal  # noqa: E402
import scheduler  # noqa: E402


class FakeGoogle:
    """구글 캘린더(기본 캘린더) 일정 목록 · 추가 · 고치기 · 지우기 · 토큰만 흉내(메모리)."""

    def __init__(self):
        self.ev = {}        # id → 일정
        self.seq = 0
        self.calls = []

    def put(self, gid, **kw):
        self.seq += 1
        self.ev[gid] = dict(kw, id=gid, status=kw.get("status", "confirmed"), _seq=self.seq)

    def __call__(self, method, url, body=None, token=None, form=False, timeout=20):
        if url.startswith(gcal.TOKEN_URL):
            return {"access_token": "at", "expires_in": 3600}
        assert token == "at"
        u = urllib.parse.urlsplit(url)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        base = urllib.parse.urlsplit(gcal.API).path
        gid = urllib.parse.unquote(u.path[len(base) + 1:]) if u.path != base else None
        self.calls.append((method, gid))
        if method == "GET" and not gid:
            since = int(q["syncToken"]) if "syncToken" in q else 0
            items = [{k: v for k, v in e.items() if k != "_seq"} for e in self.ev.values() if e["_seq"] > since]
            if not since:
                items = [e for e in items if e["status"] != "cancelled"]
            return {"items": items, "nextSyncToken": str(self.seq), "timeZone": "Asia/Seoul"}
        if method == "GET":
            e = self.ev.get(gid)
            if not e:
                raise cloud.CloudError("not found", 404)
            return {k: v for k, v in e.items() if k != "_seq"}
        if method == "POST":
            if body["id"] in self.ev:
                raise cloud.CloudError("duplicate", 409)
            self.put(body["id"], **{k: v for k, v in body.items() if k != "id"})
            return self.ev[body["id"]]
        if method == "PATCH":
            e = self.ev.get(gid)
            if not e or e["status"] == "cancelled":
                raise cloud.CloudError("gone", 410)
            self.seq += 1
            e.update(body, _seq=self.seq)
            return e
        if method == "DELETE":
            e = self.ev.get(gid)
            if not e or e["status"] == "cancelled":
                raise cloud.CloudError("gone", 410)
            self.seq += 1
            e.update(status="cancelled", _seq=self.seq)
            return {}
        raise AssertionError((method, url))


def local(s):
    """이 PC 시간대 기준 시각을 구글 모양(오프셋 붙은 문자열)으로 — 시간대를 못 바꾸는 Windows 에서도 같게."""
    return datetime.datetime.fromisoformat(s).astimezone().isoformat()


def find(evs, eid):
    for b, lst in evs.items():
        for e in lst:
            if e["id"] == eid:
                return b, e
    return None, None


class GCalTest(unittest.TestCase):
    def setUp(self):
        self._tz = os.environ.get("TZ")
        os.environ["TZ"] = "Asia/Seoul"
        if hasattr(time, "tzset"):
            time.tzset()
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["LOCALAPPDATA"] = self.tmp.name
        self.g = FakeGoogle()
        self.c = cloud.Cloud()
        self.gc = gcal.GCal(self.c)
        self.gc.http = self.g
        self.changes = 0
        self.gc.on_change = lambda: setattr(self, "changes", self.changes + 1)
        self.gc._write({"email": "a@b.c", "rt": cloud._protect(b"rt"), "ev": {}})

    def tearDown(self):
        self.tmp.cleanup()
        if self._tz is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = self._tz
        if hasattr(time, "tzset"):
            time.tzset()

    def test_ids(self):
        for aid in ("e1", "mk3x9z-abc", "가나"):
            gid = gcal.gid_for(aid)
            self.assertRegex(gid, r"^[a-v0-9]{5,}$")
            self.assertEqual(gcal.app_id_from_gid(gid), aid)
            self.assertEqual(gcal.app_id_for(gid), aid)
        other = gcal.app_id_for("abc123googleid")
        self.assertTrue(other.startswith("g") and len(other) <= 24)
        self.assertEqual(other, gcal.app_id_for("abc123googleid"))

    def test_convert_roundtrip(self):
        g = {"id": "x1", "summary": "수영", "colorId": "9",
             "start": {"dateTime": local("2026-12-17T07:00")}, "end": {"dateTime": local("2026-12-17T08:30")},
             "recurrence": ["RRULE:FREQ=WEEKLY;BYDAY=TU,TH"],
             "reminders": {"useDefault": False, "overrides": [{"method": "popup", "minutes": 12}]}}
        c, dur = gcal.from_google(g)
        self.assertEqual((c["base"], c["time"], c["repeat"], c["days"], c["color"]), ("2026-12-17", "07:00", "weekly", [2, 4], "blue"))
        self.assertEqual((c["alarm"], c["before"], dur, c["etime"]), (True, 10, 90, "08:30"))
        full = gcal.to_google(c, "Asia/Seoul", dur)
        self.assertEqual(full["end"]["dateTime"], "2026-12-17T08:30:00")
        self.assertEqual(full["recurrence"], ["RRULE:FREQ=WEEKLY;BYDAY=TU,TH"])
        # 하루 종일 여러 날(구글 끝날은 다음 날)
        c, _ = gcal.from_google({"id": "x2", "summary": "여행", "start": {"date": "2026-12-17"}, "end": {"date": "2026-12-21"}})
        self.assertEqual((c["time"], c["end"]), ("", "2026-12-20"))
        self.assertEqual(gcal.to_google(c, "Asia/Seoul")["end"], {"date": "2026-12-21"})
        # 매일 → 매주 모든 요일
        c, _ = gcal.from_google({"id": "x3", "summary": "약", "start": {"date": "2026-12-17"}, "end": {"date": "2026-12-18"},
                                 "recurrence": ["RRULE:FREQ=DAILY"]})
        self.assertEqual((c["repeat"], c["days"]), ("weekly", list(range(7))))

    def test_first_sync_both_ways(self):
        scheduler.save_events({"2026-12-01": [{"id": "pc1", "title": "PC 일정", "time": "09:00"}]})
        self.g.put("goog1", summary="구글 일정", start={"date": "2026-12-02"}, end={"date": "2026-12-03"})
        info = self.gc.sync()
        self.assertEqual(info["status"]["state"], "ok", info)
        evs = scheduler.load_events()
        b, e = find(evs, gcal.app_id_for("goog1"))
        self.assertEqual((b, e["title"], e["gid"]), ("2026-12-02", "구글 일정", "goog1"))        # 받기(번호 기억)
        up = self.g.ev[gcal.gid_for("pc1")]
        self.assertEqual((up["summary"], up["start"]["dateTime"]), ("PC 일정", "2026-12-01T09:00:00"))  # 올리기
        self.assertEqual(self.changes, 1)
        # 바뀐 게 없으면 아무것도 안 올림
        n = len(self.g.calls)
        self.gc.sync()
        self.assertEqual([c for c in self.g.calls[n:] if c[0] != "GET"], [])
        self.assertEqual(self.changes, 1)

    def test_local_edit_patches_only_changed_fields(self):
        self.g.put("goog1", summary="회의", start={"dateTime": local("2026-12-02T10:00")},
                   end={"dateTime": local("2026-12-02T12:00")}, recurrence=["RRULE:FREQ=WEEKLY;BYDAY=WE;UNTIL=20270101"])
        self.gc.sync()
        evs = scheduler.load_events()
        b, e = find(evs, gcal.app_id_for("goog1"))
        self.assertEqual(e["etime"], "12:00")
        e["title"] = "회의(변경)"
        e["time"] = "11:00"
        scheduler.save_events(evs)
        self.gc.sync()
        g = self.g.ev["goog1"]
        self.assertEqual(g["summary"], "회의(변경)")
        self.assertEqual((g["start"]["dateTime"], g["end"]["dateTime"]), ("2026-12-02T11:00:00", "2026-12-02T12:00:00"))  # 끝 시간 그대로
        e["etime"] = "12:30"
        scheduler.save_events(evs)
        self.gc.sync()
        self.assertEqual(self.g.ev["goog1"]["end"]["dateTime"], "2026-12-02T12:30:00")
        self.assertIn("UNTIL", g["recurrence"][0])     # 반복은 안 건드렸으니 구글 것(끝날) 그대로

    def test_deletes_both_ways(self):
        scheduler.save_events({"2026-12-01": [{"id": "a", "title": "가"}, {"id": "b", "title": "나"}]})
        self.gc.sync()
        # 여기서 지움 → 구글에서도
        evs = scheduler.load_events()
        evs["2026-12-01"] = [e for e in evs["2026-12-01"] if e["id"] != "a"]
        scheduler.save_events(evs)
        self.gc.sync()
        self.assertEqual(self.g.ev[gcal.gid_for("a")]["status"], "cancelled")
        # 구글에서 지움 → 여기서도
        self.g.seq += 1
        self.g.ev[gcal.gid_for("b")].update(status="cancelled", _seq=self.g.seq)
        self.gc.sync()
        self.assertEqual(scheduler.load_events(), {})

    def test_remote_edit_wins(self):
        scheduler.save_events({"2026-12-01": [{"id": "a", "title": "가"}]})
        self.gc.sync()
        g = self.g.ev[gcal.gid_for("a")]
        self.g.seq += 1
        g.update(summary="가(구글에서)", start={"date": "2026-12-05"}, end={"date": "2026-12-06"}, _seq=self.g.seq)
        self.gc.sync()
        b, e = find(scheduler.load_events(), "a")
        self.assertEqual((b, e["title"]), ("2026-12-05", "가(구글에서)"))
        self.assertNotIn("gid", e)       # 곁두리에서 만든 일정은 번호를 따로 안 적음

    def test_other_device_already_uploaded(self):
        # 다른 기기가 이미 올린 일정이 계정 동기화로 들어옴 → 겹쳐 만들지 않고 구글 것을 따름
        self.g.put(gcal.gid_for("a"), summary="가(최신)", start={"date": "2026-12-01"}, end={"date": "2026-12-02"})
        self.gc._write(dict(self.gc._read(), sync=str(self.g.seq)))   # 이미 받은 것처럼
        scheduler.save_events({"2026-12-01": [{"id": "a", "title": "가"}]})
        self.gc.sync()
        self.assertEqual(len(self.g.ev), 1)
        self.assertEqual(find(scheduler.load_events(), "a")[1]["title"], "가(최신)")

    def test_mass_local_loss_does_not_wipe_google(self):
        scheduler.save_events({"2026-12-01": [{"id": f"e{i}", "title": f"일정{i}"} for i in range(8)]})
        self.gc.sync()
        scheduler.save_events({})                 # 파일이 비어 버림
        self.gc.sync()
        self.assertTrue(all(e["status"] == "confirmed" for e in self.g.ev.values()))
        self.gc.sync()                            # 다음엔 구글에서 다시 받아 옴
        self.assertEqual(sum(len(v) for v in scheduler.load_events().values()), 8)

    def test_etime_rules(self):
        ok = scheduler.clean_events({"2026-12-01": [{"id": "a", "title": "가", "time": "09:00", "etime": "10:30"}]})
        self.assertEqual(ok["2026-12-01"][0]["etime"], "10:30")
        for bad in ({"time": "09:00", "etime": "08:00"}, {"time": "", "etime": "10:00"}, {"time": "09:00", "etime": "25:00"}):
            c = scheduler.clean_events({"2026-12-01": [dict({"id": "a", "title": "가"}, **bad)]})
            self.assertNotIn("etime", c["2026-12-01"][0])
        # 여러 날이면 끝 시간이 시작보다 일러도 됨
        c = scheduler.clean_events({"2026-12-01": [{"id": "a", "title": "가", "time": "22:00", "etime": "02:00", "end": "2026-12-02"}]})
        self.assertEqual(c["2026-12-01"][0]["etime"], "02:00")
        self.assertNotIn("etime", cloud.canon_event("2026-12-01", {"id": "x", "title": "가", "time": "09:00"}))

    def test_gid_kept_in_cloud_canon(self):
        c = cloud.canon_event("2026-12-01", {"id": "x", "title": "가", "gid": "abc_123"})
        self.assertEqual(c["gid"], "abc_123")
        c = cloud.canon_event("2026-12-01", {"id": "x", "title": "가"})
        self.assertNotIn("gid", c)                # 예전 일정 모양은 그대로(다시 올리지 않음)

    def test_not_connected_is_noop(self):
        self.gc.disconnect()
        self.assertFalse(self.gc.info()["connected"])
        self.gc.sync()
        self.assertEqual([c for c in self.g.calls if c[0] != "POST"], [])


if __name__ == "__main__":
    unittest.main()
