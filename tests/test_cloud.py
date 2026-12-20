import datetime as _dt
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import cloud  # noqa: E402
import scheduler  # noqa: E402


class FakeFirestore:
    """runQuery · commit · 토큰만 흉내 내는 가짜 서버(메모리)."""

    def __init__(self):
        self.docs = {}      # "events|id" → {"fields":…, "updateTime":…}
        self.clock = 1000
        self.reads = 0

    def now(self):
        self.clock += 1
        return _dt.datetime.fromtimestamp(self.clock, _dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

    def put(self, col, did, data, deleted=False):
        fields = {k: cloud.enc(v) for k, v in data.items()}
        fields["id"] = cloud.enc(did)
        fields["deleted"] = cloud.enc(deleted)
        t = self.now()
        fields["updatedAt"] = {"timestampValue": t}
        self.docs[col + "|" + did] = {"name": f"x/{col}/{did}", "fields": fields, "updateTime": t}

    def get(self, col, did):
        d = self.docs.get(col + "|" + did)
        return None if d is None else {k: cloud.dec(v) for k, v in d["fields"].items()}

    def __call__(self, method, url, body=None, token=None, form=False, timeout=20):
        if url.startswith(cloud.TOKEN_URL):
            return {"id_token": "idt", "refresh_token": body["refresh_token"], "expires_in": "3600", "user_id": "u1"}
        assert token == "idt"
        if url.endswith(":runQuery"):
            q = body["structuredQuery"]
            col = q["from"][0]["collectionId"]
            since = q.get("where", {}).get("fieldFilter", {}).get("value", {}).get("timestampValue")
            out = []
            for k, d in self.docs.items():
                if k.startswith(col + "|") and (not since or cloud._ts(d["fields"]["updatedAt"]["timestampValue"]) >= cloud._ts(since)):
                    out.append({"document": d})
                    self.reads += 1
            return out or [{"readTime": self.now()}]
        if url.endswith(":commit"):
            t = self.now()
            for w in body["writes"]:
                name = w["update"]["name"]
                col, did = name.split("/")[-2:]
                fields = dict(w["update"]["fields"])
                fields["updatedAt"] = {"timestampValue": t}
                self.docs[col + "|" + did] = {"name": name, "fields": fields, "updateTime": t}
            return {"commitTime": t}
        raise AssertionError(url)


class CloudTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["LOCALAPPDATA"] = self.tmp.name
        self.fs = FakeFirestore()
        self.c = cloud.Cloud()
        self.c.http = self.fs
        self.changes = 0
        self.c.on_change = lambda: setattr(self, "changes", self.changes + 1)
        self.c._write("account.json", {"uid": "u1", "email": "a@b.c", "name": "가", "rt": cloud._protect(b"rt1")})

    def tearDown(self):
        self.tmp.cleanup()

    def test_value_roundtrip(self):
        for v in ("가", 3, True, False, [1, 2], 2.5, None, {"a": [1, "b"]}):
            self.assertEqual(cloud.dec(cloud.enc(v)), v)

    def test_protect_roundtrip(self):
        self.assertEqual(cloud._unprotect(cloud._protect(b"secret")), b"secret")

    def test_first_sync_merges_both_ways(self):
        scheduler.save_events({"2026-12-01": [{"id": "pc1", "title": "PC 일정", "time": "09:00"}]})
        self.fs.put("events", "ph1", {"base": "2026-12-02", "title": "폰 일정", "color": "blue"})
        st = self.c.sync(first=True)
        self.assertEqual(st["sync"]["state"], "ok", st)
        self.assertEqual(st["sync"]["uploaded"], 1)
        ev = scheduler.load_events()
        self.assertEqual(ev["2026-12-02"][0]["title"], "폰 일정")              # 받기
        self.assertEqual(self.fs.get("events", "pc1")["title"], "PC 일정")    # 올리기
        self.assertEqual(self.fs.get("events", "pc1")["base"], "2026-12-01")
        self.assertEqual(self.changes, 1)
        # 바뀐 게 없으면 다시 올리지 않음
        before = dict(self.fs.docs)
        self.c.sync()
        self.assertEqual(self.fs.docs, before)

    def test_remote_delete_and_edit(self):
        scheduler.save_events({"2026-12-01": [{"id": "a", "title": "가"}, {"id": "b", "title": "나"}]})
        self.c.sync(first=True)
        self.fs.put("events", "a", {}, deleted=True)
        self.fs.put("events", "b", {"base": "2026-12-05", "title": "나(옮김)"})
        self.c.sync()
        ev = scheduler.load_events()
        self.assertNotIn("2026-12-01", ev)
        self.assertEqual(ev["2026-12-05"][0]["title"], "나(옮김)")

    def test_local_delete_becomes_tombstone(self):
        scheduler.save_lunar([{"id": "l1", "title": "생신", "lm": 11, "ld": 3, "yearly": True}])
        self.c.sync(first=True)
        self.assertEqual(self.fs.get("lunar", "l1")["lm"], 11)
        self.c.save_from_ui("lunar", [])
        self.c.sync()
        self.assertTrue(self.fs.get("lunar", "l1")["deleted"])

    def test_memos_sync_both_ways(self):
        self.c.load_for_ui("memos")
        self.c.save_from_ui("memos", {"items": [{"id": "m1", "title": "회의록", "body": "1. 예산\n2. 인사", "pin": 0, "at": 5}]})
        self.fs.put("memos", "m2", {"title": "", "body": "다른 PC 메모", "pin": 7, "at": 9})
        st = self.c.sync(first=True)
        self.assertEqual(st["sync"]["state"], "ok", st)
        self.assertEqual(self.fs.get("memos", "m1")["body"], "1. 예산\n2. 인사")      # 올리기
        got = {m["id"]: m for m in scheduler.load_memos()["items"]}
        self.assertEqual(got["m2"]["body"], "다른 PC 메모")                          # 받기
        self.assertEqual(got["m2"]["pin"], 7)
        self.assertEqual(self.changes, 1)
        # 이 PC 에서 지우면 서버엔 지움 표시, 서버에서 고치면 이 PC 에 반영
        self.c.load_for_ui("memos")
        self.c.save_from_ui("memos", {"items": [got["m2"]]})
        self.fs.put("memos", "m2", {"title": "제목", "body": "고침", "pin": 0, "at": 20})
        self.c.sync()
        self.assertTrue(self.fs.get("memos", "m1")["deleted"])
        self.assertEqual(scheduler.load_memos()["items"], [{"id": "m2", "title": "제목", "body": "고침", "pin": 0, "at": 20}])
        # 일정 파일은 건드리지 않음
        self.assertEqual(scheduler.load_events(), {})

    def test_clean_memos(self):
        out = scheduler.clean_memos({"items": [
            {"id": "a", "title": "가\n나", "body": "x" * 30000, "pin": "3", "at": -1},
            {"id": "a", "title": "중복"}, {"id": "b", "title": " ", "body": "\n"}, {"title": "id 없음"}, "x"]})
        self.assertEqual(len(out["items"]), 1)
        m = out["items"][0]
        self.assertEqual((m["title"], len(m["body"]), m["pin"], m["at"]), ("가 나", scheduler.MEMO_BODY, 3, 0))
        self.assertEqual(scheduler.clean_memos(None), {"items": []})

    def test_ui_save_merges_with_synced_change(self):
        scheduler.save_events({"2026-12-01": [{"id": "a", "title": "가"}]})
        self.c.sync(first=True)
        ui = self.c.load_for_ui("events")                         # 화면이 불러감
        self.fs.put("events", "p", {"base": "2026-12-03", "title": "폰에서 추가"})
        self.c.sync()                                             # 그사이 폰 일정이 들어옴
        ui["2026-12-09"] = [{"id": "n", "title": "PC에서 추가"}]  # 화면은 옛 내용에 추가해서 저장
        self.c.save_from_ui("events", ui)
        ev = scheduler.load_events()
        self.assertIn("2026-12-03", ev)                           # 폰 일정이 사라지지 않음
        self.assertIn("2026-12-09", ev)
        self.c.sync()
        self.assertFalse(self.fs.get("events", "p")["deleted"])
        self.assertEqual(self.fs.get("events", "n")["title"], "PC에서 추가")

    def test_web_style_doc_without_empty_fields(self):
        # 웹은 빈 값(end·days 등)을 안 보냄 → PC 는 검증된 모양으로 받고, 다시 올리지 않음
        self.fs.put("events", "w", {"base": "2026-12-04", "title": "웹", "alarm": False, "before": 0})
        self.c.sync(first=True)
        n = len(self.fs.docs)
        t = self.fs.docs["events|w"]["updateTime"]
        self.c.sync()
        self.assertEqual(len(self.fs.docs), n)
        self.assertEqual(self.fs.docs["events|w"]["updateTime"], t)

    def test_signed_out(self):
        self.c.logout()
        self.assertIsNone(self.c.account())
        self.assertIsNone(self.c.sync()["account"])


class LiveTest(unittest.TestCase):
    """실시간 연결: 응답 조각 풀기 · 알림 해석."""

    def test_chunks_split_and_utf16(self):
        a = json.dumps([[1, [{"x": "가😀"}]]], ensure_ascii=False)
        n = len(a.encode("utf-16-le")) // 2          # 서버가 세는 글자 수(UTF-16)
        text = f"{n}\n{a}14\n[[2,[\"noop\"]]]"
        ch = cloud._Chunks()
        out = []
        for i in range(0, len(text), 3):            # 아무 데서나 끊겨 와도
            out += ch.feed(text[i:i + 3])
        self.assertEqual(out, [[[1, [{"x": "가😀"}]]], [[2, ["noop"]]]])

    def st(self):
        return {"aid": 0, "current": set(), "targets": {2, 4}, "pending": False}

    def test_change_after_current(self):
        st = self.st()
        add = [[1, [{"targetChange": {"targetChangeType": "ADD", "targetIds": [2]}}]],
               [2, [{"targetChange": {"targetChangeType": "ADD", "targetIds": [4]}}]]]
        self.assertIsNone(cloud.listen_events(add, st))
        self.assertIsNone(cloud.listen_events([[3, [{"targetChange": {"targetChangeType": "CURRENT", "targetIds": [2, 4]}}]],
                                               [4, [{"targetChange": {"targetChangeType": "NO_CHANGE", "readTime": "x"}}]]], st))
        self.assertEqual(cloud.listen_events([[5, ["noop"]]], st), None)
        self.assertEqual(cloud.listen_events([[6, [{"documentChange": {"document": {}, "targetIds": [2]}}]]], st), "changed")
        self.assertEqual(st["aid"], 6)

    def test_initial_docs_sync_once_when_current(self):
        st = self.st()
        self.assertIsNone(cloud.listen_events([[1, [{"documentChange": {"targetIds": [2]}}]],
                                               [2, [{"targetChange": {"targetChangeType": "CURRENT", "targetIds": [2]}}]]], st))
        self.assertEqual(cloud.listen_events([[3, [{"targetChange": {"targetChangeType": "CURRENT", "targetIds": [4]}}]]], st), "changed")
        self.assertIsNone(cloud.listen_events([[4, ["noop"]]], st))

    def test_errors(self):
        self.assertEqual(cloud.listen_events([[1, {"__sm__": {"status": [{"error": {"code": 401}}]}}]], self.st()), "error")
        self.assertEqual(cloud.listen_events([[1, [{"targetChange": {"targetChangeType": "REMOVE", "cause": {"code": 7}}}]]], self.st()), "error")
        self.assertEqual(cloud.listen_events([[1, ["close"]]], self.st()), "close")

    def test_targets_query_since(self):
        t = cloud.listen_targets("U1", "2026-12-08T00:00:00Z")
        self.assertEqual([m["addTarget"]["targetId"] for m in t], [2, 4, 6])
        self.assertEqual(t[2]["addTarget"]["query"]["structuredQuery"]["from"][0]["collectionId"], "memos")
        self.assertEqual(t[1]["addTarget"]["query"]["parent"], cloud.FS_ROOT + "/users/U1")
        self.assertEqual(t[1]["addTarget"]["query"]["structuredQuery"]["from"][0]["collectionId"], "lunar")
        self.assertEqual(t[0]["addTarget"]["query"]["structuredQuery"]["where"]["fieldFilter"]["op"], "GREATER_THAN")


if __name__ == "__main__":
    unittest.main()
