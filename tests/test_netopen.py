"""https 받기: 인증서 오류일 때만 윈도우 연결로 다시 하고, 믿을 수 없는 서버는 어느 쪽도 통과시키지 않는지."""
import http.server
import os
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))

import netopen  # noqa: E402

BAD_CERT = urllib.error.URLError(ssl.SSLCertVerificationError("certificate has expired"))


class FallbackTest(unittest.TestCase):
    def go(self, first, second=None, win=True):
        """urlopen 이 first 로 실패 → (결과 또는 예외, 윈도우 연결을 불렀는지)"""
        with mock.patch.object(netopen, "IS_WIN", win), \
             mock.patch.object(netopen.urllib.request, "urlopen", side_effect=first), \
             mock.patch.object(netopen, "win_open", side_effect=second, return_value="win") as w:
            try:
                return netopen.open_url("https://a/", {}, 5), w.called
            except Exception as e:  # noqa: BLE001
                return e, w.called

    def test_cert_error_uses_windows(self):
        self.assertEqual(self.go(BAD_CERT), ("win", True))
        self.assertEqual(self.go(ssl.SSLError("not enough data")), ("win", True))   # 인증서 목록 읽기부터 실패

    def test_other_errors_do_not(self):
        for e in (urllib.error.URLError(OSError("no route")), urllib.error.HTTPError("u", 404, "", {}, None), TimeoutError()):
            self.assertEqual(self.go(e), (e, False))
        self.assertEqual(self.go(BAD_CERT, win=False), (BAD_CERT, False))

    def test_both_fail(self):
        self.assertEqual(self.go(BAD_CERT, urllib.error.URLError(OSError("x"))), (BAD_CERT, True))
        e404 = urllib.error.HTTPError("u", 404, "", {}, None)
        self.assertEqual(self.go(BAD_CERT, e404), (e404, True))                     # 서버가 답한 번호가 더 정확함


@unittest.skipUnless(shutil.which("openssl"), "openssl 없음")
class BadServerTest(unittest.TestCase):
    """아무도 보증하지 않는 인증서를 쓰는 서버 → 둘 다 거부해야 함."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)
        key, crt, cnf = (os.path.join(self.dir, n) for n in ("k.pem", "c.pem", "c.cnf"))
        with open(cnf, "w") as f:
            f.write("[req]\ndistinguished_name=d\nprompt=no\n[d]\nCN=localhost\n")
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-config", cnf,
                        "-keyout", key, "-out", crt], check=True, capture_output=True, timeout=60)
        self.hits = hits = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                hits.append(self.path)
                self.send_response(200)
                self.end_headers()

            def log_message(self, *_):
                pass

        class S(http.server.ThreadingHTTPServer):
            def handle_error(self, *_):
                pass
        self.srv = S(("127.0.0.1", 0), H)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(crt, key)
        self.srv.socket = ctx.wrap_socket(self.srv.socket, server_side=True, do_handshake_on_connect=False)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.url = f"https://localhost:{self.srv.server_address[1]}/x"

    def test_refused(self):
        with self.assertRaises(urllib.error.URLError) as c:
            netopen.open_url(self.url, {}, 10)
        self.assertIsInstance(c.exception.reason, ssl.SSLCertVerificationError)
        if netopen.IS_WIN:
            with self.assertRaises(urllib.error.URLError) as c:
                netopen.win_open(self.url, {}, 10)
            self.assertIsInstance(c.exception.reason, ssl.SSLError)
        self.assertEqual(self.hits, [])


if __name__ == "__main__":
    unittest.main()
