import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import auth  # noqa: E402


class T(unittest.TestCase):
    def test_wrong_password(self):
        self.assertFalse(auth.verify("wrong"))
        self.assertFalse(auth.verify(""))
        self.assertFalse(auth.verify(None))

    def test_activation_flow_and_machine_binding(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(auth.is_activated(d))
            self.assertFalse(auth.activate("wrong", d))
            self.assertFalse(auth.is_activated(d))
            with mock.patch.object(auth, "verify", return_value=True):
                self.assertTrue(auth.activate("anything", d))
            self.assertTrue(auth.is_activated(d))
            # 인증 파일을 다른 PC 로 복사한 경우 → 무효
            with mock.patch.object(auth, "machine_id", return_value="other-pc"):
                self.assertFalse(auth.is_activated(d))

    @unittest.skipUnless(os.environ.get("OTALARM_TEST_PW"), "실제 비밀번호는 환경변수로만 점검")
    def test_real_password(self):
        self.assertTrue(auth.verify(os.environ["OTALARM_TEST_PW"]))


if __name__ == "__main__":
    unittest.main()
