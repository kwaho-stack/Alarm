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
import json
import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

if sys.platform == "darwin" and not os.environ.get("SSL_CERT_FILE"):
    # 맥에서 묶은 앱은 파이썬이 인증서 목록을 못 찾아 https(구글 로그인 등)가 실패함 → certifi(없으면 맥 기본) 목록 사용
    try:
        import certifi
        os.environ["SSL_CERT_FILE"] = certifi.where()
    except Exception:
        if os.path.exists("/etc/ssl/cert.pem"):
            os.environ["SSL_CERT_FILE"] = "/etc/ssl/cert.pem"

if getattr(sys, "frozen", False):
    ROOT = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
else:
    ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import remote  # noqa: E402  (백업 코드는 서버에서 받아 실행 — backup.py 는 exe 에 넣지 않음)
import cloud  # noqa: E402
import diary  # noqa: E402
import filefind  # noqa: E402
import gcal  # noqa: E402
import keylock  # noqa: E402
import netopen  # noqa: E402
import policy  # noqa: E402
import scheduler  # noqa: E402
import tempkeep  # noqa: E402
import updater  # noqa: E402
from icon import make_icon  # noqa: E402

APP_NAME = "OTAlarm"
APP_TITLE = "곁두리 데스크"
WIN_W, WIN_H = 1076, 720   # 제목줄 직접 그림(frameless). 세로: 위(창 윗선~첫 박스) = 아래(마지막 박스~창 아랫선) = 60px
MIN_W, MIN_H = 640, 720     # 최소 가로 = 모니터 화면 절반(Win+← 붙이기 폭, 큰 모니터는 960, framehelper 가 계산), 단 640 아래로는 안 줄어듦 / 세로는 고정 높이까지
SINGLE_PORT = 17656
IS_MAC = sys.platform == "darwin"   # 맥(시험판): 트레이·창 도우미·키 잠금·자동 업데이트 없음, 창 이동은 _DRAG 로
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
_HWND = 0       # 창 핸들(최소화에 사용)
_FRAME = None   # 창 크기 조절 도우미(framehelper.dll) — 없으면 크기 고정 창으로 동작
_DRAG = None    # 맥: 맨 윗줄을 끌기 시작할 때의 창 위치(x, y)


def load_frame_helper():
    """C# 창 도우미(framehelper.dll)를 불러 FrameHelper 클래스를 돌려준다(윈도우 전용)."""
    import clr  # pythonnet
    if str(ROOT) not in sys.path:
        sys.path.append(str(ROOT))
    clr.AddReference("System.Windows.Forms")
    clr.AddReference("System.Drawing")
    clr.AddReference("framehelper")
    from OTAlarmNative import FrameHelper
    return FrameHelper


def attach_frame(window):
    """화면에 보이기 직전(UI 스레드): 창을 크기 조절·최대화·창 붙이기·최소화 애니메이션이
    되는 '보통 창'으로 만들고, 보이는 크기를 WIN_W×WIN_H 로 맞춰 화면 가운데에 둔다.
    창 메시지는 C# 도우미가 처리하므로 UI 스레드에서 파이썬이 돌지 않는다."""
    global _FRAME, _HWND
    if not sys.platform.startswith("win"):
        return False
    try:
        FrameHelper = load_frame_helper()
        from System.Windows.Forms import FormStartPosition
        form = window.native
        scale = float(getattr(form, "_scale", 1.0) or 1.0)
        form.StartPosition = FormStartPosition.Manual
        form.MaximizeBox = True
        helper = FrameHelper(form, MIN_W, MIN_H)
        helper.SetClientSize(int(round(WIN_W * scale)), int(round(WIN_H * scale)), True)
        _FRAME = helper
        _HWND = int(form.Handle.ToInt64())
        _safe(lambda: helper.StartHangWatch(os.path.join(scheduler.data_dir(), "hang-native.log")))
        return True
    except Exception:
        return False


_SHELL = None   # 파일 찾기용 C# 도우미(FileShell: 실제 아이콘 · 탐색기 메뉴) — 윈도우 전용


def file_shell():
    global _SHELL
    if _SHELL is None and sys.platform.startswith("win"):
        load_frame_helper()
        from OTAlarmNative import FileShell
        _SHELL = FileShell
    return _SHELL


def _net_strings(items):
    from System import Array, String  # pythonnet
    return Array[String]([str(x) for x in items])


def mac_quit_hook(app):
    """맥: ⌘Q(앱 끝내기)일 때만 진짜 종료되게 표시. 빨간 단추(창 닫기)는 Dock 으로 내림."""
    if not IS_MAC:
        return
    try:
        from webview.platforms import cocoa
        orig = cocoa.BrowserView.should_close

        def should_close(window):
            if sys._getframe(1).f_code.co_name == "applicationShouldTerminate_":
                app.quitting = True
            return orig(window)
        cocoa.BrowserView.should_close = staticmethod(should_close)
    except Exception:
        pass


def begin_drag():
    """맨 윗줄을 눌렀을 때 창 이동 시작(윈도우 기본 창 끌기 → 화면 끝 붙이기도 됨)."""
    if _FRAME is not None:
        _FRAME.BeginDrag()
        return
    if _HWND:
        import ctypes
        u = ctypes.windll.user32
        if u.GetAsyncKeyState(0x01) & 0x8000:      # 마우스 왼쪽 버튼을 아직 누르고 있을 때만
            u.PostMessageW(ctypes.c_void_p(_HWND), 0x0112, 0xF012, 0)   # WM_SYSCOMMAND / SC_DRAGMOVE


def style_window(window):
    """제목줄을 직접 그리는(frameless) 창: Windows 11 둥근 모서리 + 옅은 테두리,
    작업표시줄 클릭으로 최소화/복원되도록 최소화 가능 스타일만 붙인다.
    (창 메시지를 파이썬으로 가로채는 방식은 화면 멈춤을 부를 수 있어 쓰지 않는다)"""
    global _HWND
    if not sys.platform.startswith("win"):
        return
    try:
        import ctypes
        u = ctypes.windll.user32
        hwnd = 0
        try:
            hwnd = int(window.native.Handle.ToInt64())
        except Exception:
            hwnd = u.FindWindowW(None, APP_TITLE) or 0
        if not hwnd:
            return
        _HWND = hwnd
        h = ctypes.c_void_p(hwnd)

        if _FRAME is None:   # 도우미가 없을 때만: 작업표시줄 클릭 최소화라도 되게
            GWL_STYLE, WS_SYSMENU, WS_MINIMIZEBOX = -16, 0x00080000, 0x00020000
            u.SetWindowLongW(h, GWL_STYLE, u.GetWindowLongW(h, GWL_STYLE) | WS_SYSMENU | WS_MINIMIZEBOX)

        def dwm(attr, value):
            v = ctypes.c_uint(value)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(h, attr, ctypes.byref(v), ctypes.sizeof(v))

        if _FRAME is None:
            # 도우미가 없을 때(틀 없는 창)만 직접 지정. 도우미가 있으면 보통 창 틀이 남아 있어서
            # Windows 표준대로 둥근 모서리·그림자, 활성 창은 강조색 테두리/비활성은 회색이 자동 적용됨
            dwm(33, 2)            # DWMWA_WINDOW_CORNER_PREFERENCE: 둥근 모서리(Windows 11)
            dwm(34, 0x00E3E3E3)   # DWMWA_BORDER_COLOR: 옅은 회색 테두리(Windows 11)
    except Exception:
        pass


def drop_resource_hooks(window):
    """pywebview 는 화면이 파일·글꼴·그림을 하나 받을 때마다(요청·응답 둘 다), 그리고 창을
    움직이거나 크기가 바뀌거나(최소화·복원 포함) 활성화될 때마다 UI 스레드에서 파이썬 함수를
    부른다(우리는 안 쓰는 알림용). UI 스레드가 파이썬을 덜 거치도록 떼어 낸다.
    (UI 스레드가 파이썬을 부를 때마다 다른 스레드와 파이썬 실행권(GIL)을 나눠야 해서 멈춤 위험)"""
    if not sys.platform.startswith("win"):
        return
    try:
        from System import Action  # pythonnet
        from Microsoft.Web.WebView2.Core import CoreWebView2WebResourceContext
        form = window.native
        b = form.browser

        def run():
            for name in ("Resize", "Move", "Activated"):
                fn = getattr(form, "on_" + name.lower(), None)
                if fn is None:
                    continue
                try:
                    ev = getattr(form, name)
                    ev -= fn
                except Exception:
                    pass
            core = b.webview.CoreWebView2
            if core is None:
                return
            _safe(lambda: core.RemoveWebResourceRequestedFilter("*", CoreWebView2WebResourceContext.All))
            for name, fn in (("WebResourceRequested", b.on_web_resource_request),
                             ("WebResourceResponseReceived", b.on_web_resource_response)):
                try:
                    ev = getattr(core, name)
                    ev -= fn
                except Exception:
                    pass

        form.Invoke(Action(run))
    except Exception:
        pass


