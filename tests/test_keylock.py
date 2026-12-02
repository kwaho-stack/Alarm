import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import keylock  # noqa: E402


class WorkerCmdTest(unittest.TestCase):
    def test_worker_cmd_passes_parent_pid(self):
        cmd = keylock._worker_cmd()
        self.assertEqual(cmd[-2], "--keylock-worker")
        self.assertEqual(cmd[-1], str(os.getpid()))
        if not getattr(sys, "frozen", False):
            self.assertTrue(cmd[1].endswith("main.py"))


if __name__ == "__main__":
    unittest.main()
