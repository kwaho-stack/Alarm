#!/usr/bin/env python3
"""
특수키 잠금 컨트롤러 (Windows 전용)
====================================

NumLock 항상 ON / CapsLock·ScrollLock 항상 OFF / Insert 비활성화 를 각각
토글한다. 저단계 키보드 후크(WH_KEYBOARD_LL)를 **별도 프로세스(워커)**에 설치하고
(화면 프로세스와 분리 → 키 처리 때문에 화면이 멈추지 않음),
- 우리가 주입한 입력은 서명(dwExtraInfo)으로 구분해 통과,
- 0.25초 타이머로만 깨어나는 대기형 루프 + 10초마다 후크 재설치(워치독),
- NumLock 은 펌웨어 키보드 대비 "방향키로 들어온 숫자패드"를 숫자로 변환.

Windows 가 아니면 모든 함수는 무해한 no-op.
"""

import json
import os
import sys
import threading
import time

_IS_WIN = sys.platform.startswith("win")


def _config_path():
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_DATA_HOME") \
        or os.path.join(os.path.expanduser("~"), ".local", "share")
    d = os.path.join(base, "OTAlarm")
    try:
        os.makedirs(d, exist_ok=True)
    except Exception:
        pass
    return os.path.join(d, "keylock.json")


def _save(cfg):
    try:
        with open(_config_path(), "w", encoding="utf-8") as f:
            json.dump(cfg, f)
    except Exception:
        pass


