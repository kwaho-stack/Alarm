import datetime as _dt
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import cloud  # noqa: E402
import scheduler  # noqa: E402


class FakeFirestore:
    """runQuery · commit · 토큰만 흉내 내는 가짜 서버(메모리)."""

    def __init__(self):
        self.docs = {}      # "events|id" → {"fields":…, "updateTime":…}
        self.clock = 1000
        self.reads = 0
        self.queries = []   # 조회한 모음 이름(순서대로)
        self.meta = None    # users/u1/meta/sync 고친 횟수(없으면 None)
        self.commits = 0

    def now(self):
        self.clock += 1
        return _dt.datetime.fromtimestamp(self.clock, _dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

    def bump(self, col):
        """다른 기기가 올리면서 고친 횟수 +1."""
        self.meta = dict(self.meta or {})
        self.meta[col] = self.meta.get(col, 0) + 1

    def doc(self, col, did, data, deleted=False):
        """실시간 알림에 실려 오는 문서 모양."""
        fields = {k: cloud.enc(v) for k, v in data.items()}
        fields.update({"id": cloud.enc(did), "deleted": cloud.enc(deleted), "updatedAt": {"timestampValue": self.now()}})
        return {"name": f"projects/p/databases/(default)/documents/users/u1/{col}/{did}", "fields": fields}

    def put(self, col, did, data, deleted=False):
        """다른 기기가 올림(고친 횟수도 +1)."""
        self.bump(col)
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
        if method == "GET" and url.endswith("/meta/sync"):
            self.reads += 1
            if self.meta is None:
                raise cloud.CloudError("not found", 404)
            return {"name": "x/meta/sync", "fields": {k: cloud.enc(v) for k, v in self.meta.items()}}
        if url.endswith(":runQuery"):
            q = body["structuredQuery"]
            col = q["from"][0]["collectionId"]
            self.queries.append(col)
            since = q.get("where", {}).get("fieldFilter", {}).get("value", {}).get("timestampValue")
            out = []
            for k, d in self.docs.items():
                if k.startswith(col + "|") and (not since or cloud._ts(d["fields"]["updatedAt"]["timestampValue"]) >= cloud._ts(since)):
                    out.append({"document": d})
                    self.reads += 1
            return out or [{"readTime": self.now()}]
        if url.endswith(":commit"):
            t = self.now()
            self.commits += 1
            results = []
            for w in body["writes"]:
                name = w["update"]["name"]
                col, did = name.split("/")[-2:]
                if col == "meta":
                    tr = []
                    for x in w["updateTransforms"]:
                        self.meta = dict(self.meta or {})
                        self.meta[x["fieldPath"]] = self.meta.get(x["fieldPath"], 0) + int(x["increment"]["integerValue"])
                        tr.append({"integerValue": str(self.meta[x["fieldPath"]])})
                    results.append({"updateTime": t, "transformResults": tr})
                    continue
                fields = dict(w["update"]["fields"])
                fields["updatedAt"] = {"timestampValue": t}
                self.docs[col + "|" + did] = {"name": name, "fields": fields, "updateTime": t}
                results.append({"updateTime": t, "transformResults": [{"timestampValue": t}]})
            return {"commitTime": t, "writeResults": results}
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

    def test_poll_reads_only_meta_when_nothing_changed(self):
        scheduler.save_events({"2026-12-01": [{"id": "a", "title": "가"}]})
        self.c.sync(first=True)
        self.assertEqual(self.fs.meta, {"events": 1})                # 올리면서 고친 횟수 +1
        self.fs.queries.clear(); r0 = self.fs.reads
        for _ in range(5):
            self.c.sync()                                            # 실시간이 막힌 곳의 확인
        self.assertEqual(self.fs.queries, [])                        # 처음 맞춘 뒤로는 조회 없이
        self.assertEqual(self.fs.reads - r0, 5)                      # meta 한 번씩만
        # 다른 기기가 메모를 고치면 메모만 조회
        self.fs.put("memos", "m1", {"title": "", "body": "폰에서", "pin": 0, "at": 1})
        self.fs.queries.clear()
        self.c.sync()
        self.assertEqual(self.fs.queries, ["memos"])
        self.assertEqual(scheduler.load_memos()["items"][0]["body"], "폰에서")
        self.fs.queries.clear()
        self.c.sync()
        self.assertEqual(self.fs.queries, [])

    def test_own_upload_does_not_trigger_requery(self):
        self.c.sync(first=True)
        self.c.sync()                                                # 첫 확인(전부) 끝냄
        self.c.load_for_ui("events")
        self.c.save_from_ui("events", {"2026-12-03": [{"id": "b", "title": "나"}]})
        self.c.sync()
        self.fs.queries.clear()
        self.c.sync()
        self.assertEqual(self.fs.queries, [])                        # 내가 올린 건 다시 조회 안 함
        # 다른 기기와 동시에 고친 경우(횟수가 2 이상 뜀) → 다음 확인 때 조회
        self.fs.put("events", "c", {"base": "2026-12-04", "title": "다른 PC"})
        self.c.load_for_ui("events")
        self.c.save_from_ui("events", {"2026-12-03": [{"id": "b", "title": "나2"}]})
        self.c.sync()
        self.assertIn("events", self.fs.queries)
        self.assertEqual(scheduler.load_events()["2026-12-04"][0]["title"], "다른 PC")

    def test_live_docs_applied_without_query(self):
        self.c.sync(first=True)
        self.c.live, self.c._need_full = True, False
        self.fs.queries.clear(); r0 = self.fs.reads
        st = {"aid": 0, "current": {2, 4, 6}, "targets": {2, 4, 6}, "pending": False}
        doc = self.fs.doc("events", "z", {"base": "2026-12-09", "title": "폰 일정"})
        got = cloud.listen_events([[1, [{"documentChange": {"document": doc, "targetIds": [2]}}]]], st)
        self.assertEqual(got, "changed")
        self.c._take(st)
        self.c.sync()
        self.assertEqual((self.fs.queries, self.fs.reads - r0), ([], 0))   # 조회 · 읽기 없음
        self.assertEqual(scheduler.load_events()["2026-12-09"][0]["title"], "폰 일정")
        self.assertEqual(self.fs.commits, 0)                         # 받은 것은 다시 안 올림
        # 끊기면 다음 확인은 전부 훑음
        self.c.live = True
        self.c._drop_live()
        self.c.sync()
        self.assertEqual(self.fs.queries, ["events", "lunar", "memos", "diary"])

    def test_memo_save_waits_before_upload(self):
        self.c.load_for_ui("memos")
        self.c.save_from_ui("memos", {"items": [{"id": "m1", "title": "가", "body": "", "pin": 0, "at": 1}]})
        self.assertFalse(self.c._kick.is_set())                      # 곧바로 올리지 않음
        self.assertIsNotNone(self.c._soft_due)
        self.assertLessEqual(self.c._soft_due - cloud.time.time(), cloud.MEMO_DELAY + 0.1)
        self.c.save_from_ui("events", {})
        self.assertTrue(self.c._kick.is_set())                       # 일정은 곧바로
        self.c.flush()
        self.c.flush(timeout=5)                                      # 끝낼 때: 바로 올리고 기다림
        self.assertIsNone(self.c._soft_due)
        self.assertEqual(self.fs.get("memos", "m1")["title"], "가")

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

    def test_new_color_refetched_after_update(self):
        # 옛 버전이 모르는 색(슈퍼 일정)을 보라로 받아 둔 PC: 새 버전에서 한 번 전부 받아 색을 되찾고, 그 뒤로는 조회 없음
        self.fs.put("events", "s", {"base": "2026-12-04", "title": "여행", "color": "super"})
        with mock.patch.object(scheduler, "_EVENT_COLORS", scheduler._EVENT_COLORS[:-1]):
            self.c.sync(first=True)
            self.assertEqual(scheduler.load_events()["2026-12-04"][0]["color"], "")
        self.c.sync()
        self.assertEqual(scheduler.load_events()["2026-12-04"][0]["color"], "super")
        self.assertEqual(self.fs.get("events", "s")["color"], "super")
        self.fs.queries.clear()
        self.c.sync()
        self.assertEqual(self.fs.queries, [])

    def test_doc_without_empty_fields(self):
        # 서버 문서에 빈 값(end·days 등)이 없을 수 있음 → PC 는 검증된 모양으로 받고, 다시 올리지 않음
        self.fs.put("events", "w", {"base": "2026-12-04", "title": "빈 값 없음", "alarm": False, "before": 0})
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
        self.assertEqual([m["addTarget"]["targetId"] for m in t], [2, 4, 6, 8])
        self.assertEqual(t[2]["addTarget"]["query"]["structuredQuery"]["from"][0]["collectionId"], "memos")
        self.assertEqual(t[1]["addTarget"]["query"]["parent"], cloud.FS_ROOT + "/users/U1")
        self.assertEqual(t[1]["addTarget"]["query"]["structuredQuery"]["from"][0]["collectionId"], "lunar")
        self.assertEqual(t[0]["addTarget"]["query"]["structuredQuery"]["where"]["fieldFilter"]["op"], "GREATER_THAN")


if __name__ == "__main__":
    unittest.main()
