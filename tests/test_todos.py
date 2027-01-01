import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import scheduler  # noqa: E402


class TodosTest(unittest.TestCase):
    def test_empty_has_default_list(self):
        out = scheduler.clean_todos(None)
        self.assertEqual(out["lists"], [{"id": "work", "name": "업무", "color": ""}])
        self.assertEqual(out["items"], [])
        self.assertEqual(out["cur"], "work")
        self.assertEqual((out["view"], out["by"]), ("all", "date"))

    def test_clean_items(self):
        out = scheduler.clean_todos({
            "lists": [{"id": "a", "name": " 업무 ", "color": "blue"}, {"id": "a", "name": "중복"},
                      {"id": "b", "name": "개인", "color": "<x>"}, {"id": "c", "name": ""}],
            "items": [
                {"id": "1", "list": "a", "title": " 보고서 ", "start": "2026-12-14", "end": "2026-12-10", "cal": True,
                 "subs": [{"id": "s", "t": "표", "done": True}, {"t": ""}], "order": "3", "star": 1, "pin": "5"},
                {"id": "2", "list": "zz", "title": "목록 없음", "end": "2026-12-11"},
                {"id": "3", "list": "b", "title": "날짜 이상", "start": "2026-13-40", "cal": True},
                {"id": "", "title": "아이디 없음"}, {"id": "4", "title": ""}, "x",
            ],
            "cur": "b", "view": "b", "by": "added", "sort": "due",
        })
        self.assertEqual([l["id"] for l in out["lists"]], ["a", "b"])
        self.assertEqual(out["lists"][0], {"id": "a", "name": "업무", "color": "blue"})
        self.assertEqual(out["lists"][1]["color"], "")
        it1, it2, it3 = out["items"]
        self.assertEqual((it1["title"], it1["start"], it1["end"], it1["cal"], it1["star"], it1["order"]),
                         ("보고서", "2026-12-10", "2026-12-14", True, True, 3.0))
        self.assertEqual(it1["subs"], [{"id": "s", "t": "표", "done": True}])
        self.assertEqual((it1["pin"], it2["pin"]), (5, 0))
        self.assertEqual((it2["list"], it2["start"], it2["end"]), ("a", "2026-12-11", "2026-12-11"))
        self.assertEqual((it3["start"], it3["end"], it3["cal"]), ("", "", False))
        self.assertEqual((out["cur"], out["view"], out["by"]), ("b", "b", "added"))
        self.assertNotIn("sort", out)   # 예전 정렬 값은 버림
        self.assertEqual(scheduler.clean_todos({"view": "없는 목록", "by": "x"})["view"], "all")
        self.assertFalse(scheduler.clean_todos({})["hide"])          # 완료한 일은 기본으로 보임
        self.assertTrue(scheduler.clean_todos({"hide": True})["hide"])
        two = {"lists": [{"id": "a", "name": "가"}, {"id": "b", "name": "나"}]}
        self.assertEqual(scheduler.clean_todos({**two, "fold": ["b", "없음", 3]})["fold"], ["b"])   # 접어 둔 목록
        self.assertEqual(scheduler.clean_todos({**two, "fold": "b"})["fold"], [])

    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(scheduler, "data_dir", return_value=d):
            self.assertEqual(scheduler.load_todos()["lists"][0]["name"], "업무")
            data = {"lists": [{"id": "w", "name": "업무"}], "items": [{"id": "1", "list": "w", "title": "할 일"}]}
            self.assertTrue(scheduler.save_todos(data))
            got = scheduler.load_todos()
            self.assertEqual(got["items"][0]["title"], "할 일")
            self.assertEqual(got["cur"], "w")


if __name__ == "__main__":
    unittest.main()
