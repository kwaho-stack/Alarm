#!/usr/bin/env python3
"""
특수키 잠금 컨트롤러 (Windows 전용)
====================================

NumLock 항상 ON / CapsLock·ScrollLock 항상 OFF / Insert 비활성화 를 각각
토글한다. 저단계 키보드 후크(WH_KEYBOARD_LL)를 메시지 펌프 스레드에 설치하고,
- 우리가 주입한 입력은 서명(dwExtraInfo)으로 구분해 통과,
- 워치독으로 주기적으로 후크를 재설치(타임아웃에 의한 자동 해제 대비),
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
    d = os.path.join(base, "Overdrive")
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
_thread = None
_started = False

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
    user32.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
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

    def _any_on():
        with _cfg_lock:
            return any(_cfg.values())

    def _run():
        # LowLevelHooksTimeout 을 크게 잡아 후크 자동 해제 가능성↓ (적용은 재로그인 시)
        try:
            import winreg
            k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Desktop", 0, winreg.KEY_SET_VALUE)
            winreg.SetValueEx(k, "LowLevelHooksTimeout", 0, winreg.REG_DWORD, 10000)
            winreg.CloseKey(k)
        except Exception:
            pass

        _install()
        msg = wintypes.MSG()
        last_reinstall = time.time()
        last_numlock = 0.0
        last_lockoff = 0.0
        while True:
            # 메시지 펌프(후크 콜백이 이 스레드에서 호출됨)
            while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):  # PM_REMOVE
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
            now = time.time()
            # 워치독: 2초마다 후크 재설치(빈틈 없이 교체)
            if now - last_reinstall > 2.0:
                _install()
                last_reinstall = now
            with _cfg_lock:
                c = dict(_cfg)
            # NumLock 유지
            if c["numlock"] and now - last_numlock > 0.25:
                _ensure_numlock_on()
                last_numlock = now
            # CapsLock/ScrollLock 켜져 있으면 끔
            if now - last_lockoff > 0.5:
                if c["capslock"]:
                    _toggle_lock_off(VK_CAPITAL)
                if c["scrolllock"]:
                    _toggle_lock_off(VK_SCROLL)
                last_lockoff = now
            time.sleep(0.01)


def apply(cfg):
    """프론트(JsApi)에서 호출. 설정을 갱신·저장하고 필요 시 후크 스레드를 시작한다."""
    global _thread, _started
    with _cfg_lock:
        for k in _cfg:
            _cfg[k] = bool(cfg.get(k, _cfg[k]))
        snapshot = dict(_cfg)
    _save(snapshot)
    if not _IS_WIN:
        return False
    if not _started:
        _started = True
        _thread = threading.Thread(target=_run, daemon=True)
        _thread.start()
    return True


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
