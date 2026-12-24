"""다이어리: 저장 · 비밀번호 · 계정과 맞추기"""
import json
import os
import re
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
sys.path.insert(0, os.path.dirname(__file__))

import cloud  # noqa: E402
import diary  # noqa: E402
from test_cloud import FakeFirestore  # noqa: E402

D1, D2 = "2026-12-24", "2026-12-23"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["LOCALAPPDATA"] = self.tmp.name
        self.rounds, diary.ROUNDS = diary.ROUNDS, 10
        self.fs = FakeFirestore()
        self.c, self.d = self.pc()

    def tearDown(self):
        diary.ROUNDS = self.rounds
        self.tmp.cleanup()

    def pc(self):
        c = cloud.Cloud()
        c.http = self.fs
        return c, diary.Diary(c)

    def login(self, uid="u1"):
        self.c._write("account.json", {"uid": uid, "email": "a@b.c", "name": "가", "rt": cloud._protect(b"rt1")})

    def file(self, name="diary.json"):
        return os.path.join(cloud.scheduler.data_dir(), name)


class LocalTest(Base):
    def test_write_and_read(self):
        self.assertFalse(self.d.state()["locked"])
        self.assertEqual(self.d.write(D1, {"sit": "회의", "score": 70, "good": ["이불", "전화"]}), [D1])
        self.d.write(D1, {"text": "오늘은"})                       # 고친 칸만 보내도 나머지는 그대로
        v = self.d.day(D1)
        self.assertEqual((v["sit"], v["score"], v["text"], v["prob"]), ("회의", 70, "오늘은", -1))
        self.assertEqual(v["good"], ["이불", "전화", "", "", "", ""])
        self.assertEqual(self.d.day(D2), {})
        self.assertEqual(self.d.write(D1, {"sit": "", "score": -1, "good": [], "text": " "}), [])   # 다 지우면 안 쓴 날

    def test_bad_values(self):
        self.assertIsNone(self.d.write("2026-13-01", {"sit": "가"}))
        self.assertIsNone(self.d.write("../x", {"sit": "가"}))
        self.d.write(D1, {"score": 500, "prob": "x", "w1": "가\n나", "good": "글자", "text": "a\r\nb"})
        v = self.d.day(D1)
        self.assertEqual((v["score"], v["prob"], v["w1"], v["good"], v["text"]), (-1, -1, "가 나", [""] * 6, "a\nb"))

    def test_broken_file_is_kept_aside(self):
        for broken in ("{깨짐".encode("utf-8"), "깨짐".encode("cp949"), b""):
            self.d.write(D1, {"sit": "가"})
            with open(self.file(), "wb") as f:
                f.write(broken)
            self.assertEqual(self.d.state()["marks"], [])
        self.assertTrue([n for n in os.listdir(cloud.scheduler.data_dir()) if n.startswith("diary.bad-")])


