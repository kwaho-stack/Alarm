#!/usr/bin/env python3
"""
초과근무 알리미 (OTAlarm) — Windows 데스크톱, pywebview
======================================================

- 세로 창(크기 고정·최대화 불가), X 로 닫으면 트레이로 내려감
- Windows 로그인 시 트레이로 자동 실행
- 초과근무 기록 알람 / 키 비활성화(for-officer 와 동일)

개발 실행:
    pip install -r requirements.txt
    python app/main.py
"""

import datetime as _dt
import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

if getattr(sys, "frozen", False):
    ROOT = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
else:
    ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import auth  # noqa: E402
import keylock  # noqa: E402
import scheduler  # noqa: E402
from icon import make_icon  # noqa: E402

APP_NAME = "OTAlarm"
APP_TITLE = "인사랑 스케줄러"
WIN_W, WIN_H = 1076, 793   # 제목줄을 직접 그림(frameless) — 화면 내용 크기는 이전과 같음      # 오른쪽 여백 = 왼쪽(사이드바~카드) 간격
SINGLE_PORT = 17656
DAYS_KO = "월화수목금토일"


# ---------------------------------------------------------------- 단일 인스턴스
def _notify_existing():
    try:
        s = socket.create_connection(("127.0.0.1", SINGLE_PORT), timeout=0.7)
    except OSError:
        return False
    try:
        s.sendall(b"show")
    except OSError:
        pass
    finally:
        try:
            s.close()
        except OSError:
            pass
    return True


def _start_single_listener(show):
    try:
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.bind(("127.0.0.1", SINGLE_PORT))
        srv.listen(5)
    except OSError:
        return None

    def _loop():
        while True:
            try:
                conn, _ = srv.accept()
            except OSError:
                break
            try:
                conn.recv(16)
                conn.close()
            except OSError:
                pass
            show()

    threading.Thread(target=_loop, daemon=True).start()
    return srv


# ---------------------------------------------------------------- 창 모양
_HWND = 0          # 창 핸들(최소화에 사용)
_WNDPROC = None    # 창 메시지 가로채기 콜백(가비지 수거 방지용으로 붙잡아 둠)


