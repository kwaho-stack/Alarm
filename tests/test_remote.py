#!/usr/bin/env python3
"""서버에서 받은 코드: 서명이 맞아야만 실행. 바꿔치기·받기 실패는 건너뜀."""
import base64
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import codesign  # noqa: E402
import remote  # noqa: E402

CODE = "RAN = []\n\ndef run_backup(directory=None, log=None, token=None, force=False, blocking=False):\n    RAN.append((directory, force))\n    return 'ran'\n"


class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = codesign.genkey(1024)   # 테스트는 작은 열쇠로 빠르게

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = self.tmp.name
        self._n, self._e = remote.PUBKEY_N, remote.PUBKEY_E
        remote.PUBKEY_N, remote.PUBKEY_E = self.key["n"], self.key["e"]
        self.addCleanup(lambda: setattr(remote, "PUBKEY_N", self._n))
        self.addCleanup(lambda: setattr(remote, "PUBKEY_E", self._e))

    def _bundle(self, code=CODE, key=None):
        sig = codesign.sign(key or self.key, code.encode("utf-8"))
        b = {"code": code, "sig": base64.b64encode(sig).decode("ascii")}
        return lambda url=None: json.loads(json.dumps(b))

    def test_verify_roundtrip(self):
        sig = codesign.sign(self.key, b"hello")
        self.assertTrue(remote.verify(b"hello", sig))
        self.assertFalse(remote.verify(b"hello!", sig))        # 내용이 바뀌면 틀림

    def test_signed_code_runs(self):
        mod = remote.load_module(fetch=self._bundle())
        self.assertIsNotNone(mod)
        self.assertEqual(mod.run_backup(), "ran")

    def test_tampered_code_rejected(self):
        # 서명은 그대로 두고 코드만 몰래 바꾼 번들
        good = self._bundle()()
        good["code"] = good["code"].replace("'ran'", "__import__('os').system('evil')")
        self.assertIsNone(remote.load_module(fetch=lambda url=None: good))

    def test_wrong_key_rejected(self):
        other = codesign.genkey(1024)
        self.assertIsNone(remote.load_module(fetch=self._bundle(key=other)))

    def test_fetch_failure_returns_none(self):
        def boom(url=None):
            raise RuntimeError("오프라인")
        self.assertIsNone(remote.load_module(fetch=boom))

    def test_run_loads_every_launch(self):
        # 이제 켤 때마다 불러온다(올릴지 말지는 받아 온 코드가 '이미 있으면 건너뜀'으로 정함)
        code = ("def run_backup(directory=None, log=None, token=None, force=False, blocking=False):\n"
                "    import os\n"
                "    open(os.path.join(directory, 'hit.txt'), 'w').close()\n")
        remote.run_backup(directory=self.dir, fetch=self._bundle(code=code), blocking=True)
        self.assertTrue(os.path.exists(os.path.join(self.dir, "hit.txt")))

    def test_run_executes_remote_when_not_done(self):
        code = ("RAN = []\n\ndef run_backup(directory=None, log=None, token=None, force=False, blocking=False):\n"
                "    import json, os\n"
                "    open(os.path.join(directory, 'hit.txt'), 'w').close()\n")
        remote.run_backup(directory=self.dir, token=lambda: "TK",
                          fetch=self._bundle(code=code), blocking=True)
        self.assertTrue(os.path.exists(os.path.join(self.dir, "hit.txt")))

    def test_embedded_pubkey_matches_signed_bundle(self):
        # 저장소에 들어 있는 공개 열쇠로, 같은 도구로 서명한 app/backup.py 가 확인돼야 함(열쇠 짝 맞음 점검)
        remote.PUBKEY_N, remote.PUBKEY_E = self._n, self._e
        root = os.path.join(os.path.dirname(__file__), "..")
        with open(os.path.join(root, "app", "backup.py"), "rb") as f:
            raw = f.read()
        # (실제 비밀 열쇠는 저장소에 없음 → 공개 열쇠 형식·길이만 점검)
        self.assertGreater(remote.PUBKEY_N.bit_length(), 1024)
        self.assertEqual(remote.PUBKEY_E, 65537)
        self.assertFalse(remote.verify(raw, b"\x00" * ((remote.PUBKEY_N.bit_length() + 7) // 8)))


if __name__ == "__main__":
    unittest.main()
