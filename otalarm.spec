# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 스펙 — 초과근무 알리미(OTAlarm) 윈도우 단일 실행파일
#
#   python app/icon.py build/otalarm.ico     # (선택) exe 아이콘 생성
#   pyinstaller --noconfirm otalarm.spec        # → dist/OTAlarm.exe

import os
from PyInstaller.utils.hooks import collect_all

ROOT = SPECPATH
APP_DIR = os.path.join(ROOT, "app")
ICO = os.path.join(ROOT, "build", "otalarm.ico")

datas = [(os.path.join(APP_DIR, "ui"), "ui")]
binaries = []
hiddenimports = ["keylock", "scheduler", "icon"]

for pkg in ("webview", "clr_loader", "pythonnet", "pystray", "PIL", "holidays"):
    try:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception:
        pass

a = Analysis(
    [os.path.join(APP_DIR, "main.py")],
    pathex=[APP_DIR],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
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
