import itertools
import os
import stat
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import tempkeep  # noqa: E402

WIN = sys.platform.startswith("win")


_tick = itertools.count(1)


def put(p, data):
    """쓸 때마다 고친 시각이 확실히 달라지게(시험은 사람보다 훨씬 빨라 같은 시각이 될 수 있음)"""
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(data)
    t = time.time_ns() + next(_tick) * 20_000_000
    os.utime(p, ns=(t, t))


def read(p):
    with open(p, "rb") as f:
        return f.read()


class Clock:
    def __init__(self):
        self.t = time.time()

    def __call__(self):
        return self.t


class TempKeepTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = os.path.join(self.tmp.name, "Temp")
        self.home = os.path.join(self.tmp.name, "보관함")
        os.makedirs(self.root)
        self.clock = Clock()
        self.said, self.bad = [], []
        self.k = self.make()

    def tearDown(self):
        self.k.close()
        for b, _d, fs in os.walk(self.tmp.name):
            for f in fs:
                try:
                    os.chmod(os.path.join(b, f), stat.S_IWRITE | stat.S_IREAD)
                except OSError:
                    pass
        self.tmp.cleanup()

    def make(self):
        return tempkeep.Keeper(os.path.join(self.tmp.name, "tempkeep.json"), roots=[self.root], home=self.home, clock=self.clock,
                               on_saved=lambda n, f: self.said.append((n, f)), on_error=self.bad.append)

    def step(self, p, data=None, wait=30, action=3):
        """파일이 바뀌고(알림) wait 초 뒤"""
        if data is not None:
            put(p, data)
        self.k.event(p, action)
        self.clock.t += 1
        self.k.tick()
        self.clock.t += wait

    def copies(self):
        return sorted(os.path.join(b, f) for b, _d, fs in os.walk(self.home) for f in fs if not f.endswith(".part"))

    def test_only_edited(self):
        p = os.path.join(self.root, "MicrosoftEdgeDownloads", "ab-12", "민원 처리 결과.hwp")
        self.step(p, b"orig", action=1)
        self.assertEqual(self.copies(), [])                 # 열기만 한 문서는 안 남김
        self.step(p, b"edit one")
        self.step(p)                                        # 내용이 그대로인 변화
        self.step(p, b"edit two!")
        st = self.k.state()
        self.assertEqual(len(st["docs"]), 1)
        d = st["docs"][0]
        self.assertEqual((d["name"], d["from"], d["left"], len(d["vers"])), ("민원 처리 결과.hwp", "Edge에서 연 문서", 30, 2))
        self.assertEqual(read(self.k.find(d["id"])[1]), b"edit two!")
        self.assertEqual(read(self.k.find(d["id"], d["vers"][1]["k"])[1]), b"edit one")
        self.assertEqual(self.said, [("민원 처리 결과.hwp", True), ("민원 처리 결과.hwp", False)])
        f = self.k.find(d["id"])[1]
        self.assertRegex(os.path.basename(f), r"^민원 처리 결과 \(\d\d시 \d\d분( \d\d초)?\)\.hwp$")
        self.assertFalse(os.stat(f).st_mode & stat.S_IWRITE)      # 사본은 읽기 전용
        self.assertEqual(read(p), b"edit two!")                   # 원본은 그대로

    def test_other_files_ignored(self):
        for n in ("~$보고서.docx", "a.tmp", "x.hwp.crdownload", "사진.jpg"):
            self.assertFalse(tempkeep.is_doc(n), n)
        self.assertTrue(tempkeep.is_doc("보고서.HWPX"))

    def test_slow_download(self):
        p = os.path.join(self.root, "a.xlsx")
        self.step(p, b"", wait=1, action=1)
        self.step(p, b"half", wait=1)
        self.step(p, b"whole file")
        self.assertEqual(self.copies(), [])
        self.step(p, b"edited")
        self.assertEqual(len(self.copies()), 1)

    def test_excel_style_save(self):
        """새 파일을 쓰고 이름을 바꿔 덮는 저장"""
        p, t = os.path.join(self.root, "예산.xlsx"), os.path.join(self.root, "A1B2C3")
        self.step(p, b"orig", action=1)
        put(t, b"new book")
        self.k.event(p, 4)
        os.replace(t, p)
        self.step(p, action=5)
        self.assertEqual([read(c) for c in self.copies()], [b"new book"])

    def test_reopened_document(self):
        """같은 자리에 다시 내려받은 문서는 저장이 아님 · 지워졌다 새로 생기면 새 문서"""
        p = os.path.join(self.root, "문서.hwp")
        self.step(p, b"orig", action=1)
        self.step(p, b"edit")
        self.step(p, b"orig")
        self.assertEqual(len(self.copies()), 1)
        os.remove(p)
        self.k.event(p, 2)
        self.clock.t += 60
        self.step(p, b"another document", action=1)
        self.assertEqual(len(self.copies()), 1)
        self.step(p, b"another edited")
        self.assertEqual(len(self.k.state()["docs"]), 2)

    def test_delete_and_create_while_saving(self):
        p = os.path.join(self.root, "문서.hwp")
        self.step(p, b"orig", action=1)
        os.remove(p)
        self.k.event(p, 2)
        self.clock.t += 0.2
        self.step(p, b"saved", action=1)
        self.assertEqual(len(self.copies()), 1)

    def test_existing_document(self):
        p = os.path.join(self.root, "전부터.docx")
        put(p, b"before")
        self.k.seed()
        self.step(p, b"after!", wait=0)
        self.assertEqual([read(c) for c in self.copies()], [b"after!"])

    def test_created_while_seeding(self):
        """켜자마자 훑는 사이 새로 열린 문서를 '저장'으로 잘못 보지 않음"""
        p = os.path.join(self.root, "받는 중.hwp")
        self.k.began = time.time() - 1
        self.k.seeded = False
        put(p, b"half")
        self.k.event(p, 1)
        self.k.seed()
        self.step(p, b"whole file")
        self.assertEqual(self.copies(), [])
        self.step(p, b"edited later")
        self.assertEqual([read(c) for c in self.copies()], [b"edited later"])

    def test_locked_then_free(self):
        p = os.path.join(self.root, "문서.hwp")
        self.step(p, b"orig", action=1)
        real, tempkeep._open_shared = tempkeep._open_shared, lambda x: (_ for _ in ()).throw(PermissionError(13, "locked"))
        try:
            self.step(p, b"edit", wait=3)
            self.k.tick()
            self.assertEqual(self.copies(), [])
        finally:
            tempkeep._open_shared = real
        self.clock.t += 3
        self.k.tick()
        self.assertEqual([read(c) for c in self.copies()], [b"edit"])

    def test_version_limit_period_and_cap(self):
        p = os.path.join(self.root, "문서.hwp")
        self.step(p, b"orig", action=1)
        for i in range(13):
            self.step(p, b"edit %d" % i, wait=61)
        self.assertEqual(len(self.copies()), 10)
        put(os.path.join(self.home, "내 파일.txt"), b"mine")
        self.clock.t += 31 * 86400
        self.assertEqual(self.k.state()["docs"], [])
        self.assertEqual([os.path.basename(c) for c in self.copies()], ["내 파일.txt"])   # 우리가 만든 것만 지움
        # 최대 용량: 오래된 것부터, 방금 것은 남김
        q = os.path.join(self.root, "큰 문서.pptx")
        self.step(q, b"0", action=1)
        self.step(q, b"1" * 100)
        self.step(q, b"2" * 100)
        for v in self.k.docs[0]["vers"]:
            v["size"] = 3 << 30
        self.k.prune()
        self.assertEqual([read(c)[:1] for c in self.copies() if c.endswith(".pptx")], [b"2"])

    def test_user_removed_copy(self):
        p = os.path.join(self.root, "문서.hwp")
        self.step(p, b"orig", action=1)
        self.step(p, b"one")
        c = self.copies()[0]
        os.chmod(c, stat.S_IWRITE | stat.S_IREAD)
        os.remove(c)
        self.assertEqual(self.k.state()["docs"], [])

    def test_restart_delete_export(self):
        p = os.path.join(self.root, "문서.hwp")
        self.step(p, b"orig", action=1)
        self.step(p, b"one")
        self.k = self.make()
        self.k.seed()
        self.step(p, b"two two")                            # 다시 켜도 같은 문서에 이어서
        d = self.k.state()["docs"][0]
        self.assertEqual(len(d["vers"]), 2)
        out = os.path.join(self.tmp.name, "바탕", "문서.hwp")
        os.makedirs(os.path.dirname(out))
        self.assertTrue(self.k.export(d["id"], d["vers"][1]["k"], out))
        self.assertEqual(read(out), b"one")
        self.assertTrue(os.stat(out).st_mode & stat.S_IWRITE)
        self.assertTrue(self.k.delete(d["id"]))
        self.assertEqual((self.copies(), os.listdir(self.home)), ([], []))
        self.step(p, b"three")
        self.assertEqual(len(self.k.state()["docs"]), 1)

    def test_settings(self):
        self.assertEqual(self.k.set(days=7, gb=5), "")
        self.assertEqual(self.k.set(days=9999, gb=0), "")
        self.assertTrue(self.k.set(dir=os.path.join(self.root, "안")))      # 임시 폴더 안은 안 됨
        self.assertTrue(self.k.set(add=os.path.abspath(os.sep)))            # 드라이브 전체는 안 됨
        self.assertTrue(self.k.set(add=self.home))
        more = os.path.join(self.tmp.name, "업무")
        os.makedirs(more)
        self.assertEqual(self.k.set(add=more), "")
        new = os.path.join(self.tmp.name, "새 보관함")
        self.assertEqual(self.k.set(dir=new), "")
        st = self.make().state()
        self.assertEqual((st["days"], st["gb"], st["extra"], st["dir"], st["on"]), (7, 5, [more], new, False))
        self.k.event(os.path.join(self.home, "2026-12-23", "문서.hwp"))      # 예전 보관 폴더도 살펴보지 않음
        self.assertEqual(self.k.pend, {})

    def test_home_failure_told_once(self):
        put(self.home, b"not a folder")
        p = os.path.join(self.root, "문서.hwp")
        self.step(p, b"orig", action=1)
        self.step(p, b"edit", wait=40)
        self.k.tick()
        self.assertEqual(self.bad, ["문서.hwp"])
        self.assertTrue(self.k.state()["err"])
        os.remove(self.home)
        self.clock.t += 40
        self.k.tick()
        self.assertEqual((len(self.copies()), self.k.state()["err"]), (1, ""))

    def test_held_open_save_found_by_poll(self):
        """알림이 오지 않아도(문서를 붙잡은 채 저장) 최근에 연 문서는 찾아냄"""
        p = os.path.join(self.root, "문서.hwp")
        self.step(p, b"orig", action=1)
        self.assertEqual(self.k.poll(), 1)
        self.assertEqual(self.k.pend, {})
        put(p, b"saved, no event")
        self.k.poll()
        self.clock.t += 1
        self.k.tick()
        self.assertEqual([read(c) for c in self.copies()], [b"saved, no event"])
        self.clock.t += tempkeep.POLL_AGE + 60
        self.assertEqual(self.k.poll(), 0)                  # 오래된 문서는 더 안 봄

    def test_still_writing(self):
        p = os.path.join(self.root, "문서.hwp")
        self.step(p, b"orig", action=1)
        put(p, b"half")
        os.utime(p, (1, 1))
        self.k.event(p)
        put(p, b"whole document")
        self.clock.t += 1
        self.k.tick()
        self.assertEqual(self.copies(), [])
        self.clock.t += 1
        self.k.tick()
        self.assertEqual([read(c) for c in self.copies()], [b"whole document"])

    @unittest.skipUnless(WIN, "윈도우 전용")
    def test_short_names(self):
        """짧은 이름(8.3)과 보통 이름은 같은 폴더"""
        import ctypes
        d = os.path.join(self.root, "긴 이름을 가진 폴더")
        os.makedirs(d)
        buf = ctypes.create_unicode_buffer(1024)
        ctypes.windll.kernel32.GetShortPathNameW(ctypes.c_wchar_p(d), buf, 1024)
        for n in ("", "없는 파일.hwp", os.path.join("없는 폴더", "문서.hwp")):
            self.assertEqual(tempkeep._key(os.path.join(buf.value, n)), tempkeep._key(os.path.join(d, n)))

    def wait_copies(self, n, sec=15):
        end = time.time() + sec
        while len(self.copies()) < n and time.time() < end:
            time.sleep(0.1)
        return [read(c) for c in self.copies()]

    @unittest.skipUnless(WIN, "윈도우 전용")
    def test_real_watch(self):
        self.k = tempkeep.Keeper(os.path.join(self.tmp.name, "real.json"), roots=[self.root], home=self.home)
        seen, real = [], self.k.event
        self.k.event = lambda p, a=3: (seen.append((a, os.path.basename(p))), real(p, a))
        old = tempkeep.GRACE
        tempkeep.GRACE = 0.1
        try:
            self.assertEqual(self.k.set(on=True), "")
            self.assertTrue(self.k.watching)
            p = os.path.join(self.root, "Temp1_자료.zip", "실제 문서.hwp")
            put(p, b"orig")
            time.sleep(2.5)
            self.assertEqual(self.copies(), [])
            self.assertIn((1, "실제 문서.hwp"), seen)
            tempkeep.POLL, poll = 3600, tempkeep.POLL       # 알림만으로 찾는지
            time.sleep(poll + 0.5)
            put(p, b"edited")
            t = time.time()
            self.assertEqual(self.wait_copies(1), [b"edited"], (seen, self.k.known, self.k.pend))
            self.assertLess(time.time() - t, 5)
            self.assertEqual(self.k.state()["docs"][0]["from"], "압축 파일에서 연 문서")
            tempkeep.POLL = poll
            put(os.path.join(self.root, "깨우기.hwp"), b"x")
            time.sleep(2)
            with open(p, "r+b") as f:                       # 문서를 붙잡은 채 저장
                f.write(b"edited while open")
                f.flush()
                got = self.wait_copies(2)
            self.assertIn(b"edited while open", got, (seen, self.k.known, self.k.pend))
            time.sleep(2)
            put(p, b"last save")                            # 저장하자마자 프로그램 끄기
            time.sleep(0.3)
            t = time.time()
            self.k.close()
            self.assertLess(time.time() - t, 4)
            self.assertIn(b"last save", self.wait_copies(3, 0), (seen, self.k.known, self.k.pend))
        finally:
            tempkeep.GRACE = old


if __name__ == "__main__":
    unittest.main()