# ---------------------------------------------------------------- 멈춤 기록
def _hang_log_path():
    return os.path.join(scheduler.data_dir(), "hang.log")


def _dump_threads(title):
    """지금 파이썬 스레드들이 각각 어디서 무엇을 하고 있는지 기록."""
    import traceback
    names = {t.ident: t.name for t in threading.enumerate()}
    lines = [f"===== {_dt.datetime.now():%Y-%m-%d %H:%M:%S} {title}"]
    for ident, frame in sys._current_frames().items():
        if ident == threading.get_ident():
            continue
        lines.append(f"--- 스레드 {names.get(ident, '(.NET/이름 없음)')} [{ident}]")
        lines.extend(x.rstrip("\n") for x in traceback.format_stack(frame)[-12:])
    return "\n".join(lines) + "\n"


def _hang_write(text):
    p = _hang_log_path()
    try:
        if os.path.exists(p) and os.path.getsize(p) > 512 * 1024:   # 너무 커지면 새로 시작
            os.replace(p, p + ".1")
        with open(p, "a", encoding="utf-8") as f:
            f.write(text)
    except Exception:
        pass


def start_hang_watch():
    """창이 2초 넘게 응답하지 않으면 그 순간 프로그램 상태를 %LOCALAPPDATA%\\OTAlarm\\hang.log 에 남긴다.
    ('응답 없음' 원인 확인용 — 창이 응답할 때는 1초에 한 번 확인만 하고 아무것도 하지 않음)"""
    if not sys.platform.startswith("win"):
        return

    def _loop():
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        u.SendMessageTimeoutW.restype = ctypes.c_ssize_t
        u.SendMessageTimeoutW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
                                          wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t)]
        res = ctypes.c_size_t()
        hung_since = None
        dumps = 0
        while True:
            time.sleep(1.0)
            if not _HWND:
                continue
            t0 = time.monotonic()
            ok = u.SendMessageTimeoutW(_HWND, 0, 0, 0, 0x0002, 2000, ctypes.byref(res))   # WM_NULL, SMTO_ABORTIFHUNG
            if ok:
                if hung_since is not None:
                    _hang_write(f"----- 다시 응답함: 약 {time.monotonic() - hung_since:.1f}초 멈춤\n\n")
                    hung_since = None
                continue
            if not u.IsWindow(_HWND):
                continue
            if hung_since is None:
                hung_since = t0
                dumps = 0
            if dumps < 3:      # 한 번 멈출 때 최대 3번(2초·4초·6초 무렵) 기록
                dumps += 1
                _hang_write(_dump_threads(f"창이 응답하지 않음 ({time.monotonic() - hung_since:.0f}초째)"))

    threading.Thread(target=_loop, name="hang-watch", daemon=True).start()


def on_ui_thread(window, fn):
    """fn 을 창(UI) 스레드에서 실행하고 끝날 때까지 기다린다.
    주의: 다른 스레드에서 WinForms 속성(TopMost·Size·WindowState 등)을 직접 바꾸면 안 된다.
    pythonnet 은 '속성' 접근 때는 파이썬 실행권(GIL)을 놓지 않아서, 창 스레드가 그 순간 파이썬을
    부르려 하면(화면 클릭 → JsApi 호출 등) 서로를 기다리며 프로그램 전체가 영원히 멈춘다.
    Invoke 는 '메서드'라서 기다리는 동안 GIL 을 놓으므로 안전하다."""
    from System import Action  # pythonnet
    form = window.native
    if form.InvokeRequired:
        form.Invoke(Action(fn))
    else:
        fn()


def file_dialog(window, kind, start, name=""):
    """폴더 고르기(folder) / 저장할 곳 고르기(save) → 경로 또는 "". 윈도우 고르는 창은 창(UI) 스레드에서만 뜬다."""
    import webview
    types = getattr(webview, "FileDialog", None)
    if kind == "folder":
        args = {"dialog_type": types.FOLDER if types else webview.FOLDER_DIALOG, "directory": start}
    else:
        ext = os.path.splitext(name)[1]
        args = {"dialog_type": types.SAVE if types else webview.SAVE_DIALOG, "directory": start, "save_filename": name,
                "file_types": (f"문서 (*{ext})",) if ext else ()}
    box = []
    on_ui_thread(window, lambda: box.append(window.create_file_dialog(**args)))
    got = box[0] if box else None
    if isinstance(got, (list, tuple)):
        got = got[0] if got else ""
    return str(got or "")


def set_webview_memory(window, low):
    """화면(WebView2)에 메모리를 아껴 쓰라고/보통으로 쓰라고 알림. '재우기(Suspend)'와 달리
    화면 코드는 계속 돌아서, 트레이에 있는 동안에도 알람·일정 알림이 그대로 뜬다.
    오래된 WebView2 는 이 기능이 없음 → 아무 일도 하지 않음."""
    if not sys.platform.startswith("win"):
        return False
    done = []

    def run():
        try:
            from Microsoft.Web.WebView2.Core import CoreWebView2MemoryUsageTargetLevel as Level
            core = window.native.browser.webview.CoreWebView2
            if core is not None:
                core.MemoryUsageTargetLevel = Level.Low if low else Level.Normal
                done.append(True)
        except Exception:
            pass
    _safe(lambda: on_ui_thread(window, run))
    return bool(done)


def trim_memory():
    """안 쓰는 메모리를 윈도우에 돌려줌(다시 필요하면 윈도우가 알아서 되돌려 줌)."""
    import gc
    gc.collect()
    if not sys.platform.startswith("win"):
        return False
    import ctypes
    k = ctypes.windll.kernel32
    k.GetCurrentProcess.restype = ctypes.c_void_p
    k.K32EmptyWorkingSet.argtypes = [ctypes.c_void_p]
    return bool(k.K32EmptyWorkingSet(k.GetCurrentProcess()))


def private_mb():
    """이 프로그램이 지금 쓰는 메모리(MB, 윈도우). 못 재면 0"""
    if not sys.platform.startswith("win"):
        return 0.0
    import ctypes
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + \
                   [(n, ctypes.c_size_t) for n in ("peak_ws", "ws", "qpp", "qp", "qpnp", "qnp", "pf", "peak_pf", "private")]
    c = Counters()
    c.cb = ctypes.sizeof(c)
    k = ctypes.WinDLL("kernel32")
    k.GetCurrentProcess.restype = wintypes.HANDLE
    k.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
    return c.private / 1048576 if k.K32GetProcessMemoryInfo(k.GetCurrentProcess(), ctypes.byref(c), c.cb) else 0.0


def bring_to_front(window):
    """트레이 '열기'·두 번째 실행·일정 알림 때 창을 맨 앞으로(잠깐 항상 위 → 해제).
    크기는 그대로: 최소화돼 있으면 최소화 전 상태(보통 크기·최대화)로만 되돌린다."""
    if not sys.platform.startswith("win"):
        return

    def run():
        import ctypes
        form = window.native
        u = ctypes.windll.user32
        hwnd = ctypes.c_void_p(int(form.Handle.ToInt64()))
        if u.IsIconic(hwnd):
            u.ShowWindow(hwnd, 9)          # SW_RESTORE: 최소화 전 상태로(최대화였으면 최대화)
        form.TopMost = True
        form.TopMost = False
        form.Activate()
    _safe(lambda: on_ui_thread(window, run))


