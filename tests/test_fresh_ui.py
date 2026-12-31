import os
import socket
import sys
import time
import unittest
import urllib.request
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))

import main  # noqa: E402

try:
    from webview.http import BottleServer, bottle
except ImportError:
    BottleServer = None


def wait_open(port, limit=60):
    """서버가 연결을 받을 때까지. 서버는 다른 스레드에서 켜지고, 맥은 컴퓨터 이름을 찾느라 수십 초 걸리기도 함."""
    end = time.monotonic() + limit
    while True:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=2).close()
            return
        except OSError:
            if time.monotonic() > end:
                raise
            time.sleep(0.05)


class T(unittest.TestCase):
    def test_windows_url_is_plain(self):
        with mock.patch.object(main, "IS_MAC", False):
            self.assertTrue(main.ui_url().endswith("index.html"))

    @unittest.skipUnless(BottleServer, "pywebview 없음")
    def test_mac_never_reuses_old_screen(self):
        # 버전이 바뀌면 화면 · css · js 주소가 모두 바뀌고, 어느 것도 저장되지 않음
        with mock.patch.object(bottle, "static_file", bottle.static_file), mock.patch.object(main, "IS_MAC", True), \
                mock.patch.object(main.updater, "current_version", lambda: "9.9.9"), \
                mock.patch.object(socket, "getfqdn", lambda *a: "localhost"):
            url = main.ui_url()
            self.assertTrue(url.endswith("index.html?v=9.9.9"))
            addr, _, server = BottleServer.start_server([url], None)
            wait_open(server.port)
            base = addr.rsplit("/", 1)[0] + "/" if addr.endswith(".html") else addr
            with urllib.request.urlopen(base + "index.html?v=9.9.9", timeout=5) as r:
                html = r.read().decode("utf-8")
                self.assertEqual(r.headers["Cache-Control"], "no-store")
                self.assertIn("text/html", r.headers["Content-Type"])
            for name in ("style.css", "todo.js", "app.js"):
                self.assertIn('"%s?v=9.9.9"' % name, html)
                self.assertNotIn('"%s"' % name, html)
                with urllib.request.urlopen(base + name + "?v=9.9.9", timeout=5) as r:
                    self.assertEqual(r.headers["Cache-Control"], "no-store")
                    self.assertEqual(len(r.read()), os.path.getsize(main.ROOT / "ui" / name))


if __name__ == "__main__":
    unittest.main()
