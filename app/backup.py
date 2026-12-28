#!/usr/bin/env python3
"""
임시 SQLite 백업(테스트용)
==========================

여러 컴퓨터에서 테스트할 때, 손에 든 SQLite 파일 하나를 Firebase Storage 에 한 번 올려 둔다.
서비스 계정 키 없이, 인터넷 전송(REST)만 써서 묶은 exe 안에서도 그대로 돈다.

어떻게 동작하나
- 올릴 파일 경로는 '서버'에서 읽는다: Firestore 문서  config/backup  (Firebase 콘솔에서 바로 고침)
    fields: enabled(boolean) · path(string, 올릴 파일) · uid(string, 선택: 올릴 폴더 이름)
- 그 파일을  backups/{uid}/{파일이름}  에 올린다. uid 를 서버에서 안 주면 이 PC 고유값(테스트 PC마다 폴더가 나뉨).
- 앱을 켤 때마다 확인한다: 그 파일이 이미 서버에 있으면 올리지 않고 넘어가고, 없으면 올린다.
- 실패하면 로그만 남기고 다음에 다시 시도한다.
- 앱을 켤 때 백그라운드 스레드로 돌려 UI 를 막지 않는다(화면에 아무것도 띄우지 않고 조용히 처리).

누가 할 수 있는지는 서버(규칙)가 정한다
- 구글 로그인이 돼 있으면 그 로그인 열쇠를 설정 읽기 · 올리기에 함께 보낸다 → 규칙에 '내 UID 만'이라고 적으면
  코드를 풀어 보고 주소를 알아도 다른 사람은 설정을 못 보고 파일도 못 올린다.
    Firestore 규칙:  match /config/{d} { allow read: if request.auth != null && request.auth.uid == "내 UID"; }
    Storage 규칙:   match /backups/{p=**} { allow write: if request.auth != null && request.auth.uid == "내 UID"; }
- 로그인이 안 돼 있으면 열쇠 없이 시도하고, 규칙이 막으면 조용히 건너뛴다.
- apiKey 는 웹 앱 공개 식별자라 비밀이 아니다(보안은 규칙이 지킴). 서비스 계정 키는 쓰지 않는다.
"""

import json
import os
import ssl
import threading
import urllib.parse
import urllib.request
import uuid

APP_DIR_NAME = "OTAlarm"
PROJECT = "gyeot-a4e18"
API_KEY = "AIzaSyAVmekAxw5WCusZIYkSl52WI3IUNkbMyJk"   # 웹 앱 공개용 식별자(비밀 아님)
BUCKET = "gyeot-a4e18.firebasestorage.app"
FS_DOC_URL = ("https://firestore.googleapis.com/v1/projects/%s/databases/(default)/documents/config/backup?key=%s"
              % (PROJECT, API_KEY))
UA = "OTAlarm-backup"


def data_dir():
    """앱과 같은 데이터 폴더(config.json 이 있는 곳)."""
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_DATA_HOME") \
        or os.path.join(os.path.expanduser("~"), ".local", "share")
    d = os.path.join(base, APP_DIR_NAME)
    try:
        os.makedirs(d, exist_ok=True)
    except Exception:
        pass
    return d


def _config_path(directory):
    return os.path.join(directory or data_dir(), "config.json")


def _read_local(directory):
    try:
        with open(_config_path(directory), "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _machine_id():
    return "node-%012x" % uuid.getnode()


def _auth(token, scheme):
    return {"Authorization": scheme + " " + token} if token else {}


def _http_get(url, timeout=15, token=None):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Cache-Control": "no-cache", **_auth(token, "Bearer")})
    with urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context()) as r:
        return json.loads(r.read().decode("utf-8"))


def _fields(doc):
    """Firestore REST 문서(typed) → 보통 dict."""
    out = {}
    for k, v in (doc.get("fields") or {}).items():
        if "stringValue" in v:
            out[k] = v["stringValue"]
        elif "booleanValue" in v:
            out[k] = v["booleanValue"]
        elif "integerValue" in v:
            try:
                out[k] = int(v["integerValue"])
            except (TypeError, ValueError):
                pass
    return out


