import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import policy  # noqa: E402

DAY = policy.DAY


class PolicyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.now = 1_000_000.0
        self.pol = {}
        self.fail = False

    def tearDown(self):
        self.tmp.cleanup()

    def guard(self, version="1.0.100"):
        def fetch():
            if self.fail:
                raise OSError("offline")
            return self.pol
        g = policy.Guard(directory=self.tmp.name, version=version, enabled=True, fetcher=fetch, clock=lambda: self.now)
        g.key = "win"
        return g

    def test_evaluate(self):
        p = {"win": {"min": "1.0.120", "ban": "1.0.110"}, "msg": "공지"}
        self.assertEqual(policy.evaluate(p, "win", "1.0.110")[0], policy.BAN)
        self.assertEqual(policy.evaluate(p, "win", "1.0.90")[0], policy.BAN)
        self.assertEqual(policy.evaluate(p, "win", "1.0.111"), (policy.UPDATE, "1.0.120", "공지"))
        self.assertEqual(policy.evaluate(p, "win", "1.0.120")[0], policy.OK)
        self.assertEqual(policy.evaluate(p, "mac", "1.0.1")[0], policy.OK)          # 다른 플랫폼 설정은 상관없음
        self.assertEqual(policy.evaluate({"win": {"min": "", "ban": ""}}, "win", "1.0.1")[0], policy.OK)
        self.assertEqual(policy.evaluate(None, "win", "1.0.1")[0], policy.OK)
        self.assertEqual(policy.evaluate({"win": {"min": "v1.0.5"}}, "win", "1.0.4")[1], "1.0.5")

    def test_disabled_in_dev(self):
        g = policy.Guard(directory=self.tmp.name, version="1.0.0", enabled=False, fetcher=lambda: {"win": {"ban": "9.9.9"}})
        self.assertEqual(g.check()["mode"], policy.OK)
        self.assertFalse(g.blocked())

    def test_update_required_then_allowed(self):
        self.pol = {"win": {"min": "1.0.120"}}
        g = self.guard()
        self.assertEqual(g.check()["mode"], policy.UPDATE)
        self.assertTrue(g.blocked())
        # 껐다 켜도(인터넷 없음) 마지막 설정 그대로 → 계속 막힘
        self.fail = True
        self.assertEqual(self.guard().check()["mode"], policy.UPDATE)
        # 설정을 풀면 다시 쓸 수 있음
        self.fail = False
        self.pol = {}
        self.assertEqual(self.guard().check()["mode"], policy.OK)

    def test_ban_is_permanent(self):
        with open(os.path.join(self.tmp.name, "activation.json"), "w") as f:
            f.write("{}")
        self.pol = {"win": {"ban": "1.0.100"}, "msg": "보안 문제"}
        g = self.guard()
        st = g.check()
        self.assertEqual((st["mode"], st["msg"]), (policy.BAN, "보안 문제"))
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "activation.json")))   # 비밀번호를 묻던 예전 버전의 인증 기록도 지움
        # 서버 설정을 되돌려도 · 인터넷을 끊어도 이 버전은 계속 금지
        self.pol = {}
        self.assertEqual(self.guard().check()["mode"], policy.BAN)
        self.fail = True
        self.assertEqual(self.guard().state["mode"], policy.BAN)
        # 새 버전은 괜찮음
        self.fail = False
        self.assertEqual(self.guard("1.0.101").check()["mode"], policy.OK)

    def test_offline_grace(self):
        g = self.guard()
        self.assertEqual(g.check()["mode"], policy.OK)
        self.fail = True
        self.now += 3 * DAY
        self.assertEqual(g.check()["mode"], policy.OK)
        self.now += 1.5 * DAY
        st = g.check()
        self.assertEqual((st["mode"], st["days_left"]), (policy.WARN, 3))
        self.now += 3 * DAY
        self.assertEqual(g.check()["mode"], policy.STALE)
        self.assertTrue(g.blocked())
        # 인터넷 다시 연결 → 바로 풀림
        self.fail = False
        self.assertEqual(g.check()["mode"], policy.OK)

    def test_never_reached_counts_from_install(self):
        self.fail = True
        g = self.guard()
        self.assertEqual(g.check()["mode"], policy.OK)
        self.now += 8 * DAY
        self.assertEqual(g.check()["mode"], policy.STALE)

    def test_on_change_called(self):
        seen = []
        g = self.guard()
        g.on_change = seen.append
        g.check()
        self.assertEqual(seen, [])
        self.pol = {"win": {"min": "2.0.0"}}
        g.check()
        self.assertEqual([s["mode"] for s in seen], [policy.UPDATE])


if __name__ == "__main__":
    unittest.main()