class LockTest(Base):
    def test_lock_hides_everything(self):
        self.d.write(D1, {"sit": "비밀"})
        self.assertFalse(self.d.set_pin("12a4")["ok"])
        self.assertTrue(self.d.set_pin("1234", "now")["ok"])
        self.assertEqual(self.d.day(D1)["sit"], "비밀")              # 건 사람은 계속 씀
        st = self.d.lock()
        self.assertTrue(st["locked"])
        self.assertNotIn("marks", st)
        self.assertIsNone(self.d.day(D1))
        self.assertIsNone(self.d.write(D1, {"sit": "덮어쓰기"}))
        self.assertFalse(self.d.set_pin("9999", "5", "1234")["ok"])  # 잠긴 채로는 못 바꿈
        self.assertFalse(self.d.unlock("0000")["ok"])
        self.assertTrue(self.d.unlock("1234")["ok"])
        self.assertEqual(self.d.day(D1)["sit"], "비밀")
        self.assertTrue(self.pc()[1].state()["locked"])             # 프로그램을 새로 켜면 잠겨 있음

    def test_five_wrong_waits(self):
        self.d.set_pin("1234")
        self.d.lock()
        for _ in range(5):
            st = self.d.unlock("0000")
        self.assertGreater(st["wait"], 25)
        self.assertFalse(self.d.unlock("1234")["ok"])               # 기다리는 동안은 맞아도 안 됨
        self.d.until = 0
        self.assertTrue(self.d.unlock("1234")["ok"])

    def test_relock(self):
        self.d.set_pin("1234", "now")
        self.d.leave()
        self.assertTrue(self.d.state()["locked"])
        self.d.unlock("1234")
        self.d.set_relock("5")
        self.d.leave()
        self.assertFalse(self.d.state()["locked"])                  # 5분 안에 돌아옴
        self.d.leave()
        self.d.left = time.time() - 301
        self.assertIsNone(self.d.day(D1))
        self.assertTrue(self.d.state()["locked"])
        self.d.unlock("1234")
        self.d.set_relock("quit")
        self.d.leave()
        self.d.left = time.time() - 9999
        self.assertFalse(self.d.state()["locked"])

    def test_change_and_clear_need_current(self):
        self.d.set_pin("1234")
        self.assertFalse(self.d.set_pin("5678", "5", "0000")["ok"])
        self.assertTrue(self.d.check_pin("1234")["ok"])
        self.assertTrue(self.d.set_pin("5678", "5", "1234")["ok"])
        self.assertFalse(self.d.clear_pin("1234")["ok"])
        self.assertTrue(self.d.clear_pin("5678")["ok"])
        self.assertFalse(self.d.state()["pin"])

    def test_forgot(self):
        self.d.set_pin("1234")
        self.d.lock()
        self.assertEqual(self.d.forgot(), {"ok": False, "why": "none"})
        self.d.unlock("1234")
        self.login()
        self.c.sync(first=True)
        self.d.lock()
        got = []
        self.c.login_start = lambda verify=None: got.append(verify)
        self.assertEqual(self.d.forgot(), {"ok": True})
        got[0]("u1")
        st = self.d.state()
        self.assertFalse(st["locked"] or st["pin"])
        self.c.sync()
        self.assertTrue(self.fs.get("diary", "lock")["deleted"])


class IconTest(unittest.TestCase):
    def test_icons(self):
        """화면이 쓰는 그림이 빠짐없이 있고, 자체 점검(main.py)이 보는 목록과 같음. 파일로 따로 불러오지 않음(PC 설정에 따라 안 보임)."""
        ui = os.path.join(os.path.dirname(os.path.abspath(diary.__file__)), "ui")
        with open(os.path.join(ui, "emoji.js"), encoding="utf-8") as f:
            pics = f.read()
        self.assertEqual(re.findall(r'^  (\w+): "<svg ', pics, re.M), list(diary.ICONS))
        with open(os.path.join(ui, "diary.js"), encoding="utf-8") as f:
            js = f.read()
        self.assertEqual([n for n in diary.ICONS if '"%s"' % n not in js], [])
        self.assertNotIn(".svg", js)


