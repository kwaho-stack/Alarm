"""프로그램 안에서 새 버전으로 바꾸기(자동 업데이트).

빌드 서버(GitHub Actions)가 빌드에 성공하면 공개 저장소의 GitHub 릴리스에
`v1.0.<빌드번호>` 로 OTAlarm.exe 를 올린다. 여기서는
  1) 최신 릴리스 버전을 확인하고(check)
  2) 새 exe 를 실행 파일과 같은 폴더에 내려받아 크기·SHA-256 을 확인한 뒤(download)
  3) 실행 중인 exe 이름을 .old 로 바꾸고 새 exe 를 원래 이름으로 옮겨(apply)
  4) 새 exe 를 '--after-update <이전 pid>' 로 띄우고 지금 프로그램은 종료한다.
새 프로그램은 이전 프로그램이 끝나길 기다렸다가 시작하고, 남은 .old 파일을 지운다.
경로가 그대로라 자동 실행 등록·설정(%LOCALAPPDATA%\\OTAlarm)은 유지된다.
"""

import hashlib
import json
import os
import ssl
import subprocess
import sys
import threading
import urllib.request

REPO = "kwaho-stack/Alarm"
LATEST_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
ASSET_NAME = "OTAlarm.exe"
DEV_VERSION = "1.0.0"
UA = "OTAlarm-updater"


# ---------------------------------------------------------------- 버전
def _root():
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def current_version():
    """빌드 때 넣은 version.json 의 버전(개발 실행이면 1.0.0)."""
    try:
        with open(os.path.join(_root(), "version.json"), "r", encoding="utf-8") as f:
            v = str(json.load(f).get("version", "")).strip()
            if parse_version(v):
                return v
    except Exception:
        pass
    return DEV_VERSION


def parse_version(v):
    """'v1.0.57' / '1.0.57' → (1, 0, 57). 형식이 아니면 None."""
    v = str(v or "").strip().lstrip("vV")
    parts = v.split(".")
    if not parts or not all(p.isdigit() for p in parts):
        return None
    return tuple(int(p) for p in parts)


def is_newer(latest, current):
    a, b = parse_version(latest), parse_version(current)
    return bool(a and b and a > b)


# ---------------------------------------------------------------- 최신 릴리스 확인
def _open(url, timeout):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/vnd.github+json"})
    ctx = ssl.create_default_context()      # 윈도우 인증서 저장소 사용(기관 보안 장비 인증서 포함)
    return urllib.request.urlopen(req, timeout=timeout, context=ctx)


def pick_release(data):
    """GitHub 릴리스 JSON → {version, url, size, sha256} (exe 가 없으면 None)."""
    if not isinstance(data, dict):
        return None
    ver = str(data.get("tag_name", "")).lstrip("vV")
    if not parse_version(ver):
        return None
    for a in data.get("assets") or []:
        if a.get("name") == ASSET_NAME and a.get("browser_download_url"):
            dg = str(a.get("digest") or "")
            return {
                "version": ver,
                "url": a["browser_download_url"],
                "size": int(a.get("size") or 0),
                "sha256": dg[7:].lower() if dg.lower().startswith("sha256:") else "",
            }
    return None


def check(timeout=10):
    """{'ok': True, 'current', 'latest', 'newer', 'release'} 또는 {'ok': False, 'error'}"""
    cur = current_version()
    try:
        with _open(LATEST_URL, timeout) as r:
            rel = pick_release(json.loads(r.read().decode("utf-8")))
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "current": cur, "error": f"새 버전을 확인하지 못했습니다 ({type(e).__name__})"}
    if not rel:
        return {"ok": False, "current": cur, "error": "올라온 버전이 없습니다"}
    return {"ok": True, "current": cur, "latest": rel["version"],
            "newer": is_newer(rel["version"], cur), "release": rel}


# ---------------------------------------------------------------- 내려받기 · 바꾸기
def exe_path():
    return os.path.abspath(sys.executable)


def old_path():
    return exe_path() + ".old"


def cleanup_old():
    """업데이트 후 남은 이전 exe(.old)·덜 받은 파일 지우기(아직 실행 중이면 다음에)."""
    if not getattr(sys, "frozen", False):
        return
    for p in (old_path(), exe_path() + ".download"):
        try:
            if os.path.exists(p):
                os.remove(p)
        except Exception:
            pass