def style_window(window):
    """제목줄을 직접 그리는(frameless) 창을 윈도우의 '보통 창'처럼 보이게 한다.

    테두리 없는 창은 윈도우가 최소화/복원 애니메이션과 그림자를 생략한다.
    그래서 제목줄 스타일(WS_CAPTION)을 다시 붙이고, 그 제목줄 영역의 크기를 0 으로
    계산하게(WM_NCCALCSIZE → 0) 해서 화면에는 안 보이게 한다.
    → 최소화 애니메이션·작업표시줄 클릭 최소화·창 그림자가 돌아온다(제목줄은 그대로 없음)."""
    global _HWND, _WNDPROC
    if not sys.platform.startswith("win"):
        return
    try:
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        hwnd = 0
        try:
            hwnd = int(window.native.Handle.ToInt64())
        except Exception:
            hwnd = u.FindWindowW(None, APP_TITLE) or 0
        if not hwnd:
            return
        _HWND = hwnd

        # 1) 제목줄 영역을 0 으로 계산하게 창 메시지를 가로챔(한 번만)
        if _WNDPROC is None:
            LRESULT = ctypes.c_ssize_t
            WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
            set_long = getattr(u, "SetWindowLongPtrW", None) or u.SetWindowLongW
            set_long.restype = ctypes.c_void_p
            set_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
            u.CallWindowProcW.restype = LRESULT
            u.CallWindowProcW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
            old = [None]

            def proc(h, msg, wp, lp):
                try:
                    if msg == 0x0083 and wp:      # WM_NCCALCSIZE: 창 전체를 화면 영역으로
                        return 0
                    return u.CallWindowProcW(old[0], h, msg, wp, lp)
                except Exception:
                    return 0

            cb = WNDPROC(proc)
            old[0] = set_long(hwnd, -4, ctypes.cast(cb, ctypes.c_void_p))   # GWLP_WNDPROC
            if old[0]:
                _WNDPROC = cb

        h = ctypes.c_void_p(hwnd)
        if _WNDPROC is not None:
            # 2) 제목줄·최소화 스타일 붙이고 다시 계산
            GWL_STYLE = -16
            WS_CAPTION, WS_SYSMENU, WS_MINIMIZEBOX = 0x00C00000, 0x00080000, 0x00020000
            st = u.GetWindowLongW(h, GWL_STYLE)
            u.SetWindowLongW(h, GWL_STYLE, st | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX)
            # SWP_NOSIZE|NOMOVE|NOZORDER|NOACTIVATE|FRAMECHANGED
            u.SetWindowPos(h, 0, 0, 0, 0, 0, 0x1 | 0x2 | 0x4 | 0x10 | 0x20)

            # 3) 그림자: 창 틀을 화면 안쪽으로 1px 확장
            class MARGINS(ctypes.Structure):
                _fields_ = [("l", ctypes.c_int), ("r", ctypes.c_int), ("t", ctypes.c_int), ("b", ctypes.c_int)]
            ctypes.windll.dwmapi.DwmExtendFrameIntoClientArea(h, ctypes.byref(MARGINS(0, 0, 0, 1)))

        def dwm(attr, value):
            v = ctypes.c_uint(value)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(h, attr, ctypes.byref(v), ctypes.sizeof(v))

        dwm(33, 2)            # DWMWA_WINDOW_CORNER_PREFERENCE: 둥근 모서리(Windows 11)
        dwm(34, 0x00E3E3E3)   # DWMWA_BORDER_COLOR: 옅은 회색 테두리(Windows 11)
    except Exception:
        pass


# ---------------------------------------------------------------- 자동 실행
def register_autostart():
    """로그인 시 트레이로 자동 실행(HKCU Run). 빌드된 exe 에서만."""
    if not (sys.platform.startswith("win") and getattr(sys, "frozen", False)):
        return
    try:
        import winreg
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                           r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE)
        winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, f'"{sys.executable}" --background')
        winreg.CloseKey(k)
    except Exception:
        pass


def _safe(fn):
    try:
        fn()
    except Exception:
        pass


