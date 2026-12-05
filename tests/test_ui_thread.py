"""창(WinForms) 속성을 다른 스레드에서 직접 바꾸는 코드가 다시 들어오지 않게 막는 검사.

pythonnet 은 .NET '속성'에 접근할 때 파이썬 실행권(GIL)을 놓지 않는다. 트레이·소켓 스레드에서
창 속성(TopMost 등)을 바꾸면 창 스레드를 기다리는 동안 GIL 을 쥐고 있어서, 창 스레드가 그 순간
파이썬을 부르면 프로그램 전체가 멈춘다('응답 없음', 2026-12-05 기록). 창 스레드에서 해야 하는 일은
main.on_ui_thread() 로 넘긴다.
"""
import os
import re
import unittest

APP = os.path.join(os.path.dirname(__file__), "..", "app")


class UiThreadRuleTest(unittest.TestCase):
    def test_no_on_top_from_threads(self):
        # pywebview 의 window.on_top 은 부른 스레드에서 바로 Form.TopMost 를 바꾼다
        src = open(os.path.join(APP, "main.py"), encoding="utf-8").read()
        self.assertIsNone(re.search(r"\.on_top\s*=", src))
        self.assertNotIn("set_on_top", src)

    def test_bring_to_front_uses_ui_thread(self):
        src = open(os.path.join(APP, "main.py"), encoding="utf-8").read()
        body = src.split("def bring_to_front", 1)[1].split("\ndef ", 1)[0]
        self.assertIn("on_ui_thread(", body)


if __name__ == "__main__":
    unittest.main()