def _load():
    try:
        with open(_config_path(), "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None

# 기본 설정(모두 꺼짐)
_cfg = {"numlock": False, "capslock": False, "scrolllock": False, "insert": False, "f1": False}
_cfg_lock = threading.Lock()

if _IS_WIN:
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    LRESULT = ctypes.c_ssize_t
    ULONG_PTR = ctypes.c_size_t

    WH_KEYBOARD_LL = 13
    HC_ACTION = 0
    WM_KEYDOWN = 0x0100
    WM_KEYUP = 0x0101
    WM_SYSKEYDOWN = 0x0104
    WM_SYSKEYUP = 0x0105

    LLKHF_EXTENDED = 0x01
    KEYEVENTF_KEYUP = 0x02

    VK_CAPITAL = 0x14
    VK_NUMLOCK = 0x90
    VK_SCROLL = 0x91
    VK_INSERT = 0x2D
    VK_F1 = 0x70

    SIG = 0x4B4C4F4B  # 우리가 주입한 입력 서명

    # 숫자패드 스캔코드 → 숫자 VK (확장 플래그 없을 때만)
    NUMPAD_MAP = {
        0x47: 0x67, 0x48: 0x68, 0x49: 0x69,
        0x4B: 0x64, 0x4C: 0x65, 0x4D: 0x66,
        0x4F: 0x61, 0x50: 0x62, 0x51: 0x63,
        0x52: 0x60, 0x53: 0x6E,
    }
    NUMPAD_VKS = set(NUMPAD_MAP.values())

    class KBDLLHOOKSTRUCT(ctypes.Structure):
        _fields_ = [
            ("vkCode", wintypes.DWORD),
            ("scanCode", wintypes.DWORD),
            ("flags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    HOOKPROC = ctypes.CFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

    user32.SetWindowsHookExW.restype = wintypes.HHOOK
    user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
    user32.CallNextHookEx.restype = LRESULT
    user32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
    user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
    user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
    user32.SetTimer.restype = ctypes.c_size_t
    user32.SetTimer.argtypes = [wintypes.HWND, ctypes.c_size_t, wintypes.UINT, ctypes.c_void_p]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.WaitForSingleObject.restype = wintypes.DWORD
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    user32.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ULONG_PTR]
    user32.GetKeyState.restype = wintypes.SHORT
    user32.GetKeyState.argtypes = [ctypes.c_int]

    _hook_handle = None
    _hook_proc = None  # GC 방지용 참조 보존

    def _inject(vk):
        user32.keybd_event(vk, 0, 0, SIG)
        user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, SIG)

    def _toggle_lock_off(vk):
        # 잠금키가 켜져 있으면 한 번 토글해 끔
        if user32.GetKeyState(vk) & 1:
            _inject(vk)

    def _ensure_numlock_on():
        if not (user32.GetKeyState(VK_NUMLOCK) & 1):
            _inject(VK_NUMLOCK)

    def _low_level_proc(nCode, wParam, lParam):
        if nCode == HC_ACTION:
            kb = ctypes.cast(lParam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
            if kb.dwExtraInfo != SIG:  # 우리가 주입한 건 통과
                with _cfg_lock:
                    c = dict(_cfg)
                vk = kb.vkCode
                ext = bool(kb.flags & LLKHF_EXTENDED)
                down = wParam in (WM_KEYDOWN, WM_SYSKEYDOWN)
                # CapsLock 항상 꺼짐
                if c["capslock"] and vk == VK_CAPITAL:
                    return 1
                # ScrollLock 항상 꺼짐
                if c["scrolllock"] and vk == VK_SCROLL:
                    return 1
                # NumLock 항상 켜짐 — 수동 토글 차단
                if c["numlock"] and vk == VK_NUMLOCK:
                    return 1
                # Insert 비활성화 — 전용(확장) Insert 만
                if c["insert"] and vk == VK_INSERT and ext:
                    return 1
                # F1(도움말) 비활성화
                if c.get("f1") and vk == VK_F1:
                    return 1
                # 숫자패드가 방향키로 들어오면 숫자로 변환
                if c["numlock"] and (not ext) and kb.scanCode in NUMPAD_MAP and vk not in NUMPAD_VKS:
                    if down:
                        _inject(NUMPAD_MAP[kb.scanCode])
                    return 1
        return user32.CallNextHookEx(None, nCode, wParam, lParam)

    def _install():
        global _hook_handle, _hook_proc
        if _hook_proc is None:
            _hook_proc = HOOKPROC(_low_level_proc)
        h = user32.SetWindowsHookExW(WH_KEYBOARD_LL, _hook_proc, None, 0)
        if h:
            old = _hook_handle
            _hook_handle = h
            if old:
                user32.UnhookWindowsHookEx(old)
            return True
        return False

    def _reset_hook():
        global _hook_handle
        _hook_handle = None

    def _parent_alive(h):
        # WAIT_TIMEOUT(0x102) 이면 아직 살아 있음
        return kernel32.WaitForSingleObject(h, 0) == 0x102

    def _worker_loop(parent_pid):
        """별도 프로세스에서 실행: 후크 + 0.25초 타이머로만 깨어나는 대기형 루프.
        (화면 프로세스와 분리되어 키 처리가 바빠도 화면이 멈추지 않음)"""
        parent = kernel32.OpenProcess(0x00100000, False, int(parent_pid)) if parent_pid else None  # SYNCHRONIZE
        if not parent:
            return   # 띄워 준 화면 프로그램이 없으면 바로 종료
        path = _config_path()
        mtime = None
        hooked = False
        user32.SetTimer(None, 0, 250, None)
        msg = wintypes.MSG()
        last_reinstall = time.time()
        last_lockoff = 0.0
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == 0x0113:  # WM_TIMER
                if not _parent_alive(parent):
                    break
                try:
                    m = os.path.getmtime(path)
                except OSError:
                    m = None
                if m != mtime:
                    mtime = m
                    loaded = _load() or {}
                    with _cfg_lock:
                        for k in _cfg:
                            _cfg[k] = bool(loaded.get(k, False))
                with _cfg_lock:
                    c = dict(_cfg)
                now = time.time()
                if not any(c.values()):
                    # 모두 꺼짐: 후크를 풀고 대기만(키 입력이 이 프로그램을 거치지 않음)
                    if hooked and _hook_handle:
                        user32.UnhookWindowsHookEx(_hook_handle)
                        _reset_hook()
                    hooked = False
                    continue
                if not hooked or now - last_reinstall > 10.0:   # 켜짐 / 워치독(혹시 풀렸을 때 대비)
                    hooked = _install() or hooked
                    last_reinstall = now
                if c["numlock"]:
                    _ensure_numlock_on()
                if now - last_lockoff > 0.5:
                    if c["capslock"]:
                        _toggle_lock_off(VK_CAPITAL)
                    if c["scrolllock"]:
                        _toggle_lock_off(VK_SCROLL)
                    last_lockoff = now
                continue
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        if _hook_handle:
            user32.UnhookWindowsHookEx(_hook_handle)


# ---------------------------------------------------------------- 화면 프로세스 쪽
_worker = None   # subprocess.Popen


def _worker_cmd():
    if getattr(sys, "frozen", False):
        return [sys.executable, "--keylock-worker", str(os.getpid())]
    main_py = os.path.join(os.path.dirname(os.path.abspath(__file__)), "main.py")
    return [sys.executable, main_py, "--keylock-worker", str(os.getpid())]


def _ensure_worker():
    """키 잠금이 하나라도 켜져 있으면 별도 프로세스를 띄워 둔다(이미 있으면 그대로)."""
    global _worker
    if _worker is not None and _worker.poll() is None:
        return True
    try:
        import subprocess
        env = dict(os.environ)
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"   # onefile: 독립 실행(임시폴더 분리)
        _worker = subprocess.Popen(
            _worker_cmd(), env=env, close_fds=True,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=0x08000000,  # CREATE_NO_WINDOW
        )
        return True
    except Exception:
        _worker = None
        return False


def apply(cfg):
    """프론트(JsApi)에서 호출. 설정을 저장하면 별도 프로세스(워커)가 0.25초 안에 읽어서 적용한다.
    하나라도 켜져 있으면 워커를 띄운다. 모두 꺼지면 워커는 후크를 풀고 대기만 하며,
    화면 프로그램이 종료되면 워커도 스스로 종료한다."""
    with _cfg_lock:
        for k in _cfg:
            _cfg[k] = bool(cfg.get(k, _cfg[k]))
        snapshot = dict(_cfg)
    _save(snapshot)
    if not _IS_WIN:
        return False
    if any(snapshot.values()):
        return _ensure_worker()
    return True


def worker_main(parent_pid):
    """`OTAlarm.exe --keylock-worker <pid>` 로 실행되는 진입점."""
    if not _IS_WIN:
        return
    _worker_loop(parent_pid)


def load_and_apply():
    """저장된 설정을 읽어 적용(앱 시작 시 호출). 적용된 설정 dict 반환."""
    cfg = _load()
    if cfg:
        apply(cfg)
        return cfg
    return None


def is_active():
    with _cfg_lock:
        return any(_cfg.values())