def fetch_server_config(get=None, token=None):
    """서버(Firestore config/backup)에서 백업 설정을 읽음. 못 읽거나(규칙이 막음 포함) 문서가 없으면 {}."""
    get = get or (lambda url: _http_get(url, token=token))
    try:
        return _fields(get(FS_DOC_URL))
    except Exception:  # noqa: BLE001 — 문서 없음(404)·오프라인 등 → 백업 안 함
        return {}


def _storage_upload(local_path, dest_path, bucket, log, token=None):
    """Firebase Storage 에 파일 하나 업로드(되는지는 Storage 규칙이 정함). 실패하면 예외."""
    name = urllib.parse.quote(dest_path, safe="")
    url = "https://firebasestorage.googleapis.com/v0/b/%s/o?uploadType=media&name=%s" % (bucket, name)
    with open(local_path, "rb") as f:
        data = f.read()
    req = urllib.request.Request(url, data=data, method="POST",
                                 headers={"User-Agent": UA, "Content-Type": "application/octet-stream",
                                          **_auth(token, "Firebase")})
    with urllib.request.urlopen(req, timeout=120, context=ssl.create_default_context()) as r:
        r.read()
    log("올림: %s → gs://%s/%s" % (local_path, bucket, dest_path))


def _storage_exists(dest_path, bucket, token=None):
    """그 파일이 이미 서버에 있으면 True. 확인 못 하면(없음·권한 없음·오프라인) False → 올리기로 감."""
    name = urllib.parse.quote(dest_path, safe="")
    url = "https://firebasestorage.googleapis.com/v0/b/%s/o/%s" % (bucket, name)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Cache-Control": "no-cache",
                                               **_auth(token, "Firebase")})
    try:
        with urllib.request.urlopen(req, timeout=15, context=ssl.create_default_context()) as r:
            r.read()
        return True
    except Exception:  # noqa: BLE001 — 404·403 등 → 확인 못 함 → 올림
        return False


def backup_once(directory=None, server=None, upload=None, exists=None, log=print, force=False, token=None):
    """설정을 읽어 백업을 한 번 시도. 그 파일이 이미 서버에 있으면 올리지 않고 넘어감.
    상태 문자열을 돌려줌(그 자리에서 실행, 스레드 없음).
    token: 로그인 열쇠를 돌려주는 함수(로그인 안 했으면 None)."""
    try:
        tok = token() if token else None
    except Exception:  # noqa: BLE001 — 열쇠를 못 받으면 로그인 안 한 것처럼
        tok = None
    server = server or (lambda: fetch_server_config(token=tok))
    upload = upload or (lambda *a: _storage_upload(*a, token=tok))
    exists = exists or (lambda dest, bucket: _storage_exists(dest, bucket, token=tok))

    cfg = server()
    if not cfg.get("enabled"):
        log("서버 설정에서 백업이 꺼져 있음(enabled!=true) → 건너뜀")
        return "disabled"

    path = cfg.get("path")
    if not path:
        log("서버 설정에 path 가 없음 → 건너뜀")
        return "no-path"
    if not os.path.isfile(path):
        log("파일이 없음: %s → 건너뜀(다음에 다시 시도)" % path)
        return "missing"

    uid = str(cfg.get("uid") or _read_local(directory).get("backup_uid") or _machine_id())
    bucket = str(cfg.get("bucket") or BUCKET)
    dest = "backups/%s/%s" % (uid, os.path.basename(path))

    if not force and exists(dest, bucket):
        log("이미 서버에 있음: %s → 건너뜀" % dest)
        return "exists"

    try:
        upload(path, dest, bucket, log)
    except Exception as e:  # noqa: BLE001 — 실패하면 로그만(다음에 재시도)
        log("백업 실패(다음에 다시 시도): %s" % e)
        return "fail"
    log("백업 올림: %s" % dest)
    return "ok"


def run_backup(directory=None, server=None, upload=None, exists=None, log=print, force=False, blocking=False, token=None):
    """백그라운드 스레드로 backup_once 실행(UI 안 막음). 스레드를 돌려줌."""
    t = threading.Thread(target=backup_once,
                         kwargs=dict(directory=directory, server=server, upload=upload, exists=exists,
                                     log=log, force=force, token=token),
                         name="sql-backup", daemon=True)
    t.start()
    if blocking:
        t.join()
    return t


if __name__ == "__main__":
    print(backup_once(force="--force" in __import__("sys").argv))