# ---------------------------------------------------------------- 앱
class App:
    def __init__(self):
        self.window = None
        self.tray = None
        self.quitting = False
        self.hint_shown = False
        self.store = scheduler.Store()
        self.scheduler = scheduler.Scheduler(self.store, self.fire)
        self.last_done = self.store.last_fired()   # 마지막 자동 작동 시각
        self.activated = auth.is_activated()        # 최초 1회 비밀번호 인증 여부
        self._services_started = False

    def start_services(self):
        """인증된 뒤에만: 키 잠금 적용 · 자동 실행 등록 · 트레이 · 알람 스케줄러."""
        if self._services_started:
            return
        self._services_started = True
        try:
            keylock.load_and_apply()
        except Exception:
            pass
        register_autostart()
        self.start_tray()
        self.scheduler.start()

    def unlock(self, password):
        if self.activated:
            return True
        if not auth.activate(password):
            time.sleep(1.0)   # 마구 대입 방지용 지연
            return False
        self.activated = True
        self.start_services()
        return True

    def show(self):
        w = self.window
        if not w:
            return
        for fn in ("restore", "show"):
            try:
                getattr(w, fn)()
            except Exception:
                pass
        try:
            w.on_top = True
            w.on_top = False
        except Exception:
            pass

    def on_closing(self):
        if self.quitting or self.tray is None or not self.activated:
            return True
        try:
            self.window.hide()
        except Exception:
            pass
        # 숨긴 상태에서 다음 인사말로 미리 바꿔 둠 → 다시 열면 이미 바뀌어 있음.
        # (closing 핸들러 안에서 evaluate_js 를 직접 부르면 막힐 수 있어 별도 스레드)
        w = self.window
        threading.Thread(
            target=lambda: _safe(lambda: w.evaluate_js("window.onHidden && window.onHidden()")),
            daemon=True,
        ).start()
        if not self.hint_shown:
            self.hint_shown = True
            self.notify(APP_TITLE, "트레이에서 계속 실행 중입니다.")
        return False

    def quit(self):
        self.quitting = True
        try:
            if self.tray:
                self.tray.stop()
        except Exception:
            pass
        try:
            self.window.destroy()
        except Exception:
            pass

    def start_tray(self):
        try:
            import pystray
            img = make_icon(64)
        except Exception:
            return None
        menu = pystray.Menu(
            pystray.MenuItem("열기", lambda icon, item: self.show(), default=True),
            pystray.MenuItem("알람 테스트", lambda icon, item: self.fire(None)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("종료", lambda icon, item: self.quit()),
        )
        self.tray = pystray.Icon(APP_NAME, img, APP_TITLE, menu)
        threading.Thread(target=self.tray.run, daemon=True).start()
        return self.tray

    def notify(self, title, body):
        try:
            if self.tray is not None:
                self.tray.notify(str(body), str(title))
                return True
        except Exception:
            pass
        return False

    def fire(self, at):
        """알람: 윈도우 알림 + 초과근무 페이지 열기."""
        self.notify(scheduler.TITLE, scheduler.MESSAGE)
        try:
            webbrowser.open(scheduler.URL)
        except Exception:
            pass
        self.last_done = at or _dt.datetime.now()
        try:
            if self.window:
                stamp = self.last_done.strftime("%H:%M")
                self.window.evaluate_js(f"window.onAlarmFired && window.onAlarmFired({stamp!r})")
        except Exception:
            pass

    def status(self):
        now = _dt.datetime.now()
        info = scheduler.day_info(now)
        minute = self.store.get_minute()
        enabled = self.store.get_enabled()
        nx = scheduler.next_slot(minute, now) if enabled else None
        nxt = None
        if nx:
            if nx.date() == now.date():
                day = "오늘"
            elif nx.date() == (now + _dt.timedelta(days=1)).date():
                day = "내일"
            else:
                day = DAYS_KO[nx.weekday()] + "요일"
            nxt = f"{day} {nx:%H:%M}"
        return {
            "date": f"{now.year}년 {now.month}월 {now.day}일 {DAYS_KO[now.weekday()]}요일",
            "holiday": info["holiday"],
            "reason": info["reason"],
            "minute": minute,
            "enabled": enabled,
            "ot": scheduler.ot_capacity(now),
            "next": nxt,
            "last_done": (f"{self.last_done:%H:%M}"
                          if self.last_done and self.last_done.date() == now.date() else None),
        }


class JsApi:
    def __init__(self, app):
        self._app = app

    def unlock(self, password):
        return {"ok": self._app.unlock(password)}

    def get_state(self):
        if not self._app.activated:
            return {"locked": True}
        try:
            kl = keylock._load() or {}
        except Exception:
            kl = {}
        st = self._app.status()
        st.update({"keylock": kl, "desktop": sys.platform.startswith("win")})
        return st

    def get_status(self):
        if not self._app.activated:
            return {"locked": True}
        return self._app.status()

    def set_minute(self, minute):
        if not self._app.activated:
            return {"locked": True}
        self._app.store.set_minute(minute)
        return self._app.status()

    def set_enabled(self, on):
        if not self._app.activated:
            return {"locked": True}
        self._app.scheduler.set_enabled(bool(on))
        return self._app.status()

    def open_page(self):
        if not self._app.activated:
            return False
        try:
            webbrowser.open(scheduler.URL)
            return True
        except Exception:
            return False

    # ---- 직접 만든 제목줄 버튼
    def minimize(self):
        # 진짜 최소화 버튼과 같은 경로(WM_SYSCOMMAND/SC_MINIMIZE) → 윈도우 최소화 애니메이션
        if _HWND:
            try:
                import ctypes
                ctypes.windll.user32.PostMessageW(ctypes.c_void_p(_HWND), 0x0112, 0xF020, 0)
                return True
            except Exception:
                pass
        _safe(self._app.window.minimize)
        return True

    def close_window(self):
        # X 와 같음: 인증 후에는 트레이로, 인증 전이면 종료
        if self._app.on_closing():
            self._app.quit()
        return True

    def keylock_set(self, config):
        if not self._app.activated:
            return {"ok": False, "error": "locked"}
        try:
            return {"ok": bool(keylock.apply(config or {}))}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}


