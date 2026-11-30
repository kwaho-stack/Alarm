#!/usr/bin/env python3
"""
OVERDRIVE — 초과근무 알리미 (Windows 데스크톱, pywebview)
=========================================================

- 메신저 크기의 세로 창(최대화 불가), X 로 닫으면 트레이로 내려감
- 로그인 시 자동 실행(--background: 창 없이 트레이로 시작)
- CH1 야근 알람: 평일 18~23시 / 주말 지정 시각에 알림 + 페이지 열기
- CH2 키 잠금: NumLock/CapsLock/ScrollLock/Insert/F1 (for-officer 와 동일)

개발 실행:
    pip install pywebview pystray pillow
    python app/main.py
"""

import datetime as _dt
import socket
import sys
import threading
import webbrowser
from pathlib import Path

if getattr(sys, "frozen", False):
    ROOT = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
else:
    ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import keylock  # noqa: E402
import scheduler  # noqa: E402
from icon import make_icon  # noqa: E402

APP_NAME = "Overdrive"
APP_TITLE = "OVERDRIVE · 초과근무 알리미"
WIN_W, WIN_H = 420, 800      # 메신저 정도의 세로 창
SINGLE_PORT = 17656          # 단일 인스턴스 제어 포트


# ---------------------------------------------------------------- 단일 인스턴스
def _notify_existing():
    """이미 실행 중이면 '창 표시' 신호를 보내고 True."""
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
        srv.bind(("127.0.0.1", SINGLE_PORT))   # SO_REUSEADDR 없이 배타 점유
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


# ---------------------------------------------------------------- 자동 실행
def set_autostart(on):
    """로그인 시 자동 실행 등록/해제(HKCU Run). 빌드된 exe 에서만 등록."""
    if not sys.platform.startswith("win"):
        return False
    try:
        import winreg
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                           r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE)
        if on and getattr(sys, "frozen", False):
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, f'"{sys.executable}" --background')
        else:
            try:
                winreg.DeleteValue(k, APP_NAME)
            except FileNotFoundError:
                pass
        winreg.CloseKey(k)
        return True
    except Exception:
        return False


# ---------------------------------------------------------------- 앱
class App:
    def __init__(self, webview):
        self.webview = webview
        self.window = None
        self.tray = None
        self.quitting = False
        self.hidden_hint_shown = False
        self.store = scheduler.Store()
        self.scheduler = scheduler.Scheduler(self.store, self.fire)

    # ---- 창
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
        """X 로 닫으면 종료 대신 트레이로 내림(트레이가 있을 때)."""
        if self.quitting or self.tray is None:
            return True
        try:
            self.window.hide()
        except Exception:
            pass
        if not self.hidden_hint_shown:
            self.hidden_hint_shown = True
            self.notify("OVERDRIVE", "트레이에서 계속 실행 중입니다. 아이콘을 눌러 다시 열 수 있어요.")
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

    # ---- 트레이·알림
    def start_tray(self):
        try:
            import pystray
        except Exception:
            return None
        try:
            img = make_icon(64)
        except Exception:
            return None
        menu = pystray.Menu(
            pystray.MenuItem("열기", lambda icon, item: self.show(), default=True),
            pystray.MenuItem("알람 테스트", lambda icon, item: self.fire(None, self.store.get())),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("종료", lambda icon, item: self.quit()),
        )
        self.tray = pystray.Icon(APP_NAME, img, "OVERDRIVE · 초과근무 알리미", menu)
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

    def fire(self, at, cfg):
        """알람 발화: 윈도우 알림 + 페이지 열기."""
        stamp = (at or _dt.datetime.now()).strftime("%H:%M")
        self.notify(scheduler.TITLE, f"{scheduler.MESSAGE}  ({stamp})")
        try:
            webbrowser.open(cfg.get("url") or scheduler.DEFAULT_URL)
        except Exception:
            pass
        # 열려 있는 화면에 발화 표시(LED 깜빡임)
        try:
            if self.window:
                self.window.evaluate_js(f"window.onAlarmFired && window.onAlarmFired({stamp!r})")
        except Exception:
            pass


class JsApi:
    """프론트엔드(window.pywebview.api)에서 호출."""

    def __init__(self, app):
        self._app = app

    def get_state(self):
        try:
            kl = keylock._load() or {}
        except Exception:
            kl = {}
        return {
            "config": self._app.store.get(),
            "keylock": kl,
            "desktop": sys.platform.startswith("win"),
            "frozen": bool(getattr(sys, "frozen", False)),
            "weekday_hours": scheduler.WEEKDAY_HOURS,
            "weekend_hours": scheduler.WEEKEND_HOURS,
        }

    def save_config(self, cfg):
        old = self._app.store.get()
        new = self._app.store.set(cfg)
        if new["autostart"] != old["autostart"]:
            set_autostart(new["autostart"])
        return {"ok": True, "config": new}

    def test_alarm(self):
        self._app.fire(None, self._app.store.get())
        return {"ok": True}

    def keylock_set(self, config):
        try:
            ok = keylock.apply(config or {})
            return {"ok": bool(ok)}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}


def main():
    try:
        import webview
    except ImportError:
        sys.stderr.write("pywebview 가 필요합니다: pip install pywebview pystray pillow\n")
        sys.exit(1)

    if _notify_existing():
        return

    background = "--background" in sys.argv
    app = App(webview)

    # 키 잠금: 저장된 설정 즉시 재적용
    try:
        keylock.load_and_apply()
    except Exception:
        pass

    # 자동 실행 등록 상태를 설정과 맞춤
    set_autostart(app.store.get()["autostart"])

    window = webview.create_window(
        APP_TITLE,
        str(ROOT / "ui" / "index.html"),
        js_api=JsApi(app),
        width=WIN_W,
        height=WIN_H,
        resizable=False,        # 크기 고정 → 최대화 버튼 비활성
        maximized=False,
        hidden=background,
        background_color="#14121b",
        text_select=False,
    )
    app.window = window
    window.events.closing += app.on_closing

    app.start_tray()
    app.scheduler.start()
    _start_single_listener(app.show)

    webview.start(private_mode=False)


if __name__ == "__main__":
    main()
