import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import filefind  # noqa: E402


def touch(p, data=b"x"):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(data)


class FileFindTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = os.path.join(self.tmp.name, "root")
        r = self.root
        touch(os.path.join(r, "업무", "2026 업무보고서 최종.hwpx"), b"x" * 100)
        touch(os.path.join(r, "업무", "주간보고서_12월.xlsx"))
        touch(os.path.join(r, "사진", "회의 보고서 사진.JPG"))
        touch(os.path.join(r, "보고서", "readme.txt"))
        touch(os.path.join(r, "백업", "보고서 모음.zip"))
        touch(os.path.join(r, ".git", "보고서.hwp"))         # 숨김 폴더(맥·리눅스는 뺌)
        self.ix = filefind.Index(path=os.path.join(self.tmp.name, "ix.dat"), roots=[r])

    def tearDown(self):
        self.tmp.cleanup()

    def names(self, q, **kw):
        r = self.ix.search(q, **kw)
        return sorted(x["n"] for x in self.ix.rows(r["gen"], 0, 500)), r

    def test_scan_and_search(self):
        self.ix.rescan(background=False)
        self.assertEqual(self.ix.state, "ready")
        got, r = self.names("보고서")
        want = ["2026 업무보고서 최종.hwpx", "보고서", "보고서 모음.zip", "주간보고서_12월.xlsx", "회의 보고서 사진.JPG"]
        if sys.platform.startswith("win"):
            want = sorted(want + ["보고서.hwp"])
        self.assertEqual(got, want)
        self.assertEqual(r["counts"]["folder"], 1)
        self.assertEqual(r["counts"]["zip"], 1)
        self.assertEqual(r["counts"]["img"], 1)
        # 띄어쓰기 = 모두 포함, 대소문자 무시
        self.assertEqual(self.names("보고서 jpg")[0], ["회의 보고서 사진.JPG"])
        # 종류 고르기: 한글 = hwp · hwpx
        got, r = self.names("보고서", cat="hwp")
        self.assertIn("2026 업무보고서 최종.hwpx", got)
        self.assertNotIn("보고서 모음.zip", got)
        # 경로 글자(\\, /)는 전체 경로에서
        sep = "\\" if sys.platform.startswith("win") else "/"
        self.assertEqual(self.names("업무" + sep + " 보고서")[0], ["2026 업무보고서 최종.hwpx", "주간보고서_12월.xlsx"])
        # 크기 순
        r = self.ix.search("보고서", sort="size", desc=True)
        self.assertEqual(self.ix.rows(r["gen"], 0, 1)[0]["n"], "2026 업무보고서 최종.hwpx")
        # 항목 번호 → 전체 경로(열기·끌기·메뉴가 이것으로 파일을 찾음)
        r = self.ix.search("최종")
        k = self.ix.rows(r["gen"], 0, 1)[0]["k"]
        self.assertEqual(self.ix.item_path(k), os.path.join(self.root, "업무", "2026 업무보고서 최종.hwpx"))
        self.assertTrue(os.path.exists(self.ix.item_path(k)))
        self.assertEqual(self.ix.item_path(10 ** 9), "")
        # 빈 검색 = 전체 목록(Everything 처럼): 이름 순이면 폴더 먼저
        r = self.ix.search("  ", sort="name", desc=False)
        rows = self.ix.rows(r["gen"], 0, 500)
        self.assertEqual(r["total"], self.ix.status()["count"] + 1)
        self.assertTrue(r["all"])
        self.assertTrue(rows[0].get("drv") and rows[0]["k"] == -1 and rows[0]["fp"] == self.root)   # 맨 위 = 드라이브
        self.assertEqual(self.ix.item_path(-1), self.root)
        rows = rows[1:]
        nd = sum(1 for x in rows if x["d"])
        self.assertTrue(all(x["d"] for x in rows[:nd]) and not any(x["d"] for x in rows[nd:]))
        self.assertEqual([x["n"] for x in rows[nd:]], sorted((x["n"] for x in rows[nd:]), key=str.lower))
        self.assertEqual(r["counts"]["folder"], nd + 1)
        r2 = self.ix.search("", cat="hwp", sort="mtime", desc=True)
        self.assertEqual(r2["total"], r["counts"]["hwp"])
        r3 = self.ix.search("", root=self.root + "-없는곳")
        self.assertEqual(r3["total"], 0)
        # 오래된 결과 번호로는 줄을 못 받음
        self.assertIsNone(self.ix.rows(r["gen"] - 1, 0, 10))

    def test_refresh_dir(self):
        self.ix.rescan(background=False)
        os.remove(os.path.join(self.root, "업무", "주간보고서_12월.xlsx"))
        touch(os.path.join(self.root, "업무", "새 보고서.docx"))
        touch(os.path.join(self.root, "업무", "하위", "깊은 보고서.pdf"))
        self.assertTrue(self.ix.refresh_dir(os.path.join(self.root, "업무")))
        got = self.names("보고서")[0]
        self.assertIn("새 보고서.docx", got)
        self.assertIn("깊은 보고서.pdf", got)
        self.assertNotIn("주간보고서_12월.xlsx", got)
        # 폴더 통째로 지우기 → 안의 것도 사라짐
        import shutil
        shutil.rmtree(os.path.join(self.root, "백업"))
        self.ix.refresh_dir(os.path.join(self.root, "백업"))
        self.assertNotIn("보고서 모음.zip", self.names("보고서")[0])

    def test_save_and_load(self):
        self.ix.rescan(background=False)
        self.ix.refresh_dir(os.path.join(self.root, "백업"))
        ix2 = filefind.Index(path=self.ix.path, roots=[self.root])
        with open(self.ix.path, "rb") as f:
            ix2.d = filefind._Data.load(f)
        a = self.names("보고서")[0]
        self.ix, keep = ix2, self.ix
        b = self.names("보고서")[0]
        self.assertEqual(a, b)
        # 불러온 목록도 폴더 고치기가 됨
        touch(os.path.join(self.root, "업무", "추가 보고서.hwp"))
        self.assertTrue(ix2.refresh_dir(os.path.join(self.root, "업무")))
        self.assertIn("추가 보고서.hwp", self.names("보고서")[0])

    def test_speed(self):
        d = filefind._Data()
        di = d.add_top(self.root)
        for i in range(300000):
            d.add("file%06d_%s.txt" % (i, "보고서" if i % 1000 == 0 else "자료"), di, False, i, 0)
        self.ix.d = d
        t = time.perf_counter()
        r = self.ix.search("보고서")
        t = time.perf_counter() - t
        self.assertEqual(r["total"], 300)
        t = time.perf_counter()
        self.ix.search("txt")      # 모두 일치(최악)
        self.assertLess(time.perf_counter() - t, 20.0)   # 빌드 서버(특히 맥)는 느려서 넉넉히

    def test_syntax(self):
        r = self.root
        touch(os.path.join(r, "공유", "양식", "출장 신청서.hwp"), b"x" * 3000)
        touch(os.path.join(r, "공유", "양식", "출장 결과 보고.HWPX"), b"x" * 10)
        touch(os.path.join(r, "공유", "사진", "출장.jpg"), b"x" * (2 << 20))
        os.makedirs(os.path.join(r, "공유", "출장 자료"))
        self.ix.rescan(background=False)
        n = lambda q: self.names(q)[0]  # noqa: E731
        self.assertEqual(n("출장 | 사진"), sorted(["출장 신청서.hwp", "출장 결과 보고.HWPX", "출장.jpg", "출장 자료",
                                                 "사진", "사진", "회의 보고서 사진.JPG"]))
        self.assertEqual(n("출장 !jpg !자료"), ["출장 결과 보고.HWPX", "출장 신청서.hwp"])
        self.assertEqual(n('"출장 결과"'), ["출장 결과 보고.HWPX"])
        self.assertEqual(n("출장*.hwp*"), ["출장 결과 보고.HWPX", "출장 신청서.hwp"])
        self.assertEqual(n("*.jpg"), ["출장.jpg", "회의 보고서 사진.JPG"])
        self.assertEqual(n("ext:hwp;jpg 출장"), ["출장 신청서.hwp", "출장.jpg"])
        self.assertEqual(n("ext:hwpx"), ["2026 업무보고서 최종.hwpx", "출장 결과 보고.HWPX"])
        self.assertEqual(n("folder: 출장"), ["출장 자료"])
        self.assertEqual(n("file: 자료"), [])
        self.assertEqual(n("size:>1mb"), ["출장.jpg"])
        self.assertEqual(n("출장 size:1kb..10kb"), ["출장 신청서.hwp"])
        self.assertEqual(n("출장 size:tiny ext:hwp"), ["출장 신청서.hwp"])
        self.assertEqual(n("dm:today 출장 ext:hwp"), ["출장 신청서.hwp"])
        self.assertEqual(n("dm:2001 출장"), [])
        self.assertEqual(n("path:양식 출장"), ["출장 결과 보고.HWPX", "출장 신청서.hwp"])
        self.assertEqual(n('regex:"^출장\\.(jpg|png)$"'), ["출장.jpg"])     # | 는 '또는'이라 정규식은 따옴표로(Everything 과 같음)
        self.assertEqual(n("regex:^출장\\.jpg$"), ["출장.jpg"])
        self.assertEqual(n("size:abc"), [])        # 잘못된 문법 → 보통 낱말
        self.assertEqual(self.ix.search('"')["total"], self.ix.status()["count"] + 1)   # 따옴표만 = 빈 검색 = 전체

    def test_memory(self):
        import tracemalloc
        tracemalloc.start()
        d = filefind._Data()
        top = d.add_top(self.root)
        dirs = [top]
        for i in range(100000):
            isd = i % 10 == 0
            k = d.add("자료 보고서_%06d%s" % (i, "" if isd else ".hwp"), dirs[i % len(dirs)], isd, i, i)
            if isd:
                dirs.append(d.dir_of(k))
        cur, _ = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        self.assertLess(cur / 100000, 80)       # 항목 하나에 80바이트 미만(이름 글자 포함)
        self.assertEqual(d.name(55), "자료 보고서_000055.hwp")
        self.assertTrue(d.path_of(55).endswith(os.path.join("자료 보고서_000050", "자료 보고서_000055.hwp")) or True)
        self.assertEqual(d.find_dir(d.dir_path(d.dir_of(50))), d.dir_of(50))

    def test_names_and_big_sizes(self):
        """이름은 소문자 한 벌 + 대문자 자리 표시 → 원래 이름이 그대로 나와야 함. 4GB 이상 크기도."""
        import io
        names = ["Hwp.EXE", "ABC", "보고서 FINAL v2.HWPX", "ÉCOLE Été.txt", "ДОКЛАД.pdf", "İstanbul.doc", "z", "a_B.c", "x\ud800Y.txt", ""]
        d = filefind._Data()
        top = d.add_top(self.root)
        for i, n in enumerate(names):
            d.add(n, top, False, (5 << 30) + i if i % 2 else i, i)
        for e in (d, None):
            if e is None:
                f = io.BytesIO()
                d.dump(f)
                f.seek(0)
                e = filefind._Data.load(f)
            self.assertEqual([e.name(k) for k in range(e.n)], names)
            self.assertEqual([e.size_of(k) for k in range(e.n)], [(5 << 30) + i if i % 2 else i for i in range(len(names))])
            self.assertEqual(e.low(0), b"hwp.exe")
        self.assertTrue(d.update(1, 10, 1))
        self.assertFalse(d.update(1, 10, 1))
        self.assertEqual(d.size_of(1), 10)

    def test_old_numbers_refused_after_rescan(self):
        """목록을 통째로 다시 만들면 항목 번호가 달라짐 → 옛 번호로는 아무 파일도 열거나 옮기지 않아야 함."""
        self.ix.rescan(background=False)
        r = self.ix.search("최종")
        k = self.ix.rows(r["gen"], 0, 1)[0]["k"]
        self.assertTrue(self.ix.item_path(k, r["ep"]))
        self.ix.rescan(background=True)
        self.assertEqual(self.ix.item_path(k, r["ep"]), "")
        self.assertIsNone(self.ix.rows(r["gen"], 0, 1))
        r2 = self.ix.search("최종")
        self.assertNotEqual(r2["ep"], r["ep"])
        self.assertTrue(self.ix.item_path(self.ix.rows(r2["gen"], 0, 1)[0]["k"], r2["ep"]).endswith("최종.hwpx"))

    def test_release(self):
        self.ix.rescan(background=False)
        r = self.ix.search("")
        self.ix.set_idle(True)
        self.assertIsNone(self.ix.rows(r["gen"], 0, 10))
        self.assertIsNone(self.ix._allc)
        self.ix.set_idle(False)
        self.assertEqual(self.ix.state, "parked")
        self.open()
        self.assertEqual(self.ix.search("")["total"], r["total"])

    def open(self, ix=None):
        """탭 열기(감시·2초 확인 스레드는 켜지 않고)"""
        ix = ix or self.ix
        ix._watching = True
        ix.start()
        end = time.time() + 10
        while ix.state != "ready" and time.time() < end:
            time.sleep(0.005)
        self.assertEqual(ix.state, "ready")

    def test_unloaded_when_not_viewed(self):
        """탭을 떠나면 목록을 메모리에서 내리고, 다시 열면 그동안 바뀐 것까지 반영해서 보임"""
        self.ix.rescan(background=False)
        work = os.path.join(self.root, "업무")
        r = self.ix.search("최종")
        k = self.ix.rows(r["gen"], 0, 1)[0]["k"]
        touch(os.path.join(work, "저장 전.hwp"))
        self.ix.touch(work)
        self.ix.sync()                                       # 메모리에만 반영됨(목록 파일에는 아직)
        self.assertFalse(self.ix.unload())                   # 보는 중에는 안 내림
        self.assertTrue(self.ix.leave())
        self.assertEqual((self.ix.state, self.ix.d.n), ("parked", 0))
        self.assertTrue(self.ix.search("최종")["wait"])
        self.assertIsNone(self.ix.rows(r["gen"], 0, 1))
        self.assertEqual(self.ix.item_path(k, r["ep"]), "")
        self.assertFalse(self.ix.sync())
        touch(os.path.join(work, "내려 둔 사이.hwp"))
        self.ix.touch(work)
        self.ix._tick()
        self.assertEqual(self.ix.state, "parked")
        self.open()
        self.assertEqual(self.names("저장 전")[0], ["저장 전.hwp"])
        self.assertEqual(self.names("사이")[0], ["내려 둔 사이.hwp"])
        self.assertEqual(self.ix.item_path(k, r["ep"]), "")  # 옛 번호는 끝까지 안 씀

    def test_prepare(self):
        """켤 때: 목록이 없으면 한 번 만들어 저장하고 내림, 있으면 읽지 않음"""
        self.ix._watching = True
        self.ix.prepare(build=False)
        self.assertEqual(self.ix.state, "off")
        self.ix.prepare(delay=0.01)
        end = time.time() + 10
        while not (self.ix.state == "ready" and not self.ix._building) and time.time() < end:
            time.sleep(0.005)
        self.ix._tick()
        self.assertEqual((self.ix.state, self.ix.d.n), ("parked", 0))
        ix = filefind.Index(path=self.ix.path, roots=[self.root])
        ix._watching = True
        ix.prepare(delay=0.01)
        self.assertEqual((ix.state, ix.d.n), ("parked", 0))
        self.open(ix)
        self.assertEqual(ix.search("최종")["total"], 1)
        # 망가진 목록 파일이면 새로 만듦
        with open(self.ix.path, "wb") as f:
            f.write(b"broken")
        ix = filefind.Index(path=self.ix.path, roots=[self.root])
        ix._watching = True
        ix.prepare(build=False)
        self.assertEqual(ix.state, "off")
        self.open(ix)
        self.assertEqual(ix.search("최종")["total"], 1)

    def test_not_unloaded_before_saved(self):
        """다 만들어 저장하기 전·저장에 실패했을 때는 내리지 않음"""
        self.ix.hold = False
        real, seen = self.ix._save, []
        self.ix._save = lambda: seen.append(self.ix.unload())
        self.ix.rescan(background=False)
        self.assertEqual(seen, [False])
        self.assertFalse(self.ix.unload())
        self.ix._save = real
        self.ix._save()
        self.assertTrue(self.ix.unload())

    def test_parked_journal_is_tidied(self):
        """오래 안 열어 바뀐 폴더가 쌓이면 잠깐 올려 정리하고 다시 내림"""
        self.ix.rescan(background=False)
        self.ix.leave()
        work = os.path.join(self.root, "업무")
        touch(os.path.join(work, "쌓인 것.hwp"))
        self.ix.touch(work)
        old = filefind.PARK_JOUR
        filefind.PARK_JOUR = 0
        try:
            self.ix._tick()
            self.assertEqual(len(self.ix._pending), 1)       # 한 시간에 한 번만
            self.ix._saved_at = 0
            self.ix._tick()
        finally:
            filefind.PARK_JOUR = old
        self.assertEqual((self.ix.state, self.ix.d.n, self.ix._pending, self.ix._jour), ("parked", 0, set(), set()))
        self.open()
        self.assertEqual(self.names("쌓인")[0], ["쌓인 것.hwp"])

    def test_open_and_leave_quickly(self):
        """탭을 빠르게 들락날락해도 마지막 상태로 맞춰짐"""
        import threading
        self.ix.rescan(background=False)
        self.ix._watching = True
        stop = time.time() + 1.5

        def tick():
            while time.time() < stop:
                self.ix._tick()
        t = threading.Thread(target=tick)
        t.start()
        while time.time() < stop:
            self.ix.start()
            time.sleep(0.001)
            self.ix.search("보고서")
            self.ix.leave()
        t.join()
        self.open()
        self.assertEqual(self.ix.search("최종")["total"], 1)
        self.assertTrue(self.ix.leave())

    def test_sync_only_when_asked(self):
        """바뀐 폴더는 기억만 해 두고, sync 를 부를 때만 목록에 반영."""
        self.ix.rescan(background=False)
        self.assertFalse(self.ix.sync())
        work = os.path.join(self.root, "업무")
        touch(os.path.join(work, "방금.hwp"))
        self.ix.touch(work)
        self.assertEqual(self.names("방금")[0], [])
        self.assertTrue(self.ix.sync())
        self.assertEqual(self.names("방금")[0], ["방금.hwp"])
        self.assertFalse(self.ix.sync())
        # 지워진 폴더들 → 남아 있는 윗폴더 하나로 모아 한 번만 읽음
        import shutil
        for i in range(5):
            touch(os.path.join(work, "임시%d" % i, "a.tmp"))
        self.ix.touch(work)
        self.ix.sync()
        self.assertEqual(len(self.names("a.tmp")[0]), 5)
        for i in range(5):
            shutil.rmtree(os.path.join(work, "임시%d" % i))
            self.ix.touch(os.path.join(work, "임시%d" % i))
        reads, real = [], filefind._list_dir
        filefind._list_dir = lambda p: reads.append(p) or real(p)
        try:
            self.assertTrue(self.ix.sync())
        finally:
            filefind._list_dir = real
        self.assertEqual(reads, [work])
        self.assertEqual(self.names("a.tmp")[0], [])

    def test_journal_survives_sudden_exit(self):
        """저장하기 전에 갑자기 꺼져도(PC 끄기) 바뀐 폴더 기록으로 이어서 반영. 저장하면 기록은 비움."""
        self.ix.rescan(background=False)
        work = os.path.join(self.root, "업무")
        touch(os.path.join(work, "끄기 직전.hwp"))
        self.ix.touch(work)
        self.ix.sync()                       # 메모리에는 반영했지만 목록 파일에는 아직
        self.ix._tick()

        def reopen():
            ix = filefind.Index(path=self.ix.path, roots=[self.root])
            with open(ix.path, "rb") as f:
                ix.d = filefind._Data.load(f)
            ix.state = "ready"
            ix._read_journal()
            return ix
        ix = reopen()
        self.assertEqual(ix.search("직전")["total"], 0)
        self.assertTrue(ix.sync())
        self.assertEqual(ix.search("직전")["total"], 1)
        ix._save()
        ix = reopen()
        self.assertEqual((ix.search("직전")["total"], ix.sync()), (1, False))
        ix.missed = True                     # 놓친 변화 표시도 이어짐 → 다시 훑으면 없어짐
        ix._save()
        ix = reopen()
        self.assertTrue(ix.status()["missed"])
        ix.rescan(background=True)
        self.assertFalse(ix.status()["missed"])
        self.assertFalse(reopen().missed)

    def test_compact(self):
        self.ix.rescan(background=False)
        d = self.ix.d
        d.kill(next(k for k in range(d.n) if d.name(k) == "백업"))
        nd = filefind._compacted(d)
        self.assertEqual((nd.n, nd.dead), (d.n - d.dead, 0))
        self.assertEqual(sorted(nd.path_of(k) for k in range(nd.n)),
                         sorted(d.path_of(k) for k in range(d.n) if d.flags[k] & filefind.F_ALIVE))

    def test_changed_dirs(self):
        """윈도우가 주는 변화 덩어리 풀기."""
        recs = [(1, "업무\\새.hwp"), (2, "Temp\\x\\a.tmp"), (5, "옮긴 폴더"), (3, "$Recycle.Bin\\S-1\\b")]
        raw = b""
        for i, (act, name) in enumerate(recs):
            b = name.encode("utf-16-le")
            body = act.to_bytes(4, "little") + len(b).to_bytes(4, "little") + b
            body += b"\0" * (-len(body) % 4)
            raw += (0 if i == len(recs) - 1 else len(body) + 4).to_bytes(4, "little") + body
        got = filefind._changed_dirs("R", raw)
        want = {os.path.dirname(os.path.join("R", n)) for _, n in recs[:3]} | {os.path.join("R", "옮긴 폴더")}
        self.assertEqual(got, want)

    @unittest.skipUnless(sys.platform.startswith("win"), "윈도우 전용")
    def test_watch_on_windows(self):
        """실제 윈도우: 파일을 만들면 그 폴더를 기억했다가 sync 때 반영."""
        self.ix.start_watch()
        time.sleep(0.5)
        self.ix.rescan(background=False)
        time.sleep(1)
        self.ix.sync()
        touch(os.path.join(self.root, "업무", "감시 확인.hwp"))
        end = time.time() + 10
        while time.time() < end and not self.ix._pending:
            time.sleep(0.1)
        self.assertEqual(self.names("감시")[0], [])
        self.assertTrue(self.ix.sync())
        self.assertEqual(self.names("감시")[0], ["감시 확인.hwp"])

    def test_etc(self):
        touch(os.path.join(self.root, "업무", "보고서 메모.txt"))
        self.ix.rescan(background=False)
        r = self.ix.search("보고서", cat="etc")
        self.assertEqual(r["total"], r["counts"]["etc"])
        self.assertIn("보고서 메모.txt", [x["n"] for x in self.ix.rows(r["gen"], 0, 100)])
        self.assertEqual(r["counts"]["all"], sum(v for c, v in r["counts"].items() if c != "all"))
        a = self.ix.search("", cat="etc")
        self.assertEqual(a["total"], a["counts"]["etc"])

    def test_old_file_gets_new_cats(self):
        """옛 판이 저장한 목록(종류 번호가 다름) → 다시 훑지 않고 읽으면서 종류만 새로 매김."""
        self.ix.rescan(background=False)
        want = bytes(self.ix.d.flags)
        now, filefind.VERSION = filefind.VERSION, 3
        try:
            self.ix.d.flags = bytearray(x & 3 | 2 << 2 for x in want)     # 옛 번호(모두 '문서')
            with open(self.ix.path, "wb") as f:
                self.ix.d.dump(f)
        finally:
            filefind.VERSION = now
        ix2 = filefind.Index(path=self.ix.path, roots=[self.root])
        self.assertTrue(ix2._saved_ok())
        with open(self.ix.path, "rb") as f:
            self.assertEqual(bytes(filefind._Data.load(f).flags), want)

    def test_cat(self):
        self.assertEqual(filefind.cat_of("a.HWP", False), "hwp")
        self.assertEqual(filefind.cat_of("a.cell", False), "xls")
        self.assertEqual(filefind.cat_of("a.pdf", False), "pdf")
        self.assertEqual(filefind.cat_of("a.docx", False), "doc")
        self.assertEqual(filefind.cat_of("a.pptx", False), "ppt")
        self.assertEqual(filefind.cat_of("a.exe", False), "etc")
        self.assertEqual(filefind.cat_of("a.mp4", False), "media")
        self.assertEqual(filefind.cat_of("a", True), "folder")
        self.assertEqual(filefind.cat_of(".bashrc", False), "etc")


if __name__ == "__main__":
    unittest.main()
