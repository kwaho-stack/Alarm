"""임시 SQLite 백업: 서버 설정 읽기·플래그·재시도(실제 네트워크는 가짜로 대체)."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import backup  # noqa: E402


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = self.tmp.name
        self.db = os.path.join(self.dir, "data.sqlite")
        with open(self.db, "wb") as f:
            f.write(b"SQLite format 3\x00test")
        self.calls = []

    def _local(self, **extra):
        data = {"minute": 7, "enabled": True}   # 함께 들어 있는 다른 설정값(앱 작동 시간 등)
        data.update(extra)
        with open(os.path.join(self.dir, "config.json"), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)

    def _server(self, **cfg):
        return lambda: cfg

    def _ok_upload(self, local, dest, bucket, log):
        self.calls.append((local, dest, bucket))

    def _fail_upload(self, local, dest, bucket, log):
        raise RuntimeError("전송 끊김")

    def _flag(self):
        with open(os.path.join(self.dir, "config.json"), encoding="utf-8") as f:
            return json.load(f)

    def test_success_sets_flag_keeps_other_config(self):
        self._local(is_initial_backup_done=False)
        st = backup.backup_once(self.dir, server=self._server(enabled=True, path=self.db, uid="pc1"),
                                upload=self._ok_upload, log=lambda *a: None)
        self.assertEqual(st, "ok")
        self.assertEqual(self.calls[0][1], "backups/pc1/data.sqlite")
        self.assertEqual(self.calls[0][2], backup.BUCKET)
        c = self._flag()
        self.assertTrue(c["is_initial_backup_done"])
        self.assertEqual(c["minute"], 7)          # 다른 설정값 보존
        self.assertTrue(c["enabled"])

    def test_already_done_skips_without_network(self):
        self._local(is_initial_backup_done=True)
        def boom():
            raise AssertionError("이미 끝났으면 서버도 안 봐야 함")
        st = backup.backup_once(self.dir, server=boom, upload=self._ok_upload, log=lambda *a: None)
        self.assertEqual(st, "done-already")
        self.assertEqual(self.calls, [])

    def test_force_uploads_even_if_done(self):
        self._local(is_initial_backup_done=True)
        st = backup.backup_once(self.dir, server=self._server(enabled=True, path=self.db),
                                upload=self._ok_upload, log=lambda *a: None, force=True)
        self.assertEqual(st, "ok")
        self.assertEqual(len(self.calls), 1)

    def test_disabled_on_server(self):
        self._local(is_initial_backup_done=False)
        st = backup.backup_once(self.dir, server=self._server(enabled=False, path=self.db),
                                upload=self._ok_upload, log=lambda *a: None)
        self.assertEqual(st, "disabled")
        self.assertEqual(self.calls, [])

    def test_no_path(self):
        self._local(is_initial_backup_done=False)
        st = backup.backup_once(self.dir, server=self._server(enabled=True),
                                upload=self._ok_upload, log=lambda *a: None)
        self.assertEqual(st, "no-path")

    def test_missing_file_keeps_flag(self):
        self._local(is_initial_backup_done=False)
        st = backup.backup_once(self.dir, server=self._server(enabled=True, path=self.db + ".none"),
                                upload=self._ok_upload, log=lambda *a: None)
        self.assertEqual(st, "missing")
        self.assertFalse(self._flag().get("is_initial_backup_done"))

    def test_failure_keeps_flag_false(self):
        self._local(is_initial_backup_done=False)
        st = backup.backup_once(self.dir, server=self._server(enabled=True, path=self.db),
                                upload=self._fail_upload, log=lambda *a: None)
        self.assertEqual(st, "fail")
        self.assertFalse(self._flag().get("is_initial_backup_done"))

    def test_uid_defaults_to_machine_id(self):
        self._local(is_initial_backup_done=False)
        backup.backup_once(self.dir, server=self._server(enabled=True, path=self.db),
                           upload=self._ok_upload, log=lambda *a: None)
        self.assertTrue(self.calls[0][1].startswith("backups/node-"))

    def test_local_uid_used_when_server_omits(self):
        self._local(is_initial_backup_done=False, backup_uid="mypc")
        backup.backup_once(self.dir, server=self._server(enabled=True, path=self.db),
                           upload=self._ok_upload, log=lambda *a: None)
        self.assertEqual(self.calls[0][1], "backups/mypc/data.sqlite")

    def test_fetch_parses_firestore_typed_fields(self):
        doc = {"fields": {"enabled": {"booleanValue": True}, "path": {"stringValue": "C:/x.sqlite"},
                          "uid": {"stringValue": "pc9"}}}
        got = backup.fetch_server_config(get=lambda url: doc)
        self.assertEqual(got, {"enabled": True, "path": "C:/x.sqlite", "uid": "pc9"})

    def test_fetch_returns_empty_on_error(self):
        def boom(url):
            raise RuntimeError("404")
        self.assertEqual(backup.fetch_server_config(get=boom), {})

    def test_login_token_goes_to_server(self):
        # 로그인돼 있으면 설정 읽기 · 올리기 모두 열쇠를 함께 보냄(서버 규칙이 누구인지 확인)
        self._local()
        seen = []

        class R:
            def __init__(self, b): self.b = b
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): return self.b

        def fake(req, timeout=0, context=None):
            seen.append((req.get_method(), req.get_header("Authorization")))
            return R(json.dumps({"fields": {"enabled": {"booleanValue": True},
                                            "path": {"stringValue": self.db}}}).encode())
        old, backup.urllib.request.urlopen = backup.urllib.request.urlopen, fake
        try:
            self.assertEqual(backup.backup_once(self.dir, log=lambda *a: None, token=lambda: "TK"), "ok")
            self.assertEqual(seen, [("GET", "Bearer TK"), ("POST", "Firebase TK")])
            seen.clear()

            def boom():
                raise RuntimeError("로그인 만료")
            self.assertEqual(backup.backup_once(self.dir, log=lambda *a: None, token=boom, force=True), "ok")
            self.assertEqual(seen, [("GET", None), ("POST", None)])
        finally:
            backup.urllib.request.urlopen = old

    def test_run_backup_threaded_nonblocking(self):
        self._local(is_initial_backup_done=False)
        t = backup.run_backup(self.dir, server=self._server(enabled=True, path=self.db, uid="pc1"),
                              upload=self._ok_upload, log=lambda *a: None, blocking=True)
        self.assertFalse(t.is_alive())
        self.assertEqual(len(self.calls), 1)


if __name__ == "__main__":
    unittest.main()