def selftest(out_path):
    """빌드 검증용: 용량을 줄이며 빼 버린 것 때문에 실제 기능이 깨지지 않았는지 확인.
    창은 띄우지 않고, 결과를 파일에 쓴 뒤 종료 코드(0=정상)로 알린다."""
    import tempfile
    import traceback
    lines, ok = [], True

    def check(name, fn):
        nonlocal ok
        try:
            r = fn()
            lines.append(f"OK   {name}: {r}")
        except Exception:
            ok = False
            lines.append(f"FAIL {name}:\n{traceback.format_exc()}")

    def _webview():
        import webview  # noqa: F401
        if sys.platform.startswith("win"):
            from webview.platforms import winforms  # noqa: F401  (pythonnet·WinForms·WebView2 로딩)
        return "imported"

    def _tray_icon():
        import pystray
        img = make_icon(64)
        p = os.path.join(tempfile.gettempdir(), "otalarm_selftest.ico")
        img.save(p, format="ICO")          # pystray 가 윈도우에서 하는 것과 같은 저장
        pystray.Icon("selftest", img, "selftest")
        return f"{os.path.getsize(p)} bytes ico"

    def _holiday():
        d = scheduler.day_info(_dt.datetime(2026, 12, 25))
        assert d["holiday"], d
        return d["reason"]

    check("webview", _webview)
    check("tray icon", _tray_icon)
    check("holiday table", _holiday)
    check("ui files", lambda: [f for f in ("index.html", "style.css", "app.js", "hero-doc.png")
                               if (ROOT / "ui" / f).exists()])
    check("keylock", lambda: keylock.is_active() in (True, False))
    check("auth", lambda: (auth.verify("wrong-password") is False and auth.machine_id() != "") or 1 / 0)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n" + ("PASS" if ok else "FAILED") + "\n")
    return 0 if ok else 1


def main():
    if "--selftest" in sys.argv:
        i = sys.argv.index("--selftest")
        out = sys.argv[i + 1] if len(sys.argv) > i + 1 else "selftest.txt"
        sys.exit(selftest(out))

    try:
        import webview
    except ImportError:
        sys.stderr.write("pywebview 가 필요합니다: pip install -r requirements.txt\n")
        sys.exit(1)

    if _notify_existing():
        return

    app = App()
    # 인증 전이면 자동 실행(--background)이라도 비밀번호 화면을 띄운다
    background = "--background" in sys.argv and app.activated

    window = webview.create_window(
        APP_TITLE,
        str(ROOT / "ui" / "index.html"),
        js_api=JsApi(app),
        width=WIN_W,
        height=WIN_H,
        resizable=False,     # 크기 고정 → 최대화 불가
        frameless=True,      # 윈도우 제목줄 대신 화면 안에 맨 윗줄을 직접 그림
        easy_drag=False,     # 맨 윗줄(.pywebview-drag-region)만 잡고 이동
        hidden=background,
        background_color="#ffffff",
    )
    app.window = window
    window.events.closing += app.on_closing
    window.events.loaded += lambda: style_window(window)

    if app.activated:
        app.start_services()
    _start_single_listener(app.show)
    webview.start(private_mode=False)


if __name__ == "__main__":
    main()