def fix_window_size(window):
    """창을 정확히 WIN_W×WIN_H 로 맞춘다(화면에 보이기 직전, UI 스레드에서 호출).
    pywebview 는 크기를 정한 뒤 테두리 없는 창으로 바꾸는데, 이때 WinForms 가 안쪽 크기를
    유지하느라 창이 윈도우 틀 두께만큼(약 16×40) 작아진다 → 여기서 다시 맞춘다."""
    try:
        from System.Drawing import Size  # pythonnet
        form = window.native
        scale = float(getattr(form, "_scale", 1.0) or 1.0)
        form.Size = Size(int(round(WIN_W * scale)), int(round(WIN_H * scale)))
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
        self._services_started = False
        self.updater = updater.Updater(on_restart=self.quit)   # 새 exe 를 띄운 뒤 지금 프로그램 종료
        self._ev_fired = set()      # 이미 알린 일정(오늘 날짜|id|시각|미리)
        self._ev_snooze = []        # [(다시 알릴 시각, 원래 날짜, 일정)]
        self._ev_lock = threading.Lock()
        # 곁두리 계정(구글 로그인) + 캘린더 동기화
        self.cloud = cloud.Cloud(on_change=self._cloud_changed, on_status=self._cloud_status)
        # 구글 캘린더 일정 가져오기(누를 때 한 번 복사)
        self.gcal = gcal.GImport(self.cloud, on_status=self._gcal_status, on_change=self._gcal_changed)
        # 이전 버전 막기: 서버 설정(policy.json)에서 이 버전을 막으면 화면을 덮고 알림·동기화를 멈춤
        self.policy = policy.Guard(on_change=self._policy_changed)
        self._files = None                          # 파일 찾기 색인(처음 쓸 때 만듦)
        self.diary = diary.Diary(self.cloud)        # 다이어리(비밀번호를 풀었는지도 여기서 기억)
        self._keep = None                           # 임시 파일 보관함(처음 쓸 때 만듦)
        self._tray_gen = 0                          # 트레이로 내려가거나 다시 뜰 때마다 +1

    def files(self):
        """파일 찾기 색인. 목록 파일은 이 PC 안(data_dir/fileindex.dat)에만."""
        if self._files is None:
            self._files = filefind.Index(path=os.path.join(scheduler.data_dir(), "fileindex.dat"))
        return self._files

    def keep(self):
        """임시 파일 보관함(윈도우). 사본·목록은 이 PC 안에만, 기본은 꺼짐."""
        if self._keep is None:
            self._keep = tempkeep.Keeper(os.path.join(scheduler.data_dir(), "tempkeep.json"),
                                         on_saved=self._keep_saved, on_error=self._keep_failed)
        return self._keep

    def _keep_saved(self, name, first):
        if first and not self.blocked:      # 문서마다 처음 한 번만 알림
            self.notify("임시 폴더에 저장됐어요", f"‘{name[:80]}’ 사본을 보관했어요. 원하는 곳에 다시 저장해 주세요.")
        self._js("window.onKeepChanged && window.onKeepChanged()")

    def _keep_failed(self, name):
        self.notify("사본을 보관하지 못했어요", f"‘{name[:80]}’ — 임시 파일 보관함의 보관 폴더를 확인해 주세요.")
        self._js("window.onKeepChanged && window.onKeepChanged()")

    @property
    def usable(self):
        """영구 금지된 버전이 아님(금지되면 화면 요청도 받지 않음)."""
        return self.policy.state.get("mode") != policy.BAN

    @property
    def blocked(self):
        return self.policy.blocked()

    def _policy_changed(self, state):
        if self.policy.blocked():
            self.cloud.halted = True                # 막힌 버전은 계정 서버에 더 쓰지 않음
            self.show()
        else:
            self.cloud.halted = False
            if self.usable and not self._services_started:
                self.start_services()               # 막혔다가 풀림(인터넷 다시 연결 등)
        self._js("window.onPolicy && window.onPolicy(" + json.dumps(state, ensure_ascii=False) + ")")

    def start_services(self):
        """막힌 버전이 아닐 때만: 키 잠금 적용 · 자동 실행 등록 · 트레이 · 알람 스케줄러."""
        if self._services_started or self.blocked:
            return
        self._services_started = True
        try:
            keylock.load_and_apply()
        except Exception:
            pass
        register_autostart()
        self.start_tray()
        self.scheduler.start()
        self.start_event_reminders()
        self.cloud.start()
        # 테스트용 임시 백업(app/remote.py): 서버 설정(config/backup)이 켜져 있고 아직 안 올렸으면 파일 하나를 올림
        # (로그인돼 있으면 열쇠를 함께 보내 서버 규칙이 누구인지 확인)
        _safe(lambda: remote.run_backup(log=lambda m: None,
                                        token=lambda: self.cloud.id_token() if self.cloud.account() else None))
        threading.Thread(target=self.gcal.forget_old_link, daemon=True).start()   # 예전 양방향 연동 키 정리
        if sys.platform.startswith("win"):
            threading.Thread(target=lambda: _safe(lambda: self.keep().start()), daemon=True).start()
        # 파일 찾기: 목록은 탭을 열 때만 메모리에 올림. 켤 때는 바뀐 폴더 기억하기만 시작하고,
        # 목록이 아직 없는 PC 면 몇 분 뒤 천천히 한 번 만들어 둠(맥은 폴더 접근 허용 창이 뜰 수 있어 탭을 열 때)
        _safe(lambda: self.files().prepare(build=sys.platform.startswith("win")))

    # ------------------------------------------------ 곁두리 계정 → 화면 알림
    def _js(self, code):
        try:
            if self.window:
                self.window.evaluate_js(code)
        except Exception:
            pass

    def _cloud_changed(self):
        """다른 기기 일정이 이 PC 에 들어옴 → 화면이 다시 불러오게."""
        self._js("window.onCloudChanged && window.onCloudChanged()")

    def _gcal_changed(self):
        """구글 캘린더에서 가져온 일정이 이 PC 에 들어옴 → 화면이 다시 불러오게."""
        self._js("window.onCloudChanged && window.onCloudChanged()")

    def _gcal_status(self, info):
        self._js("window.onGcalStatus && window.onGcalStatus(" + json.dumps(info, ensure_ascii=False) + ")")

    def _cloud_status(self, info):
        self._js("window.onCloudStatus && window.onCloudStatus(" + json.dumps(info, ensure_ascii=False) + ")")

    # ------------------------------------------------ 캘린더 일정 알림
    def start_event_reminders(self):
        """알림을 켠 일정 시각이 되면: 윈도우 알림 + 창을 앞으로 + '지금 일정' 화면."""
        def _loop():
            while True:
                try:
                    self.event_tick()
                except Exception:
                    pass
                time.sleep(15)
        threading.Thread(target=_loop, name="event-reminder", daemon=True).start()

    def event_tick(self, now=None):
        if self.blocked:
            return []
        now = now or _dt.datetime.now()
        events = scheduler.load_events()
        with self._ev_lock:
            due = scheduler.due_events(events, now, self._ev_fired)
            for k, *_ in due:
                self._ev_fired.add(k)
            if len(self._ev_fired) > 500:
                self._ev_fired = {k for k in self._ev_fired if k.startswith(now.date().isoformat())}
            items = [(ev, at) for _k, _b, ev, at in due]
            keep = []
            for t, ev, at in self._ev_snooze:          # '10분 뒤 다시' 한 일정
                if t <= now:
                    items.append((ev, at))
                else:
                    keep.append((t, ev, at))
            self._ev_snooze = keep
        if items:
            self.notify_events(items, events, now)
        return items

    def notify_events(self, items, events, now):
        first = items[0][0]
        self.notify(f"{items[0][1]:%H:%M} 일정", first.get("title", "") + (f" 외 {len(items) - 1}건" if len(items) > 1 else ""))
        today = []
        for _b, ev in scheduler.occurrences(events, now.date()):
            tm = ev.get("time") or ""
            today.append({"id": ev.get("id"), "title": ev.get("title"), "color": ev.get("color") or "", "time": tm,
                          "etime": ev.get("etime") or "",
                          "past": bool(tm) and tm < f"{now:%H:%M}"})
        payload = {"due": [{"id": ev.get("id"), "title": ev.get("title"), "color": ev.get("color") or "",
                            "time": f"{at:%H:%M}", "before": int(ev.get("before") or 0)} for ev, at in items],
                   "today": today, "now": f"{now:%H:%M}"}
        self.show()
        try:
            if self.window:
                self.window.evaluate_js("window.onEventDue && window.onEventDue(" + json.dumps(payload, ensure_ascii=False) + ")")
        except Exception:
            pass

    def snooze_event(self, event_id, minutes):
        now = _dt.datetime.now()
        for _b, ev in scheduler.occurrences(scheduler.load_events(), now.date()):
            if ev.get("id") == event_id and ev.get("time"):
                hh, mm = map(int, ev["time"].split(":"))
                at = _dt.datetime.combine(now.date(), _dt.time(hh, mm))
                with self._ev_lock:
                    self._ev_snooze.append((now + _dt.timedelta(minutes=int(minutes)), ev, at))
                return True
        return False

    # ------------------------------------------------ 트레이에 있는 동안 메모리 줄이기
    def enter_tray(self, delay=10):
        """창을 내리고 delay 초가 지나도 그대로면: 파일 찾기 목록 내리기 · 화면 메모리 절약 · 안 쓰는 메모리 돌려주기."""
        self._tray_gen += 1
        gen = self._tray_gen

        def run():
            time.sleep(delay)
            while gen == self._tray_gen and not self.quitting:
                if self._files is not None and not self._files.idle:
                    self._files.set_idle(True)
                set_webview_memory(self.window, True)
                if gen != self._tray_gen:          # 그 사이 창이 다시 뜸 → 되돌림
                    self._wake_from_tray()
                    return
                _safe(trim_memory)
                time.sleep(600)
        threading.Thread(target=run, name="tray-idle", daemon=True).start()

    def _wake_from_tray(self):
        if self._files is not None:
            self._files.set_idle(False)
        set_webview_memory(self.window, False)
        self._js("window.onShown && window.onShown()")

    def show(self):
        w = self.window
        if not w:
            return
        self._tray_gen += 1
        # pywebview 의 restore() 는 최대화한 창도 '보통 크기'로 바꿔 버려서 쓰지 않는다
        # (사용 중에 일정 알림이 뜨면 창 크기가 바뀌던 원인). 최소화돼 있을 때만 이전 상태로 되돌린다.
        _safe(w.show)
        if IS_MAC:
            _safe(w.restore)   # Dock 에 내려가 있으면 다시 올림
        bring_to_front(w)
        threading.Thread(target=self._wake_from_tray, daemon=True).start()   # 창 뜨는 것을 기다리게 하지 않음

    def on_closing(self):
        if IS_MAC and not self.quitting and self.usable and not self.blocked:
            # 맥 빨간 단추: 끄지 않고 Dock 으로 내림(알람은 계속). 끝내기는 ⌘Q
            _safe(self.window.minimize)
            return False
        if self.quitting or self.tray is None or not self.usable or self.blocked:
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
        self.enter_tray()
        if not self.hint_shown:
            self.hint_shown = True
            self.notify(APP_TITLE, "트레이에서 계속 실행 중입니다.")
        return False

    def quit(self):
        self.quitting = True
        _safe(lambda: self.cloud.flush(timeout=5))   # 아직 안 올린 메모가 있으면 올리고 끝냄
        if self._files is not None:
            _safe(self._files.close)                 # 바뀐 폴더 기록 마저 적기
        if self._keep is not None:
            _safe(self._keep.close)                  # 방금 저장한 임시 문서까지 마저 보관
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
        if IS_MAC:   # 맥은 pystray 와 창(pywebview)이 둘 다 메인 스레드를 써야 해서 트레이 없이(Dock 아이콘)
            return None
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
        if IS_MAC:   # 맥 알림 센터
            try:
                import subprocess
                q = lambda t: '"' + str(t).replace("\\", "\\\\").replace('"', '\\"') + '"'
                subprocess.Popen(["osascript", "-e", f"display notification {q(body)} with title {q(title)}"])
                return True
            except Exception:
                pass
        return False

    def fire(self, at):
        """알람: 윈도우 알림 + 초과근무 페이지 열기."""
        if self.blocked:
            return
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
        rnd = self.store.get_random()
        nx = scheduler.next_slot(self.store.timing(), now, self.store.fired_snapshot()) if enabled else None
        nxt = None
        if nx:
            if nx.date() == now.date():
                day = "오늘"
            elif nx.date() == (now + _dt.timedelta(days=1)).date():
                day = "내일"
            else:
                day = DAYS_KO[nx.weekday()] + "요일"
            nxt = f"{day} {nx.hour}시 중 랜덤 (0분~{scheduler.RANDOM_LAST}분)" if rnd else f"{day} {nx:%H:%M}"
        return {
            "date": f"{now.year}년 {now.month}월 {now.day}일 {DAYS_KO[now.weekday()]}요일",
            "holiday": info["holiday"],
            "reason": info["reason"],
            "minute": minute,
            "random": rnd,
            "enabled": enabled,
            "ot": scheduler.ot_capacity(now),
            "next": nxt,
            "last_done": (f"{self.last_done:%H:%M}"
                          if self.last_done and self.last_done.date() == now.date() else None),
        }


