import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import updater  # noqa: E402


class VersionTest(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(updater.parse_version("v1.0.57"), (1, 0, 57))
        self.assertEqual(updater.parse_version("1.0.7"), (1, 0, 7))
        self.assertIsNone(updater.parse_version("latest"))
        self.assertIsNone(updater.parse_version(""))

    def test_newer_is_numeric_not_text(self):
        self.assertTrue(updater.is_newer("1.0.10", "1.0.9"))
        self.assertFalse(updater.is_newer("1.0.9", "1.0.10"))
        self.assertFalse(updater.is_newer("1.0.9", "1.0.9"))
        self.assertTrue(updater.is_newer("1.0.1", updater.DEV_VERSION))
        self.assertFalse(updater.is_newer("garbage", "1.0.1"))


class PickReleaseTest(unittest.TestCase):
    def test_picks_exe_with_digest(self):
        rel = updater.pick_release({
            "tag_name": "v1.0.60",
            "assets": [
                {"name": "notes.txt", "browser_download_url": "https://x/notes.txt", "size": 3},
                {"name": "OTAlarm.exe", "browser_download_url": "https://x/OTAlarm.exe",
                 "size": 1234, "digest": "sha256:ABCDEF"},
            ],
        })
        self.assertEqual(rel, {"version": "1.0.60", "url": "https://x/OTAlarm.exe",
                               "size": 1234, "sha256": "abcdef"})

    def test_no_exe_or_bad_tag(self):
        self.assertIsNone(updater.pick_release({"tag_name": "v1.0.60", "assets": []}))
        self.assertIsNone(updater.pick_release({"tag_name": "nightly", "assets": [
            {"name": "OTAlarm.exe", "browser_download_url": "https://x"}]}))
        self.assertIsNone(updater.pick_release(None))

    def test_missing_digest_is_allowed(self):
        rel = updater.pick_release({"tag_name": "v1.0.2", "assets": [
            {"name": "OTAlarm.exe", "browser_download_url": "https://x", "size": 5}]})
        self.assertEqual(rel["sha256"], "")


class UpdaterStateTest(unittest.TestCase):
    def test_dev_run_refuses_update(self):
        u = updater.Updater(on_restart=lambda: None)
        if not getattr(sys, "frozen", False):
            r = u.start()
            self.assertFalse(r["ok"])
        self.assertEqual(u.progress()["state"], "idle")

    def test_download_checks_size_and_hash(self):
        u = updater.Updater(on_restart=lambda: None)
        data = b"new exe bytes" * 100
        d = tempfile.mkdtemp()
        src = os.path.join(d, "src.exe")
        with open(src, "wb") as f:
            f.write(data)
        import hashlib
        url = "file:///" + src.replace(os.sep, "/").lstrip("/")
        good = {"url": url, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        dest = os.path.join(d, "dest.exe")
        u._download(good, dest)
        with open(dest, "rb") as f:
            self.assertEqual(f.read(), data)
        bad = dict(good, sha256="0" * 64)
        with self.assertRaises(RuntimeError):
            u._download(bad, os.path.join(d, "bad.exe"))
        self.assertFalse(os.path.exists(os.path.join(d, "bad.exe")))


class ManifestTest(unittest.TestCase):
    def test_manifest_to_download_url(self):
        rel = updater.pick_manifest({"version": "1.0.30", "file": "OTAlarm.exe",
                                     "size": 99, "sha256": "ABC"})
        self.assertEqual(rel, {"version": "1.0.30", "size": 99, "sha256": "abc",
                               "url": "https://github.com/kwaho-stack/Alarm/releases/download/v1.0.30/OTAlarm.exe"})

    def test_bad_manifest(self):
        self.assertIsNone(updater.pick_manifest({"version": "x"}))
        self.assertIsNone(updater.pick_manifest({"version": "1.0.3", "file": "../evil.exe"}))
        self.assertIsNone(updater.pick_manifest([]))

    def test_error_text(self):
        import urllib.error
        e = urllib.error.HTTPError("u", 403, "rate", {}, None)
        self.assertIn("(403)", updater.error_text(e))
        self.assertIn("연결 실패", updater.error_text(urllib.error.URLError(OSError("no route"))))
        import ssl
        self.assertIn("(인증서)", updater.error_text(urllib.error.URLError(ssl.SSLCertVerificationError("expired"))))
        self.assertIn("(SSL)", updater.error_text(urllib.error.URLError(ssl.SSLError("eof"))))


if __name__ == "__main__":
    unittest.main()
