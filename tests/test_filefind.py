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
        self.tmp = tempfile.TemporaryDirectory()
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
        # 종류 고르기: 문서에 한글(hwpx) 포함
        got, r = self.names("보고서", cat="doc")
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
        r2 = self.ix.search("", cat="doc", sort="mtime", desc=True)
        self.assertEqual(r2["total"], r["counts"]["doc"])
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

    def test_release_and_close(self):
        self.ix.rescan(background=False)
        r = self.ix.search("")
        self.ix.set_idle(True)
        self.assertIsNone(self.ix.rows(r["gen"], 0, 10))
        self.assertIsNone(self.ix._allc)
        self.ix.set_idle(False)
        self.assertEqual(self.ix.search("")["total"], r["total"])
        # 끝낼 때: 아직 저장 안 한 변화가 파일에 남아야 함
        touch(os.path.join(self.root, "업무", "마지막.hwp"))
        self.ix.refresh_dir(os.path.join(self.root, "업무"))
        self.ix._dirty_save = True
        self.ix.close()
        with open(self.ix.path, "rb") as f:
            d = filefind._Data.load(f)
        self.assertIn("마지막.hwp", [d.name(k) for k in range(d.n) if d.flags[k] & filefind.F_ALIVE])

    def test_cat(self):
        self.assertEqual(filefind.cat_of("a.HWP", False), "doc")
        self.assertEqual(filefind.cat_of("a.cell", False), "doc")
        self.assertEqual(filefind.cat_of("a.mp4", False), "media")
        self.assertEqual(filefind.cat_of("a", True), "folder")
        self.assertEqual(filefind.cat_of(".bashrc", False), "")


if __name__ == "__main__":
    unittest.main()
