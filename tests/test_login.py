import os
import sys
import unittest
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))

import cloud  # noqa: E402


class LoginServerTest(unittest.TestCase):
    """브라우저 로그인 결과를 받는 이 PC 안 서버(127.0.0.1)."""

    def setUp(self):
        self.got = []
        self.srv = cloud._LoginServer(lambda info: self.got.append(info) or True)
        self.addCleanup(self.srv.close)

    def post(self, **form):
        req = urllib.request.Request("http://127.0.0.1:%d/done" % self.srv.port, data=urllib.parse.urlencode(form).encode())
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    def test_listens_on_this_pc_only(self):
        self.assertEqual(self.srv.httpd.server_address[0], "127.0.0.1")

    def test_state_is_new_every_time(self):
        other = cloud._LoginServer(lambda info: True)
        self.addCleanup(other.close)
        self.assertRegex(self.srv.state, r"^[0-9a-f]{32}$")
        self.assertNotEqual(self.srv.state, other.state)
        self.assertEqual(self.post(rt="A", state=other.state), 400)   # 다른 로그인 요청의 확인값

    def test_rejects_without_matching_state(self):
        self.assertEqual(self.post(rt="A"), 400)
        self.assertEqual(self.post(rt="A", state="0" * 32), 400)
        self.assertEqual(self.got, [])

    def test_accepts_matching_state(self):
        self.assertEqual(self.post(rt="A", uid="u", state=self.srv.state), 200)
        self.assertEqual(self.got[0]["rt"], "A")

    def test_login_page_is_https_on_firebase_hosting(self):
        self.assertEqual(cloud.LOGIN_PAGE, "https://%s.web.app/desktop-login.html" % cloud.PROJECT)


if __name__ == "__main__":
    unittest.main()
