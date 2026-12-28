# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 스펙 — 곁두리 데스크(OTAlarm) 윈도우 단일 실행파일
#
#   python tools/gen_holidays.py                 # 공휴일 표 갱신(빌드 때)
#   python app/icon.py build/otalarm.ico         # (선택) exe 아이콘
#   pyinstaller --noconfirm otalarm.spec         # → dist/OTAlarm.exe
#
# 용량 절약 원칙 (UPX 압축은 백신 오탐 때문에 쓰지 않음)
# - holidays 라이브러리는 넣지 않음 → 미리 계산한 app/kr_holidays.json(8KB)만 동봉
# - Pillow 는 아이콘 그리기·ICO 저장에 필요한 부분만(AVIF/WebP/글꼴/색관리/Tk 제외)
# - pywebview 는 윈도우(WinForms + WebView2) 백엔드만, 다른 OS 백엔드 제외
# - 쓰지 않는 표준 라이브러리(tkinter, unittest 등) 제외

import os
from PyInstaller.utils.hooks import collect_all

ROOT = SPECPATH
APP_DIR = os.path.join(ROOT, "app")
ICO = os.path.join(ROOT, "build", "otalarm.ico")

datas = [
    (os.path.join(APP_DIR, "ui"), "ui"),
    (os.path.join(APP_DIR, "kr_holidays.json"), "."),
]
# 창 크기 조절 도우미(C#) — 빌드 때 csc 로 app/framehelper.cs → app/framehelper.dll
FRAME_DLL = os.path.join(APP_DIR, "framehelper.dll")
# 버전(빌드 때 CI 가 app/version.json 에 1.0.<빌드번호> 기록) — 자동 업데이트 비교용
VERSION_JSON = os.path.join(APP_DIR, "version.json")
if os.path.exists(VERSION_JSON):
    datas.append((VERSION_JSON, "."))
if os.path.exists(FRAME_DLL):
    datas.append((FRAME_DLL, "."))
binaries = []
collected_imports = []
# pywebview(윈도우 백엔드 dll 포함)·pythonnet·clr_loader·pystray 는 작아서 통째로 수집.
# 다른 OS 백엔드 모듈은 아래 excludes 로 빠진다.
for pkg in ("webview", "clr_loader", "pythonnet", "pystray"):
    try:
        d, b, h = collect_all(pkg)
    except Exception:
        continue
    datas += d
    binaries += b
    collected_imports += h

hiddenimports = [
    "remote", "uuid", "cloud", "diary", "filefind", "gcal", "keylock", "netopen", "policy", "scheduler", "icon", "tempkeep", "updater",
    "webview.platforms.winforms", "webview.platforms.edgechromium",
    "clr", "clr_loader", "pythonnet",
    "pystray._win32",
    "PIL.IcoImagePlugin", "PIL.PngImagePlugin", "PIL.BmpImagePlugin",
] + collected_imports

excludes = [
    # 표준 라이브러리 중 안 쓰는 것
    "tkinter", "_tkinter", "turtle", "unittest", "pydoc", "pydoc_data", "doctest",
    "lib2to3", "xmlrpc", "idlelib", "test", "distutils", "setuptools", "pip",
    "sqlite3", "_sqlite3", "curses", "_curses", "lzma", "_lzma", "bz2", "_bz2",
    # Pillow 무거운 부가 모듈
    "PIL.ImageTk", "PIL.ImageQt", "PIL._imagingtk",
    "PIL._avif", "PIL.AvifImagePlugin", "PIL._webp", "PIL.WebPImagePlugin",
    "PIL._imagingcms", "PIL.ImageCms", "PIL._imagingft",
    "PIL._imagingmath", "PIL.ImageMath", "PIL._imagingmorph", "PIL.ImageMorph",
    "PIL.ImageShow", "PIL.ImageGrab", "PIL.ImageWin", "PIL.FpxImagePlugin", "PIL.MicImagePlugin",
    # pywebview 의 다른 OS 백엔드
    "webview.platforms.cocoa", "webview.platforms.gtk", "webview.platforms.qt",
    "webview.platforms.cef", "webview.platforms.android",
    "PyQt5", "PyQt6", "PySide2", "PySide6", "qtpy", "gi", "cefpython3", "objc", "AppKit", "Foundation",
    # pystray 의 다른 OS 백엔드
    "pystray._xorg", "pystray._gtk", "pystray._appindicator", "pystray._darwin", "Xlib",
    # 이제 런타임에 안 쓰는 것
    "holidays", "dateutil",
    "numpy",
]

a = Analysis(
    [os.path.join(APP_DIR, "main.py")],
    pathex=[APP_DIR],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="OTAlarm",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=False,
    icon=ICO if os.path.exists(ICO) else None,
)
