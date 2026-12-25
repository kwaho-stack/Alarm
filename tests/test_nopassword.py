"""처음 켜도 비밀번호를 묻지 않고 바로 열림. 막힌 버전은 여전히 열리지 않음."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import main  # noqa: E402
import policy  # noqa: E402
import scheduler  # noqa: E402


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.object(scheduler, "data_dir", return_value=self.tmp.name)
        p.start()
        self.addCleanup(p.stop)

    def test_first_run_opens(self):
        app = main.App()
        st = main.JsApi(app).get_state()
        self.assertTrue(app.usable)
        self.assertNotIn("locked", st)
        self.assertNotIn("blocked", st)
        self.assertIn("keylock", st)

    def test_banned_version_stays_closed(self):
        app = main.App()
        app.policy.state = {"mode": policy.BAN}
        api = main.JsApi(app)
        self.assertFalse(app.usable)
        self.assertEqual(api.get_state(), {"blocked": {"mode": policy.BAN}})
        self.assertEqual(api.events_load(), {})
        self.assertFalse(api.todos_save({}))
        with mock.patch.object(main, "register_autostart") as reg:
            app.start_services()
        reg.assert_not_called()


if __name__ == "__main__":
    unittest.main()
