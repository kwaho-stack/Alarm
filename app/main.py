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
WIN_W, WIN_H = 1090, 800      # 오른쪽 여백 = 왼쪽(사이드바~카드) 간격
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


# ---------------------------------------------------------------- 제목줄
def style_titlebar(window):
    """제목줄을 흰 배경 + 검은 글씨로, 왼쪽 아이콘은 숨김(작업표시줄 아이콘은 유지).
    색 지정은 Windows 11 에서만 적용되고, Windows 10 에서는 기본 모양 그대로."""
    if not sys.platform.startswith("win"):
        return
    try:
        import ctypes
        hwnd = 0
        try:
            hwnd = int(window.native.Handle.ToInt64())
        except Exception:
            hwnd = ctypes.windll.user32.FindWindowW(None, APP_TITLE) or 0
        if not hwnd:
            return
        h = ctypes.c_void_p(hwnd)

        def dwm(attr, colorref):
            v = ctypes.c_uint(colorref)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(h, attr, ctypes.byref(v), ctypes.sizeof(v))

        dwm(35, 0x00FFFFFF)   # DWMWA_CAPTION_COLOR: 흰색
        dwm(36, 0x00171717)   # DWMWA_TEXT_COLOR: 거의 검정
        dwm(34, 0x00E3E3E3)   # DWMWA_BORDER_COLOR: 옅은 회색 테두리

    except Exception:
        pass
    hide_caption_icon(window)


def hide_caption_icon(window):
    """제목줄 왼쪽 아이콘 제거. Windows 11 에서는 SetWindowThemeAttribute(NODRAWICON)가
    무시되므로 WinForms 의 ShowIcon=False(=WS_EX_DLGMODALFRAME + 작은 아이콘 제거)를
    UI 스레드에서 적용한다. 작업표시줄 아이콘은 큰 아이콘/exe 아이콘으로 유지된다."""
    form = getattr(window, "native", None)
    if form is not None:
        try:
            from System import Action  # pythonnet

            def _apply():
                form.ShowIcon = False

            if form.InvokeRequired:
                form.Invoke(Action(_apply))
            else:
                _apply()
            return
        except Exception:
            pass
    # 대체 경로: Win32 로 직접 적용
    try:
        import ctypes
        u = ctypes.windll.user32
        hwnd = u.FindWindowW(None, APP_TITLE)
        if not hwnd:
            return
        GWL_EXSTYLE, WS_EX_DLGMODALFRAME = -20, 0x1
        ex = u.GetWindowLongW(hwnd, GWL_EXSTYLE)
        u.SetWindowLongW(hwnd, GWL_EXSTYLE, ex | WS_EX_DLGMODALFRAME)
        u.SendMessageW(hwnd, 0x0080, 0, 0)  # WM_SETICON, ICON_SMALL, NULL
        # SWP_NOSIZE|NOMOVE|NOZORDER|NOACTIVATE|FRAMECHANGED
        u.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x1 | 0x2 | 0x4 | 0x10 | 0x20)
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
        hidden=background,
        background_color="#ffffff",
    )
    app.window = window
    window.events.closing += app.on_closing
    window.events.loaded += lambda: style_titlebar(window)

    if app.activated:
        app.start_services()
    _start_single_listener(app.show)
    webview.start(private_mode=False)


if __name__ == "__main__":
    main()