class SyncTest(Base):
    def test_real(self):
        """나중에 생긴 칸: 비면 두지 않고, 이것만 써도 쓴 날. 계정에도 오감."""
        self.login()
        self.d.state()
        self.assertNotIn("real", diary.clean_day({"sit": "가", "real": " "}))
        self.assertEqual(self.d.write(D1, {"real": "괜찮을 것 같다"}), [D1])
        self.fs.put("diary", D2, {"real": "나"})
        self.c.sync(first=True)
        self.assertEqual((self.fs.get("diary", D1)["real"], self.d.day(D2)["real"]), ("괜찮을 것 같다", "나"))
        self.assertEqual(self.d.write(D1, {"real": ""}), [D2])

    def test_done(self):
        """끝까지 쓴 표시는 계정에도 오가고, 표시만으로는 쓴 날이 되지 않음. 표시가 없는 예전 글은 다시 올리지 않음."""
        self.login()
        self.d.state()
        self.assertNotIn("done", diary.clean_day({"sit": "가", "done": "x"}))
        self.assertEqual(self.d.write(D1, {"done": True}), [])
        self.d.write(D1, {"sit": "가", "done": True})
        self.fs.put("diary", D2, {"sit": "나", "done": True})
        self.c.sync(first=True)
        self.assertIs(self.fs.get("diary", D1)["done"], True)
        self.assertIs(self.d.day(D2)["done"], True)
        n = self.fs.commits
        self.c.sync()
        self.assertEqual(self.fs.commits, n)

    def test_both_ways(self):
        self.login()
        self.d.state()
        self.d.write(D1, {"sit": "가", "score": 0})
        self.fs.put("diary", D2, {"text": "다른 PC", "score": 40})
        self.assertEqual(self.c.sync(first=True)["sync"]["state"], "ok")
        self.assertEqual(self.fs.get("diary", D1)["score"], 0)
        self.assertEqual(self.d.day(D2)["text"], "다른 PC")
        n = self.fs.commits
        self.c.sync()
        self.assertEqual(self.fs.commits, n)                        # 받은 것을 도로 올리지 않음
        with open(self.file("sync.json"), encoding="utf-8") as f:
            self.assertNotIn("다른 PC", f.read())                    # 맞춘 기록에 글이 남지 않음

    def test_first_pull_after_update(self):
        """다이어리가 없던 버전에서 올라온 PC 도, 다른 PC 가 예전에 쓴 것까지 다 받음."""
        self.fs.put("diary", D1, {"text": "예전에 씀"})
        self.fs.put("events", "e", {"base": D1, "title": "나중 일정"})
        self.login()
        last = self.fs.docs["events|e"]["updateTime"]
        for live in (False, True):
            self.c.live, self.c._need_full = live, not live
            self.c._write("sync.json", {"uid": "u1", "last": last, "synced": {}, "seen": {"events": 1, "diary": 1}})
            diary.save({"fresh": False, "owner": "u1"})
            self.c.sync()
            self.d.state()
            self.assertEqual(self.d.day(D1)["text"], "예전에 씀", live)
        self.fs.queries.clear()
        self.c.sync()
        self.assertEqual(self.fs.queries, [])                       # 그다음부터는 다시 안 물음

    def test_lost_file_does_not_delete_server(self):
        self.login()
        self.d.write(D1, {"text": "소중한 글"})
        self.c.sync(first=True)
        os.remove(self.file())
        self.c.sync()
        self.assertFalse(self.fs.get("diary", D1)["deleted"])
        self.assertEqual(self.d.day(D1)["text"], "소중한 글")

    def test_other_account_does_not_get_my_diary(self):
        self.login("u1")
        self.d.write(D1, {"text": "갑의 일기"})
        self.c.sync(first=True)
        self.fs.docs.clear()
        self.login("u2")
        self.c.http = lambda *a, **k: dict(self.fs(*a, **k), user_id="u2") if a[1].startswith(cloud.TOKEN_URL) else self.fs(*a, **k)
        self.assertEqual(self.c.sync(first=True)["sync"]["state"], "ok")
        self.assertIsNone(self.fs.get("diary", D1))
        self.assertEqual(self.d.state()["marks"], [])
        self.login("u1")
        self.c.sync(first=True)
        self.assertEqual(self.d.day(D1)["text"], "갑의 일기")         # 갑이 돌아오면 그대로

    def test_locked_before_login_stays_home(self):
        self.d.write(D1, {"text": "잠가 둔 글"})
        self.d.set_pin("1234")
        c, d = self.pc()                                            # 다시 켬(잠김)
        self.login()
        self.assertEqual(c.sync(first=True)["sync"]["state"], "ok")
        self.assertIsNone(self.fs.get("diary", D1))
        d.unlock("1234")
        c.sync()
        self.assertEqual(self.fs.get("diary", D1)["text"], "잠가 둔 글")

    def test_lock_reaches_other_pc(self):
        self.login()
        self.d.write(D1, {"text": "가"})
        self.d.set_pin("1234", "quit")
        self.c.sync(first=True)
        self.tmp2 = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp2.cleanup)
        os.environ["LOCALAPPDATA"] = self.tmp2.name
        self.login()
        c, d = self.pc()
        d.state()
        d.leave()                                                   # 비밀번호가 오기 전에 한번 열어 봄
        c.sync(first=True)
        self.assertTrue(d.state()["locked"])
        self.assertTrue(d.unlock("1234")["ok"])
        self.assertEqual(d.day(D1)["text"], "가")

    def test_verify_login_must_be_same_account(self):
        self.login("u1")
        out = []
        for uid in ("u2", "u1"):
            self.c.http = lambda *a, **k: {"id_token": "idt", "refresh_token": "r", "expires_in": "3600", "user_id": uid}
            real, cloud._LoginServer = cloud._LoginServer, lambda got: type("S", (), {"port": 1, "state": "s", "close": lambda s: None, "got": staticmethod(got)})()
            try:
                self.c.login_start(open_browser=False, verify=out.append)
            finally:
                cloud._LoginServer = real
            self.c._login.got({"rt": "x", "uid": uid})
        self.assertEqual(out, ["u1"])
        self.assertEqual(self.c.account()["uid"], "u1")


if __name__ == "__main__":
    unittest.main()
