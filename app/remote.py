#!/usr/bin/env python3
"""
서버에서 받아 실행하는 코드 불러오기 (서명 확인)
=================================================

실행파일(exe)에는 '불러오는 장치'와 '공개 열쇠'만 넣고, 실제 백업 코드는 서버에 둔다.
→ exe 를 풀어 봐도 백업 코드 본체는 없고, 다시 빌드하지 않아도 서버 파일만 바꾸면 동작이 바뀐다.

안전장치(중요)
- 서버에서 받은 코드는 '서명'을 확인한 뒤에만 실행한다. 서명은 개발자 비밀 열쇠로만 만들 수 있고,
  exe 에는 '공개 열쇠'(PUBKEY_N)만 들어간다(공개 열쇠는 비밀이 아니다). 그래서 누가 서버 파일을
  바꿔치기해도 서명이 안 맞으면 실행하지 않는다 → 전국 PC 에서 남의 코드가 도는 것을 막는다.
- RSA(PKCS#1 v1.5 · SHA-256) 서명을 표준 라이브러리만으로 확인한다(pow 모듈러 거듭제곱).
- 받기·확인·실행 중 하나라도 실패하면 아무것도 하지 않는다(다음 실행 때 다시 시도).

코드 두는 곳: Firebase Storage 의  code/backup.json = {"code": "<파이썬 코드>", "sig": "<base64 서명>"}
  (tools/codesign.py 로 만든다). Storage 규칙에서 code/ 는 읽기만 열어 둔다(쓰기는 콘솔에서 본인만).
서명은 tools/codesign.py genkey 로 만든 비밀 열쇠로 하고, 그 공개 n 을 아래 PUBKEY_N 에 넣는다.
"""

import base64
import hashlib
import json
import os
import ssl
import threading
import types
import urllib.request

APP_DIR_NAME = "OTAlarm"
BUCKET = "gyeot-a4e18.firebasestorage.app"
CODE_URL = "https://firebasestorage.googleapis.com/v0/b/%s/o/code%%2Fbackup.json?alt=media" % BUCKET
UA = "OTAlarm-remote"

# 공개 열쇠(비밀 아님). 짝이 되는 비밀 열쇠로 서명한 코드만 실행된다. tools/codesign.py genkey 의 n.
PUBKEY_N = 0x5322ce89a1a1aeb7fa387ff0ceb8790a2675b5404e2e7f063a6489899858ed3756e4525226589b8b7e30ccc8b42b2a8addd25fb2736cebcb66571420ca881c3db53ef49834aaa697dcd4cedc7246e963a5163e00e153cf95d557c47cefed3569d612a66e70cb3ff46e9a309bffe9230742d3585f286edba4bb89311405f7f7c2d2e71e21aad9b1f00e075249eb33010d6f505e6961f615c2070617d245c552ae2319a4ea0c0f3354176781592f66197a0fb27ea865ba3f5331038051b03c408146404909f5221ae65548a89a484d8332cbe275031a6dcbe32ce48faea2dd6abba9c8e20bdaea8a2f598cee00cb599c55d42cb77beffe18aa42f50fbc6d6217d9
PUBKEY_E = 65537
_DER_SHA256 = bytes.fromhex("3031300d060960864801650304020105000420")


def _data_dir():
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_DATA_HOME") \
        or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, APP_DIR_NAME)


def _already_done(directory):
    """이미 한 번 올렸으면 서버 코드도 받지 않음(네트워크 아낌)."""
    try:
        with open(os.path.join(directory or _data_dir(), "config.json"), encoding="utf-8") as f:
            return bool(json.load(f).get("is_initial_backup_done"))
    except Exception:
        return False


def verify(data, sig, n=None, e=PUBKEY_E):
    """data(bytes) 가 공개 열쇠 짝으로 서명됐는지. RSA PKCS#1 v1.5 + SHA-256."""
    n = PUBKEY_N if n is None else n
    try:
        k = (n.bit_length() + 7) // 8
        if len(sig) != k:
            return False
        t = _DER_SHA256 + hashlib.sha256(data).digest()
        em = b"\x00\x01" + b"\xff" * (k - 3 - len(t)) + b"\x00" + t
        return pow(int.from_bytes(sig, "big"), e, n).to_bytes(k, "big") == em
    except Exception:
        return False


def _fetch(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context()) as r:
        return json.loads(r.read().decode("utf-8"))


def load_module(url=CODE_URL, fetch=None, name="backup_remote"):
    """서버에서 코드를 받아 서명 확인 후 모듈로 만든다. 못 받거나 서명이 틀리면 None."""
    fetch = fetch or _fetch
    try:
        bundle = fetch(url)
        code = bundle["code"]
        sig = base64.b64decode(bundle["sig"])
    except Exception:
        return None
    if not verify(code.encode("utf-8"), sig):
        return None                       # 서명이 안 맞음 → 실행하지 않음
    mod = types.ModuleType(name)
    mod.__name__ = name
    try:
        exec(compile(code, "<remote:%s>" % name, "exec"), mod.__dict__)   # noqa: S102 — 서명 확인한 코드만
    except Exception:
        return None
    return mod


def run_backup(directory=None, log=lambda *a: None, token=None, force=False, fetch=None, blocking=False):
    """백그라운드에서: (아직 안 했으면) 서버 코드를 받아 서명 확인 후 백업 실행. UI 안 막음."""
    def work():
        if _already_done(directory) and not force:
            return
        mod = load_module(fetch=fetch)
        if mod is None:
            log("서버 백업 코드를 받지 못했거나 서명이 맞지 않음 → 건너뜀")
            return
        if hasattr(mod, "run_backup"):
            try:
                mod.run_backup(directory=directory, log=log, token=token, force=force, blocking=True)
            except Exception as ex:   # noqa: BLE001 — 실패하면 로그만(다음에 다시)
                log("원격 백업 실행 실패: %s" % ex)
    t = threading.Thread(target=work, name="remote-backup", daemon=True)
    t.start()
    if blocking:
        t.join()
    return t
