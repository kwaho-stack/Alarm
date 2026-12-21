#!/usr/bin/env python3
"""
최초 1회 비밀번호 인증
=====================

- 처음 실행할 때 한 번만 비밀번호를 묻고, 맞으면 이 PC 에 '인증 완료'를 저장한다.
- 비밀번호 원문은 어디에도 저장하지 않는다. 솔트를 친 PBKDF2-SHA256 해시만 코드에 둔다.
- 인증 기록은 이 PC 고유값(Windows MachineGuid)에 묶어서, 설정 폴더를 다른 PC 로
  복사해도 통하지 않게 한다.

일상적인 공유를 막는 잠금장치이며, 작정한 우회까지 막는 복제 방지는 아니다.
"""

import hashlib
import hmac
import json
import os
import sys
import uuid

import scheduler

_SALT = bytes.fromhex("33176b83cb66e83a6e9f1ac4fa4f28d5")
_ITER = 600_000
_HASH = bytes.fromhex("fca49f38e638fea5db64d19aa4d665c8ab215fa232a8d786ba315af811ce623e")
# 인증 기록(activation.json) 서명 키 — 비밀번호를 바꿔도 이미 인증한 PC 는 그대로 쓰도록 따로 고정
_KEY = bytes.fromhex("8bdcadc8b1d5594ec5b117fe1160900c79a690566750ece6d978027aa0d13ffc")


def verify(password):
    """비밀번호가 맞으면 True."""
    if not isinstance(password, str) or not password:
        return False
    h = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), _SALT, _ITER)
    return hmac.compare_digest(h, _HASH)


def machine_id():
    """이 PC 고유값. Windows 는 MachineGuid(일반 사용자도 읽기 가능)."""
    if sys.platform.startswith("win"):
        try:
            import winreg
            k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0,
                               winreg.KEY_READ | getattr(winreg, "KEY_WOW64_64KEY", 0))
            v, _ = winreg.QueryValueEx(k, "MachineGuid")
            winreg.CloseKey(k)
            if v:
                return str(v)
        except Exception:
            pass
    return "node-%012x" % uuid.getnode()


def _token():
    return hmac.new(_KEY, ("activated:" + machine_id()).encode("utf-8"), hashlib.sha256).hexdigest()


def _path(directory=None):
    return os.path.join(directory or scheduler.data_dir(), "activation.json")


def is_activated(directory=None):
    try:
        with open(_path(directory), "r", encoding="utf-8") as f:
            data = json.load(f)
        return hmac.compare_digest(str(data.get("token", "")), _token())
    except Exception:
        return False


def activate(password, directory=None):
    """비밀번호가 맞으면 이 PC 에 인증 기록을 남기고 True."""
    if not verify(password):
        return False
    try:
        with open(_path(directory), "w", encoding="utf-8") as f:
            json.dump({"token": _token()}, f)
    except Exception:
        return False
    return True