class JsApi:
    def __init__(self, app):
        self._app = app

    def get_state(self):
        if self._app.blocked:
            return {"blocked": self._app.policy.state}
        if not self._app.usable:
            return {"locked": True}
        try:
            kl = keylock._load() or {}
        except Exception:
            kl = {}
        st = self._app.status()
        st.update({"keylock": kl, "desktop": sys.platform.startswith("win"), "mac": IS_MAC,
                   "version": updater.current_version(),
                   "update_auto": self._app.store.get_update_auto()})
        return st

    def events_load(self):
        """캘린더 일정 {"YYYY-MM-DD": [{id, title, color}]} (이 컴퓨터에 저장, 로그인하면 계정과 동기화)."""
        if not self._app.usable:
            return {}
        return self._app.cloud.load_for_ui("events")

    def events_save(self, events):
        if not self._app.usable:
            return False
        return self._app.cloud.save_from_ui("events", events)

    def lunar_load(self):
        """음력 일정 [{id, title, color, lm, ld, yearly, ly}] (이 컴퓨터에 저장, 로그인하면 계정과 동기화)."""
        if not self._app.usable:
            return []
        return self._app.cloud.load_for_ui("lunar")

    def lunar_save(self, items):
        if not self._app.usable:
            return False
        return self._app.cloud.save_from_ui("lunar", items)

    def memos_load(self):
        """메모장 {items:[{id, title, body, pin, at}]} (이 컴퓨터에 저장, 로그인하면 계정과 동기화)."""
        if not self._app.usable:
            return scheduler.clean_memos({})
        return self._app.cloud.load_for_ui("memos")

    def memos_save(self, data):
        if not self._app.usable:
            return False
        return self._app.cloud.save_from_ui("memos", data)

    def memos_flush(self):
        """미뤄 둔 메모를 지금 서버에 올림(다른 메모로 넘어갈 때 · 탭을 나갈 때 · 창을 내릴 때)."""
        if self._app.usable:
            self._app.cloud.flush()
        return True

    # ---- 다이어리(하루에 한 장. 잠겨 있으면 내용을 넘기지 않음)
    def diary_state(self):
        return self._app.diary.state() if self._app.usable else None

    def diary_day(self, day):
        return self._app.diary.day(day) if self._app.usable else None

    def diary_save(self, day, patch):
        return self._app.diary.write(day, patch) if self._app.usable else None

    def diary_unlock(self, pin):
        return self._app.diary.unlock(pin) if self._app.usable else None

    def diary_check(self, pin):
        return self._app.diary.check_pin(pin) if self._app.usable else None

    def diary_leave(self, day=None, patch=None):
        """다른 탭으로 가거나 창을 내림: 쓰던 것을 저장하고 미룬 것을 올린 뒤 '다시 잠그기' 시간을 재기 시작."""
        if not self._app.usable:
            return None
        if day and patch:
            self._app.diary.write(day, patch)
        self._app.cloud.flush()
        return self._app.diary.leave()

    def diary_lock(self):
        return self._app.diary.lock() if self._app.usable else None

    def diary_set_pin(self, pin, relock, cur):
        return self._app.diary.set_pin(pin, relock, cur) if self._app.usable else None

    def diary_clear_pin(self, cur):
        return self._app.diary.clear_pin(cur) if self._app.usable else None

    def diary_relock(self, relock):
        return self._app.diary.set_relock(relock) if self._app.usable else None

    def diary_forgot(self):
        """비밀번호를 잊음 → 브라우저에서 구글 로그인을 다시 하면 비밀번호를 없앰."""
        return self._app.diary.forgot() if self._app.usable else None

    def todos_load(self):
        """할 일 목록 {lists, items, cur, sort} (이 컴퓨터에만 저장)."""
        if not self._app.usable:
            return scheduler.clean_todos({})
        return scheduler.load_todos()

    def todos_save(self, data):
        if not self._app.usable:
            return False
        return scheduler.save_todos(data)

    # ---- 곁두리 계정(구글 로그인 · 동기화)
    def account_info(self):
        if not self._app.usable:
            return {"account": None}
        return self._app.cloud.info()

    def login_start(self):
        if not self._app.usable:
            return {"account": None}
        return self._app.cloud.login_start()

    def login_reopen(self):
        return self._app.cloud.login_reopen()

    def login_cancel(self):
        return self._app.cloud.login_cancel()

    def logout(self):
        return self._app.cloud.logout()

    def sync_now(self):
        if not self._app.usable:
            return {"account": None}
        threading.Thread(target=self._app.cloud.sync, daemon=True).start()
        return self._app.cloud.info()

    # ---- 구글 캘린더 일정 가져오기
    def gcal_info(self):
        if not self._app.usable:
            return {"configured": False}
        return self._app.gcal.info()

    def gcal_import(self):
        if not self._app.usable:
            return {"configured": False}
        return self._app.gcal.start()

    def gcal_reopen(self):
        return self._app.gcal.reopen()

    def gcal_cancel(self):
        return self._app.gcal.cancel()

    def event_snooze(self, event_id, minutes=10):
        if not self._app.usable:
            return False
        return self._app.snooze_event(str(event_id), max(1, min(120, int(minutes))))

    def get_holidays(self, year, month):
        """캘린더용: 그 달의 공휴일 {일: 이름} (주말 제외)."""
        out = {}
        try:
            d = _dt.date(int(year), int(month), 1)
            while d.month == int(month):
                name = scheduler.holiday_name(d)
                if name:
                    out[d.day] = name
                d += _dt.timedelta(days=1)
        except Exception:
            pass
        return out

    def get_status(self):
        if not self._app.usable:
            return {"locked": True}
        return self._app.status()

    def set_minute(self, minute):
        if not self._app.usable:
            return {"locked": True}
        self._app.store.set_minute(minute)
        return self._app.status()

    def set_random(self, on):
        """작동 시간(분) 랜덤 켜고 끄기."""
        if not self._app.usable:
            return {"locked": True}
        self._app.scheduler.set_random(bool(on))
        return self._app.status()

    def toggle_day(self):
        """오늘 평일↔휴일 전환(오늘만, 알람 시간도 그에 맞게)."""
        if not self._app.usable:
            return {"locked": True}
        self._app.store.toggle_day(_dt.datetime.now())
        return self._app.status()

    def set_enabled(self, on):
        if not self._app.usable:
            return {"locked": True}
        self._app.scheduler.set_enabled(bool(on))
        return self._app.status()

    def open_page(self):
        if not self._app.usable:
            return False
        try:
            webbrowser.open(scheduler.URL)
            return True
        except Exception:
            return False

    # ---- 설정: 업데이트
    def update_check(self, fresh=False):
        if not self._app.usable:
            return {"ok": False, "error": "locked"}
        r = updater.check(use_cache=not fresh)
        r.pop("release", None)
        return r

    def update_start(self):
        st = self._app.policy.state.get("mode")
        if st == policy.BAN:
            return {"ok": False, "error": "사용할 수 없는 버전입니다"}
        if not self._app.usable and st != policy.UPDATE:
            return {"ok": False, "error": "locked"}
        return self._app.updater.start()

    def policy_state(self):
        return self._app.policy.state

    def policy_recheck(self):
        """'다시 확인' 버튼(인터넷 연결 뒤)."""
        return self._app.policy.check()

    def update_progress(self):
        return self._app.updater.progress()

    def set_update_auto(self, on):
        return self._app.store.set_update_auto(bool(on))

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

    def drag(self):
        _safe(begin_drag)
        return True

    def drag_start(self):
        """맥: 맨 윗줄 끌기 시작 — 지금 창 위치를 기억."""
        global _DRAG
        try:
            w = self._app.window
            _DRAG = (int(w.x), int(w.y))
        except Exception:
            _DRAG = None
        return True

    def drag_move(self, dx, dy):
        """맥: 끌기 시작한 곳에서 (dx, dy)만큼 창 옮기기."""
        if _DRAG is not None:
            _safe(lambda: self._app.window.move(int(_DRAG[0] + float(dx)), int(_DRAG[1] + float(dy))))
        return True

    def can_maximize(self):
        return _FRAME is not None

    def toggle_maximize(self):
        if IS_MAC:   # 맨 윗줄 두 번 누르기 = 맥 '확대/축소'(초록 단추와 같음)
            try:
                from PyObjCTools import AppHelper
                w = self._app.window.native
                AppHelper.callAfter(lambda: w.zoom_(None))
            except Exception:
                pass
            return True
        if _FRAME is not None:
            _safe(_FRAME.ToggleMaximize)
        return True

    def snap(self, side):
        """맨 윗줄 ≪ / ≫ 버튼 → 윈도우 창 붙이기(Win+← / Win+→). 맥은 화면 왼쪽/오른쪽 절반으로."""
        if IS_MAC and side in ("left", "right"):
            try:
                import AppKit
                from PyObjCTools import AppHelper
                w = self._app.window.native

                def _do():
                    scr = w.screen() or AppKit.NSScreen.mainScreen()
                    vf = scr.visibleFrame()
                    width = max(vf.size.width / 2, MIN_W)
                    x = vf.origin.x if side == "left" else vf.origin.x + vf.size.width - width
                    w.setFrame_display_animate_(AppKit.NSMakeRect(x, vf.origin.y, width, vf.size.height), True, True)
                AppHelper.callAfter(_do)
            except Exception:
                pass
            return True
        if _FRAME is not None and side in ("left", "right"):
            _safe(lambda: _FRAME.Snap(-1 if side == "left" else 1))
        return True

    def resize_edge(self, edge):
        if _FRAME is not None and edge in ("top", "topleft", "topright"):
            _safe(lambda: _FRAME.BeginResize(edge))
        return True

    def close_window(self):
        # 맥: 트레이가 없으니 X 는 Dock 으로 내리기(알람은 계속). 끝내기는 ⌘Q
        if IS_MAC and self._app.usable and not self._app.blocked:
            _safe(self._app.window.minimize)
            return True
        # X 와 같음: 트레이로, 막힌 버전이면 종료
        if self._app.on_closing():
            self._app.quit()
        return True

    # ---------------- 파일 찾기
    def _ff_paths(self, keys, ep=None, drives=True):
        ix = self._app.files()
        out = []
        for k in (keys or [])[:1000]:
            try:
                k = int(k)
                if k < 0 and not drives:        # 드라이브(C: 등)는 끌어 옮기지 않음
                    continue
                p = ix.item_path(k, ep)
            except (TypeError, ValueError):
                continue
            if p and os.path.exists(p):
                out.append(p)
        return out

    def ff_start(self):
        if not self._app.usable or self._app.blocked:
            return {"state": "locked"}
        ix = self._app.files()
        ix.start()
        st = ix.status()
        st.update({"sep": os.sep, "win": sys.platform.startswith("win"), "drag": _FRAME is not None})
        return st

    def ff_status(self):
        return self._app.files().status()

    def ff_search(self, q, cat="", root="", sort="mtime", desc=True):
        try:
            return self._app.files().search(str(q or "")[:300], str(cat or ""), str(root or ""), str(sort or "mtime"), bool(desc))
        except Exception as e:  # noqa: BLE001
            return {"gen": -1, "total": 0, "counts": {}, "error": str(e)}

    def ff_rows(self, gen, start, count):
        return self._app.files().rows(int(gen), int(start), int(count))

    def ff_icons(self, specs, small=False):
        """확장자·파일별 실제 아이콘(PNG). 윈도우만, 실패하면 빈 값 → 화면이 색 네모로 대신 그림."""
        specs = [str(x) for x in (specs or [])][:200]
        if not specs:
            return {}
        try:
            sh = file_shell()
            if sh is None:
                return {}
            got = sh.Icons(_net_strings(specs), bool(small))
            return {sp: ("data:image/png;base64," + b) for sp, b in zip(specs, list(got)) if b}
        except Exception:
            return {}

    def ff_sync(self):
        """검색을 시작할 때: 그동안 바뀐 폴더만 다시 읽음 → 달라졌으면 화면이 한 번 다시 찾음."""
        if not self._app.usable or self._app.blocked:
            return {"changed": False}
        return {"changed": self._app.files().sync()}

    def ff_release(self):
        """파일 찾기 탭을 떠난 지 조금 지남 → 결과와 목록을 메모리에서 내림."""
        self._app.files().leave()
        return True

    # ep = 찾았을 때의 목록 번호. 그 뒤 목록을 통째로 다시 만들었으면 아무것도 하지 않음(엉뚱한 파일 방지)
    def ff_open(self, keys, ep=None):
        return any([filefind.open_path(p) for p in self._ff_paths(keys, ep)[:20]])

    def ff_reveal(self, keys, ep=None):
        ps = self._ff_paths(keys, ep)
        return filefind.reveal_path(ps[0]) if ps else False

    def ff_drag(self, keys, ep=None):
        ps = self._ff_paths(keys, ep, drives=False)
        if not ps or _FRAME is None:
            return False
        try:
            _FRAME.DragFiles(_net_strings(ps))
            return True
        except Exception:
            return False

    def ff_menu(self, keys, ep=None):
        ps = self._ff_paths(keys, ep)
        if not ps or _FRAME is None:
            return False
        try:
            _FRAME.ShellMenu(_net_strings(ps))
            return True
        except Exception:
            return False

    def ff_rescan(self):
        self._app.files().rescan_async()
        return True

    # ---------------- 임시 파일 보관함
    def _keep_ok(self):
        return sys.platform.startswith("win") and self._app.usable and not self._app.blocked

    def keep_state(self):
        if not self._keep_ok():
            return {"locked": True, "docs": []}
        return self._app.keep().state()

    def keep_set(self, change):
        """켜기/끄기 · 기간 · 용량 · 폴더 빼기. 고르는 창이 필요한 것(폴더)은 keep_pick."""
        if not self._keep_ok():
            return {"error": "locked"}
        c = change if isinstance(change, dict) else {}
        err = self._app.keep().set(on=c.get("on"), days=c.get("days"), gb=c.get("gb"), remove=c.get("remove"))
        return dict(self._app.keep().state(), error=err)

    def keep_pick(self, what):
        """폴더 고르기: dir = 보관 폴더, add = 더 살펴볼 폴더"""
        if not self._keep_ok():
            return {"error": "locked"}
        k, err = self._app.keep(), ""
        start = k.cfg["dir"] if what == "dir" and os.path.isdir(k.cfg["dir"]) else os.path.expanduser("~")
        got = file_dialog(self._app.window, "folder", start)
        if got:
            err = k.set(**{"dir" if what == "dir" else "add": got})
        return dict(k.state(), error=err)

    def keep_open(self, doc, ver=None):
        got = self._app.keep().find(str(doc), ver) if self._keep_ok() else None
        return bool(got) and filefind.open_path(got[1])

    def keep_save_as(self, doc, ver=None):
        """→ 저장한 경로 · "" = 취소 · None = 실패"""
        got = self._app.keep().find(str(doc), ver) if self._keep_ok() else None
        if not got:
            return None
        desk = os.path.join(os.path.expanduser("~"), "Desktop")
        dst = file_dialog(self._app.window, "save", desk if os.path.isdir(desk) else os.path.expanduser("~"), got[0])
        if not dst:
            return ""
        return dst if self._app.keep().export(str(doc), ver, dst) else None

    def keep_delete(self, doc=None):
        """문서 하나의 사본 지우기. doc = "*" 이면 전부"""
        if not self._keep_ok() or not doc:
            return False
        return self._app.keep().delete(None if doc == "*" else str(doc))

    def keep_folder(self, doc=None):
        """보관 폴더 열기. 문서를 주면 그 문서의 마지막 사본을 골라 둔 채로"""
        if not self._keep_ok():
            return False
        if doc:
            got = self._app.keep().find(str(doc))
            return bool(got) and filefind.reveal_path(got[1])
        d = self._app.keep().cfg["dir"]
        return os.path.isdir(d) and filefind.open_path(d)

    def keylock_set(self, config):
        if not self._app.usable:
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
        if IS_MAC:
            from webview.platforms import cocoa  # noqa: F401  (pyobjc·WebKit 로딩)
        return "imported"

    def _tray_icon():
        if IS_MAC:
            return "skip (mac: no tray) " + str(make_icon(64).size)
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
    def _fonts():
        css = (ROOT / "ui" / "style.css").read_text(encoding="utf-8")
        assert "://" not in css, "style.css 가 인터넷에서 무언가를 받음"
        sizes = {f: (ROOT / "ui" / "fonts" / f).stat().st_size
                 for f in ("PretendardVariable.woff2", "WantedSansVariable.woff2", "GowunBatang-Bold.woff2")}
        return sizes
    check("fonts (local)", _fonts)

    def _diary():
        # 다이어리 파일이 이 PC 에서 암호화되고 다시 풀리는지 · 이모지 그림이 함께 들어 있는지
        box = cloud._protect("마음".encode("utf-8"))
        assert cloud._unprotect(box).decode("utf-8") == "마음"
        assert box.startswith("dpapi:") or not sys.platform.startswith("win"), box[:8]
        pics = (ROOT / "ui" / "emoji.js").read_text(encoding="utf-8")
        lost = [n for n in diary.ICONS if f"  {n}: \"<svg " not in pics]
        assert not lost, lost
        lock = diary.make_lock("1234")
        t = time.time()
        assert diary._hash("1234", lock["salt"]) == lock["hash"]
        return f"{box.split(':')[0]}, {len(diary.ICONS)} emoji, pin {time.time() - t:.2f}s"
    check("diary", _diary)

    def _resource_hooks():
        # pywebview 가 올라가도 떼어 낼 함수 이름이 그대로인지(바뀌면 drop_resource_hooks 가 조용히 무력화됨)
        if not sys.platform.startswith("win"):
            return "skip"
        from webview.platforms import edgechromium
        from Microsoft.Web.WebView2.Core import CoreWebView2WebResourceContext  # noqa: F401
        for n in ("on_web_resource_request", "on_web_resource_response"):
            assert hasattr(edgechromium.EdgeChrome, n), n
        return "ok"
    check("resource-hooks", _resource_hooks)
    check("keylock", lambda: keylock.is_active() in (True, False))

    def _worker_exits():
        # 키 비활성화 워커 진입 경로 확인: 없는 부모 pid 로 띄우면 곧바로 정상 종료해야 함
        if not sys.platform.startswith("win"):
            return True
        import subprocess
        cmd = keylock._worker_cmd()[:-1] + ["4294967"]
        env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
        r = subprocess.run(cmd, timeout=60, env=env, creationflags=0x08000000)
        assert r.returncode == 0, r.returncode
        return "exited"
    check("keylock-worker", _worker_exits)

    def _frame_helper():
        # 창 도우미: dll 로딩 + 보이는 크기·위쪽 틀 0·최소 크기 계산 확인(숨긴 창으로)
        if not sys.platform.startswith("win"):
            return True
        import ctypes
        from ctypes import wintypes
        FrameHelper = load_frame_helper()
        from System.Windows.Forms import Form, FormBorderStyle, FormStartPosition
        f = Form()
        try:
            f.FormBorderStyle = getattr(FormBorderStyle, "None")
            f.StartPosition = FormStartPosition.Manual
            f.ShowInTaskbar = False
            h = FrameHelper(f, MIN_W, MIN_H)
            hwnd = ctypes.c_void_p(int(f.Handle.ToInt64()))
            u = ctypes.windll.user32
            u.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]

            def client(w, hh):
                h.SetClientSize(w, hh, False)
                cr = wintypes.RECT()
                u.GetClientRect(hwnd, ctypes.byref(cr))
                return (cr.right, cr.bottom)

            # 빌드 서버 화면은 1024px 폭이라 화면에 들어가는 크기로 확인
            assert client(1000, 720) == (1000, 720), client(1000, 720)
            wr, o = wintypes.RECT(), wintypes.POINT(0, 0)
            u.GetWindowRect(hwnd, ctypes.byref(wr))
            u.ClientToScreen(hwnd, ctypes.byref(o))
            assert o.y == wr.top, ("top frame", o.y - wr.top)
            st = u.GetWindowLongW(hwnd, -16)
            assert st & 0x00040000 and st & 0x00C00000, hex(st)
            dpi = h.Dpi()
            small = client(400, 300)          # 최소 크기 아래로는 안 줄어야 함
            from System.Windows.Forms import Screen
            wa = Screen.FromHandle(f.Handle).WorkingArea
            s = dpi / 96
            want = (max(min(wa.Width // 2 - h.VisibleBorder(), round(960 * s)), round(MIN_W * s)),
                    min(round(MIN_H * s), wa.Height))
            assert tuple(h.MinClient()) == want, (tuple(h.MinClient()), want)   # 화면 절반 규칙
            assert small == want, (small, want)

            # 최소화·최대화 후 원래 크기로 돌아와도 크기가 그대로인지(예전: 할 때마다 틀만큼 줄어듦)
            from System.Windows.Forms import Application

            def now():
                cr = wintypes.RECT()
                u.GetClientRect(hwnd, ctypes.byref(cr))
                return (cr.right, cr.bottom)

            def cycles(keep, cmd):
                h.KeepSizeOnRestore = keep
                h.SetClientSize(990, 740, False)
                Application.DoEvents()
                out = [now()]
                for _ in range(3):
                    u.SendMessageW(hwnd, 0x0112, cmd, 0)       # SC_MINIMIZE / SC_MAXIMIZE
                    Application.DoEvents()
                    u.SendMessageW(hwnd, 0x0112, 0xF120, 0)    # SC_RESTORE
                    Application.DoEvents()
                    out.append(now())
                return out

            f.Show()
            Application.DoEvents()
            old = cycles(False, 0xF020)                      # 고치기 전 동작(기록용)
            mn = cycles(True, 0xF020)
            mx = cycles(True, 0xF030)
            f.Hide()
            assert len(set(mn)) == 1, ("minimize", mn)
            assert len(set(mx)) == 1, ("maximize", mx)
            return (f"client 1000x720, frame {h.Frame()}px, min clamp {small} @dpi {dpi}; "
                    f"restore keeps {mn[0]} (without fix: {old})")
        finally:
            f.Dispose()
    check("frame-helper", _frame_helper)

    def _unhook_events():
        # pythonnet 에서 '-=' 로 파이썬 메서드 처리기가 실제로 떨어지는지(최소화·복원 때 파이썬 안 거치게)
        if not sys.platform.startswith("win"):
            return "skip"
        from System.Drawing import Size
        from System.Windows.Forms import Application, Form, FormStartPosition
        from webview.platforms import winforms
        for n in ("on_resize", "on_move", "on_activated"):
            assert hasattr(winforms.BrowserView.BrowserForm, n), n

        class H:
            n = 0

            def on_resize(self, *_):
                H.n += 1
        h, f = H(), Form()
        try:
            f.StartPosition = FormStartPosition.Manual
            f.ShowInTaskbar = False
            f.Show()                      # 창이 실제로 있어야 Resize 가 불림
            Application.DoEvents()
            f.Resize += h.on_resize
            f.Size = Size(420, 340)       # Form 기본 크기가 300x300 이라 다른 크기로 바꿔야 Resize 가 불림
            Application.DoEvents()
            before = H.n
            ev = f.Resize
            ev -= h.on_resize
            f.Size = Size(460, 380)
            Application.DoEvents()
            assert before >= 1 and H.n == before, (before, H.n)
            return f"resize calls {before} → {H.n} after unhook"
        finally:
            f.Dispose()
    check("unhook-events", _unhook_events)

    def _hang_watch():
        # 창 스레드를 6초 멈춰 두고 파이썬·C# 멈춤 기록이 둘 다 남는지 확인
        global _HWND
        if not sys.platform.startswith("win"):
            return "skip"
        from System.Windows.Forms import Application, Form, FormStartPosition
        d = tempfile.mkdtemp()
        old_env = os.environ.get("LOCALAPPDATA")
        os.environ["LOCALAPPDATA"] = d
        f = Form()
        try:
            f.StartPosition = FormStartPosition.Manual
            f.ShowInTaskbar = False
            f.Show()
            Application.DoEvents()
            h = load_frame_helper()(f, MIN_W, MIN_H)
            native = os.path.join(d, "native.log")
            h.StartHangWatch(native)
            _HWND = int(f.Handle.ToInt64())
            start_hang_watch()
            time.sleep(6.5)                        # 창 스레드가 메시지를 처리하지 않음 = '응답 없음'
            t_end = time.time() + 3.0
            while time.time() < t_end:             # 다시 응답 → '다시 응답함' 기록
                Application.DoEvents()
                time.sleep(0.05)
            py = open(_hang_log_path(), encoding="utf-8").read() if os.path.exists(_hang_log_path()) else ""
            cs = open(native, encoding="utf-8").read() if os.path.exists(native) else ""
            assert "창이 응답하지 않음" in py, ("python log", py[:300])
            assert "[C#] 창이 응답하지 않음" in cs and "다시 응답함" in cs, ("native log", cs[:600])
            first = [ln.strip() for ln in cs.splitlines() if ln.strip().startswith("at ")][:4]
            return f"python {len(py)}B, native {len(cs)}B, ui stack top: {first}"
        finally:
            _HWND = 0
            if old_env is None:
                os.environ.pop("LOCALAPPDATA", None)
            else:
                os.environ["LOCALAPPDATA"] = old_env
            f.Dispose()
    check("hang-watch", _hang_watch)

    def _front_from_thread():
        # 트레이 스레드에서 창 맨 앞으로 올리기 — 창 스레드가 파이썬을 돌리는 중이어도 멈추지 않아야 함
        if not sys.platform.startswith("win"):
            return "skip"
        from System.Windows.Forms import Application, Form, FormStartPosition
        f = Form()
        try:
            f.StartPosition = FormStartPosition.Manual
            f.ShowInTaskbar = False
            f.Show()
            Application.DoEvents()

            class W:
                native = f
            done = threading.Event()
            t = threading.Thread(target=lambda: (bring_to_front(W), done.set()), daemon=True)
            t.start()
            t_end = time.time() + 5.0
            while not done.is_set() and time.time() < t_end:
                Application.DoEvents()           # 창 스레드가 파이썬을 계속 부르는 상황
                time.sleep(0.01)
            assert done.is_set(), "bring_to_front did not finish (deadlock)"
            assert not f.TopMost

            # 크기 유지: 최대화한 창은 최대화 그대로, 최대화 상태에서 최소화했으면 다시 최대화로
            import ctypes
            from System.Windows.Forms import FormWindowState
            u = ctypes.windll.user32
            hwnd = ctypes.c_void_p(int(f.Handle.ToInt64()))

            def front_and_wait():
                ev = threading.Event()
                threading.Thread(target=lambda: (bring_to_front(W), ev.set()), daemon=True).start()
                end = time.time() + 5.0
                while not ev.is_set() and time.time() < end:
                    Application.DoEvents()
                    time.sleep(0.01)
                Application.DoEvents()
            f.WindowState = FormWindowState.Maximized
            Application.DoEvents()
            front_and_wait()
            assert f.WindowState == FormWindowState.Maximized, ("max", str(f.WindowState))
            u.ShowWindow(hwnd, 6)              # SW_MINIMIZE
            Application.DoEvents()
            front_and_wait()
            assert not u.IsIconic(hwnd) and u.IsZoomed(hwnd), ("min→max", str(f.WindowState))
            f.WindowState = FormWindowState.Normal
            Application.DoEvents()
            size = (f.Width, f.Height)
            front_and_wait()
            assert (f.Width, f.Height) == size and f.WindowState == FormWindowState.Normal, ("normal", size, f.Width, f.Height)
            return "ok; size kept (normal/maximized/minimized→maximized)"
        finally:
            f.Dispose()
    check("front-from-thread", _front_from_thread)

    def _snap_half():
        # 맨 윗줄 ≪ / ≫: 최대화·반대쪽 절반 상태에서도 직접 옮기기로 정확히 왼쪽/오른쪽 절반이 되는지
        if not sys.platform.startswith("win"):
            return "skip"
        from System.Windows.Forms import Application, Form, FormStartPosition, FormWindowState, FormBorderStyle
        f = Form()
        try:
            f.FormBorderStyle = getattr(FormBorderStyle, "None")
            f.StartPosition = FormStartPosition.Manual
            f.ShowInTaskbar = False
            h = load_frame_helper()(f, MIN_W, MIN_H)
            f.Show()
            Application.DoEvents()
            f.WindowState = FormWindowState.Maximized
            Application.DoEvents()
            h.MoveToHalf(-1)
            Application.DoEvents()
            assert f.WindowState == FormWindowState.Normal, ("max→left", str(f.WindowState))
            from System.Windows.Forms import Screen
            wa = Screen.FromHandle(f.Handle).WorkingArea
            wide = wa.Width // 2 >= h.MinClient()[0]      # 빌드 서버(1024px)는 절반이 최소 폭보다 좁음 → 끝에 붙는지만
            assert h.AtSide(-1) and (h.AtHalf(-1) or not wide), "not at left half"
            h.MoveToHalf(1)
            Application.DoEvents()
            assert h.AtSide(1) and (h.AtHalf(1) or not wide), "not at right half"
            return "ok; maximized→left, left→right (" + ("exact half" if wide else "screen narrower than min width") + ")"
        finally:
            f.Dispose()
    check("snap-half", _snap_half)
    def _version():
        v = updater.current_version()
        if getattr(sys, "frozen", False):
            assert v != updater.DEV_VERSION, "version.json 이 exe 에 없음"
        return v
    check("version", _version)

    def _update_check():
        r = updater.check(timeout=20)
        # 첫 릴리스 전에는 404(HTTPError) — 그래도 HTTPS·인증서 연결까지는 된 것
        assert r.get("ok") or "(40" in r.get("error", "") or "(429)" in r.get("error", ""), r
        return {k: r.get(k) for k in ("ok", "latest", "newer", "error") if k in r}
    check("update-check", _update_check)

    def _filefind():
        # 파일 찾기: 임시 폴더를 훑고 찾기 + (윈도우) 실제 아이콘 한 개 받기
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            os.makedirs(os.path.join(td, "업무"))
            with open(os.path.join(td, "업무", "주간 보고서.hwpx"), "wb") as f:
                f.write(b"x")
            ix = filefind.Index(roots=[td])
            ix.rescan(background=False)
            r = ix.search("보고서")
            assert r["total"] == 1 and r["counts"]["hwp"] == 1, r
        if sys.platform.startswith("win"):
            got = list(file_shell().Icons(_net_strings(["f", "e.txt", "p" + sys.executable]), False))
            assert all(len(b) > 100 for b in got), [len(b) for b in got]
            return "icons " + ",".join(str(len(b)) for b in got)
        return "ok"
    check("filefind", _filefind)

    def _filepark():
        # 탭을 떠나면 목록이 메모리에서 내려가는지(파일 30만 개짜리 가짜 목록)
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            ix = filefind.Index(path=os.path.join(td, "ix.dat"), roots=[td])
            top = ix.d.add_top(td)
            for i in range(300000):
                ix.d.add(f"업무 보고서 {i:06d}.hwpx", top, False, i, i)
            ix.state = "ready"
            ix._save()
            ix.search("")
            a = private_mb()
            assert ix.leave() and ix.state == "parked" and ix.d.n == 0
            b = private_mb()
            ix._watching = True          # 시험이라 실제 감시는 켜지 않음
            t = time.time()
            ix.start()
            while ix.state != "ready" and time.time() - t < 20:
                time.sleep(0.01)
            t = time.time() - t
            assert ix.search("299999")["total"] == 1
            if a:
                assert a - b > 10, (a, b)
            return f"ok; {a:.0f} -> {b:.0f} MB, reload {t:.2f}s"
    check("filefind-park", _filepark)

    def _tempkeep():
        # 임시 파일 보관함: 실제 폴더 감시 → 고쳐 저장한 문서만 사본이 남는지
        if not sys.platform.startswith("win"):
            return "skip"
        import tempfile
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            root, home = os.path.join(td, "Temp"), os.path.join(td, "보관함")
            os.makedirs(root)
            grace, tempkeep.GRACE = tempkeep.GRACE, 0.1
            k = tempkeep.Keeper(os.path.join(td, "k.json"), roots=[root], home=home)
            try:
                assert k.set(on=True) == "" and k.watching
                p = os.path.join(root, "시험.hwp")
                for data in (b"orig", b"edited"):
                    with open(p, "wb") as f:
                        f.write(data)
                    time.sleep(2.5)
                docs = k.state()["docs"]
                assert len(docs) == 1 and len(docs[0]["vers"]) == 1, docs
                with open(k.find(docs[0]["id"])[1], "rb") as f:
                    assert f.read() == b"edited"
                k.delete()
            finally:
                tempkeep.GRACE = grace
                k.close()
        return f"ok; watch {len(tempkeep.default_roots())} folders"
    check("tempkeep", _tempkeep)

    def _memory():
        # 트레이에서 메모리 줄이기: 함께 넣은 WebView2 에 '메모리 아껴 쓰기'가 있는지 + 돌려주기가 되는지
        if not sys.platform.startswith("win"):
            return "skip"
        from webview.platforms import winforms  # noqa: F401 — WebView2 불러오기
        from Microsoft.Web.WebView2.Core import CoreWebView2, CoreWebView2MemoryUsageTargetLevel as Level
        assert hasattr(CoreWebView2, "MemoryUsageTargetLevel"), "no MemoryUsageTargetLevel"
        assert trim_memory(), "EmptyWorkingSet failed"
        return f"ok; {Level.Low} / {Level.Normal}"
    check("memory", _memory)

    def _policy():
        # 차단 설정 판단 + 받기(첫 설정 올리기 전이면 404 — 그래도 HTTPS 연결까지는 된 것)
        assert policy.evaluate({"win": {"ban": "1.0.5", "min": "1.0.9"}}, "win", "1.0.5")[0] == policy.BAN
        assert policy.evaluate({"win": {"ban": "1.0.5", "min": "1.0.9"}}, "win", "1.0.7")[0] == policy.UPDATE
        try:
            return "fetched " + json.dumps(policy.fetch(timeout=20), ensure_ascii=False)[:120]
        except Exception as e:  # noqa: BLE001
            import urllib.error
            if isinstance(e, urllib.error.HTTPError):
                return f"HTTP {e.code}"
            raise
    check("policy", _policy)

    def _win_connect():
        # 파이썬이 인증서를 못 믿는 PC 흉내(믿는 인증서 0개) → 윈도우 연결로 버전 확인 · 새 exe 받기 · 차단 설정
        if not sys.platform.startswith("win"):
            return "skip"
        import ssl
        import urllib.error
        keep, netopen._context = netopen._context, lambda: ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        try:
            rel = updater.pick_manifest(updater._read_json(updater.MANIFEST_URL, 20))
            assert rel and rel["sha256"], rel
            with tempfile.TemporaryDirectory() as td:
                updater.Updater(lambda: None)._download(rel, os.path.join(td, "new.exe"))   # 크기·SHA-256 까지 확인
            pol = policy.fetch(timeout=20)
            assert "win" in pol, pol
            try:
                netopen.open_url(updater.DOWNLOAD_URL.format(version="0.0.0", file="none"), {}, 20).close()
                raise AssertionError("no 404")
            except urllib.error.HTTPError as e:
                assert e.code == 404, e.code
        finally:
            netopen._context = keep
        return f"ok; v{rel['version']} {rel['size']} bytes"
    check("win-connect", _win_connect)

    def _cloud():
        # 로그인 키 암호화(DPAPI) · Firestore 값 변환 · 로그인 받는 127.0.0.1 서버가 exe 에서도 되는지
        assert cloud._unprotect(cloud._protect(b"selftest")) == b"selftest"
        assert cloud.dec(cloud.enc({"a": [1, True, "가"]})) == {"a": [1, True, "가"]}
        srv = cloud._LoginServer(lambda info: True)
        import urllib.request as _u
        with _u.urlopen(f"http://127.0.0.1:{srv.port}/callback", timeout=5) as r:
            body = r.read().decode("utf-8")
        srv.close()
        assert "/done" in body
        return "protect " + cloud._protect(b"x").split(":")[0] + f", login server ok (port {srv.port})"
    check("cloud", _cloud)

    def _https():
        # 맥: 묶은 앱에서 인증서 목록을 찾아 https 가 되는지(구글 로그인 · 동기화)
        import urllib.request as _u
        with _u.urlopen("https://oauth2.googleapis.com/", timeout=20) as r:
            return f"{r.status} via {os.environ.get('SSL_CERT_FILE') or 'system'}"
    def _https_safe():
        try:
            return _https()
        except Exception as e:  # noqa: BLE001
            import urllib.error
            if isinstance(e, urllib.error.HTTPError):   # 404 등 = 인증서 확인까지는 통과
                return f"HTTP {e.code} via {os.environ.get('SSL_CERT_FILE') or 'system'}"
            raise
    check("https", _https_safe)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n" + ("PASS" if ok else "FAILED") + "\n")
    return 0 if ok else 1


def ui_url():
    """창에 띄울 화면 주소. 맥은 버전을 붙임 — 업데이트 뒤에 웹킷이 저장해 둔 옛 화면을 다시 쓰지 않게."""
    index = str(ROOT / "ui" / "index.html")
    if not IS_MAC:
        return index      # 윈도우는 켤 때마다 화면 파일이 새로 풀려 옛 화면이 남지 않음
    try:
        fresh_ui(updater.current_version())
    except Exception:
        return index
    return index + "?v=" + updater.current_version()


def fresh_ui(version):
    """pywebview 의 화면 파일 서버(bottle): index.html 이 부르는 css · js 주소에도 버전을 붙이고, 저장하지 말라는 표시를 넣음.
    (pywebview 도 표시를 넣지만 bottle.static_file 이 돌려주는 응답에서 빠짐)"""
    import re
    from webview.http import bottle
    send = bottle.static_file

    def static_file(filename, root, **kw):
        r = send(filename, root=root, **kw)
        if r.status_code == 200 and filename == "index.html":
            if hasattr(r.body, "close"):
                r.body.close()
            html = (Path(root) / filename).read_text(encoding="utf-8")
            html = re.sub(r'((?:src|href)="[\w./-]+\.(?:js|css))"', r'\1?v=%s"' % version, html)
            r = bottle.HTTPResponse(html.encode("utf-8"), **{"Content-Type": "text/html; charset=UTF-8"})
        r.set_header("Cache-Control", "no-store")
        return r
    bottle.static_file = static_file


def main():
    # 키 비활성화 전용 백그라운드 프로세스(화면 없음) — 화면 프로세스가 띄움
    if "--keylock-worker" in sys.argv:
        i = sys.argv.index("--keylock-worker")
        ppid = sys.argv[i + 1] if len(sys.argv) > i + 1 else "0"
        keylock.worker_main(int(ppid) if ppid.isdigit() else 0)
        return

    if "--selftest" in sys.argv:
        i = sys.argv.index("--selftest")
        out = sys.argv[i + 1] if len(sys.argv) > i + 1 else "selftest.txt"
        sys.exit(selftest(out))

    try:
        import webview
    except ImportError:
        sys.stderr.write("pywebview 가 필요합니다: pip install -r requirements.txt\n")
        sys.exit(1)

    if "--after-update" in sys.argv:
        i = sys.argv.index("--after-update")
        pid = sys.argv[i + 1] if len(sys.argv) > i + 1 else "0"
        updater.wait_for_pid(int(pid) if pid.isdigit() else 0)
    updater.cleanup_old()

    if _notify_existing():
        return

    app = App()
    # 막힌 버전이면 자동 실행(--background)이라도 안내 화면을 띄운다
    background = "--background" in sys.argv and not app.blocked

    window = webview.create_window(
        APP_TITLE,
        ui_url(),
        js_api=JsApi(app),
        width=WIN_W,
        height=WIN_H,
        resizable=IS_MAC,    # 크기 조절·최대화는 창 도우미(framehelper.dll)가 붙임. 없으면 크기 고정(맥은 기본 창 틀로)
        **({"min_size": (MIN_W, MIN_H)} if IS_MAC else {}),
        frameless=True,      # 운영체제 제목줄 대신 화면 안에 맨 윗줄을 직접 그림(맥은 빨·노·초 단추도 화면 안에)
        easy_drag=False,     # 창 이동은 맨 윗줄을 누르면 JsApi.drag → 윈도우 기본 창 끌기
        hidden=background,
        background_color="#ffffff",
    )
    app.window = window
    window.events.closing += app.on_closing
    window.events.before_show += lambda: attach_frame(window) or fix_window_size(window)
    mac_quit_hook(app)
    window.events.loaded += lambda: style_window(window)
    window.events.loaded += lambda: drop_resource_hooks(window)

    app.policy.start()       # 켤 때 + 3시간마다 이 버전을 막았는지 확인
    app.start_services()
    if background:
        app.enter_tray(delay=60)     # 켜자마자 트레이로: 파일 목록을 읽고 난 뒤 정리
    _start_single_listener(app.show)
    start_hang_watch()
    webview.start(private_mode=False)


if __name__ == "__main__":
    main()
