# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 스펙 — 곁두리 데스크 맥(시험판) 앱 묶음
#
#   python tools/gen_holidays.py
#   python -c "import sys; sys.path.insert(0,'app'); from icon import make_icon; make_icon(1024).save('build/otalarm.png')"
#   pyinstaller --noconfirm otalarm_mac.spec      # → dist/OTAlarm.app
#
# 윈도우판과 다른 점: pywebview 는 맥(cocoa + WebKit) 백엔드, 트레이(pystray)·창 도우미(C#)·키 잠금 없음.

import os
from PyInstaller.utils.hooks import collect_all

ROOT = SPECPATH
APP_DIR = os.path.join(ROOT, "app")
ICON = os.path.join(ROOT, "build", "otalarm.png")

datas = [
    (os.path.join(APP_DIR, "ui"), "ui"),
    (os.path.join(APP_DIR, "kr_holidays.json"), "."),
]
VERSION_JSON = os.path.join(APP_DIR, "version.json")
if os.path.exists(VERSION_JSON):
    datas.append((VERSION_JSON, "."))
binaries = []
collected_imports = []
d, b, h = collect_all("webview")
datas += d
binaries += b
collected_imports += h

hiddenimports = [
    "remote", "uuid", "cloud", "diary", "filefind", "gcal", "keylock", "netopen", "policy", "scheduler", "icon", "tempkeep", "updater",
    "webview.platforms.cocoa", "certifi",
    "PIL.PngImagePlugin",
] + collected_imports

excludes = [
    "tkinter", "_tkinter", "turtle", "unittest", "pydoc", "pydoc_data", "doctest",
    "lib2to3", "xmlrpc", "idlelib", "test", "distutils", "setuptools", "pip",
    "webview.platforms.winforms", "webview.platforms.edgechromium", "webview.platforms.mshtml",
    "webview.platforms.gtk", "webview.platforms.qt", "webview.platforms.cef", "webview.platforms.android",
    "clr", "clr_loader", "pythonnet", "pystray",
    "PyQt5", "PyQt6", "PySide2", "PySide6", "qtpy", "gi", "cefpython3",
    "holidays", "dateutil", "numpy",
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
    [],
    exclude_binaries=True,
    name="OTAlarm",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
)

coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="OTAlarm")

VER = "1.0.0"
try:
    import json
    with open(VERSION_JSON, encoding="utf-8") as f:
        VER = json.load(f).get("version", VER)
except Exception:
    pass

app = BUNDLE(
    coll,
    name="OTAlarm.app",
    icon=ICON if os.path.exists(ICON) else None,
    bundle_identifier="com.gyeotduri.desk",
    version=VER,
    info_plist={
        "CFBundleName": "곁두리 데스크",
        "CFBundleDisplayName": "곁두리 데스크",
        "CFBundleShortVersionString": VER,
        "NSHighResolutionCapable": True,
        "LSMinimumSystemVersion": "11.0",
    },
)