class Updater:
    """설정창의 [지금 업데이트] — 별도 스레드에서 내려받고 바꾼다. 화면은 progress() 를 주기적으로 읽음."""

    def __init__(self, on_restart):
        self._on_restart = on_restart     # 새 exe 를 띄운 뒤 지금 프로그램을 끝내는 함수
        self._lock = threading.Lock()
        self._st = {"state": "idle", "pct": 0, "error": ""}
        self._thread = None

    def progress(self):
        with self._lock:
            return dict(self._st)

    def _set(self, **kw):
        with self._lock:
            self._st.update(kw)

    def start(self):
        if not getattr(sys, "frozen", False):
            return {"ok": False, "error": "개발 실행에서는 업데이트할 수 없습니다"}
        if self._thread and self._thread.is_alive():
            return {"ok": True}
        self._set(state="checking", pct=0, error="")
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return {"ok": True}

    def _run(self):
        try:
            info = check()
            if not info.get("ok"):
                raise RuntimeError(info.get("error") or "확인 실패")
            if not info.get("newer"):
                self._set(state="latest", pct=0)
                return
            rel = info["release"]
            new = exe_path() + ".download"
            self._set(state="downloading", pct=0)
            self._download(rel, new)
            self._set(state="applying", pct=100)
            apply_and_restart(new, self._on_restart)
        except Exception as e:  # noqa: BLE001
            msg = str(e) if isinstance(e, RuntimeError) else f"업데이트하지 못했습니다 ({type(e).__name__})"
            self._set(state="error", error=msg)

    def _download(self, rel, dest):
        h = hashlib.sha256()
        got = 0
        try:
            with _open(rel["url"], 30) as r, open(dest, "wb") as f:
                total = rel["size"] or int(r.headers.get("Content-Length") or 0)
                while True:
                    chunk = r.read(65536)
                    if not chunk:
                        break
                    f.write(chunk)
                    h.update(chunk)
                    got += len(chunk)
                    if total:
                        self._set(pct=min(99, int(got * 100 / total)))
        except PermissionError:
            _rm(dest)
            raise RuntimeError("이 폴더에는 파일을 쓸 수 없습니다(실행 파일을 바탕화면 등으로 옮겨 주세요)")
        except Exception as e:  # noqa: BLE001  (네트워크 오류·보안 프로그램 차단 등)
            _rm(dest)
            raise RuntimeError(f"내려받지 못했습니다 ({type(e).__name__})")
        if rel["size"] and got != rel["size"]:
            _rm(dest)
            raise RuntimeError("내려받은 파일 크기가 맞지 않습니다")
        if rel["sha256"] and h.hexdigest() != rel["sha256"]:
            _rm(dest)
            raise RuntimeError("내려받은 파일이 손상되었습니다")


def _rm(p):
    try:
        os.remove(p)
    except Exception:
        pass


def apply_and_restart(new_file, on_restart):
    """실행 중인 exe → .old, 새 파일 → exe. 새 exe 를 띄우고 on_restart() 로 지금 프로그램 종료."""
    exe, old = exe_path(), old_path()
    _rm(old)
    os.replace(exe, old)                  # 실행 중인 exe 도 이름 바꾸기는 됨
    try:
        os.replace(new_file, exe)
    except Exception:
        os.replace(old, exe)              # 실패하면 원래대로
        _rm(new_file)
        raise RuntimeError("새 파일로 바꾸지 못했습니다")
    env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
    subprocess.Popen([exe, "--after-update", str(os.getpid())], env=env, close_fds=True,
                     creationflags=0x00000008 | 0x00000200)   # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    on_restart()


def wait_for_pid(pid, timeout_ms=20000):
    """업데이트 직후: 이전 프로그램이 완전히 끝날 때까지 기다림(단일 실행 포트가 비도록)."""
    if not sys.platform.startswith("win") or not pid:
        return
    try:
        import ctypes
        from ctypes import wintypes
        k = ctypes.windll.kernel32
        k.OpenProcess.restype = wintypes.HANDLE
        k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        h = k.OpenProcess(0x00100000, False, int(pid))   # SYNCHRONIZE
        if h:
            k.WaitForSingleObject(h, int(timeout_ms))
            k.CloseHandle(h)
    except Exception:
        pass
