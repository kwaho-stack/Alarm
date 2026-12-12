"""프로그램 안에서 새 버전으로 바꾸기(자동 업데이트).

빌드 서버(GitHub Actions)가 빌드에 성공하면 공개 저장소의 GitHub 릴리스에
`v1.0.<빌드번호>` 로 OTAlarm.exe 와 latest.json(버전·크기·SHA-256)을 올린다. 여기서는
  1) 최신 릴리스 버전을 확인하고(check)
     - github.com/…/releases/latest/download/latest.json 을 읽는다(일반 파일 받기).
       api.github.com 은 로그인 없이 '나가는 인터넷 주소당 1시간 60번' 제한이 있어,
       구청처럼 많은 PC 가 주소 하나를 같이 쓰면 금방 막힌다. 파일 받기에는 이 제한이 없다.
     - latest.json 이 없는 예전 릴리스면 그때만 API 로 확인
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
import time
import urllib.request

REPO = "kwaho-stack/Alarm"
LATEST_URL = f"https://api.github.com/repos/{REPO}/releases/latest"          # 예비(1시간 60번 제한)
MANIFEST_URL = f"https://github.com/{REPO}/releases/latest/download/latest.json"
DOWNLOAD_URL = "https://github.com/" + REPO + "/releases/download/v{version}/{file}"
ASSET_NAME = "OTAlarm.exe"
IS_MAC = sys.platform == "darwin"
# 맥: 빌드할 때마다 고정 릴리스 mac-latest 에 칩별 zip + 버전 파일(mac-<칩>.json)을 덮어씀
MAC_BASE = f"https://github.com/{REPO}/releases/download/mac-latest/"


def mac_arch():
    import platform
    return "apple-silicon" if platform.machine() == "arm64" else "intel"


def app_bundle():
    """맥: 실행 중인 …/OTAlarm.app 경로(묶은 앱이 아니면 None)."""
    p = os.path.abspath(sys.executable)
    for _ in range(3):
        p = os.path.dirname(p)
    return p if p.endswith(".app") else None
CACHE_SEC = 600     # 시작할 때·설정창 열 때 확인은 10분 안에 다시 묻지 않음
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


def pick_manifest(data):
    """latest.json → {version, url, size, sha256} (형식이 아니면 None)."""
    if not isinstance(data, dict):
        return None
    ver = str(data.get("version", "")).lstrip("vV")
    name = str(data.get("file") or ASSET_NAME)
    if not parse_version(ver) or "/" in name or "\\" in name:
        return None
    sha = str(data.get("sha256") or "").lower()
    return {"version": ver, "url": DOWNLOAD_URL.format(version=ver, file=name),
            "size": int(data.get("size") or 0), "sha256": sha}


def _read_json(url, timeout):
    with _open(url, timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def error_text(e):
    """실패 이유를 알기 쉬운 말로(괄호 안은 확인용 번호·종류)."""
    import socket
    import urllib.error
    code = getattr(e, "code", None)
    if isinstance(e, urllib.error.HTTPError):
        if code in (403, 429):
            return f"GitHub 접속이 잠시 제한되었습니다. 잠시 후 다시 확인해 주세요 ({code})"
        if code == 404:
            return "올라온 버전을 찾지 못했습니다 (404)"
        if code in (407,):
            return "기관 인터넷 프록시가 막았습니다 (407)"
        return f"GitHub 서버 응답 오류입니다 ({code})"
    reason = getattr(e, "reason", e)
    if isinstance(reason, ssl.SSLError) or isinstance(e, ssl.SSLError):
        return "보안 연결에 실패했습니다. 보안 프로그램이 막았을 수 있습니다 (SSL)"
    if isinstance(reason, (socket.timeout, TimeoutError)) or isinstance(e, (socket.timeout, TimeoutError)):
        return "응답이 너무 늦습니다. 인터넷 연결을 확인해 주세요 (시간 초과)"
    if isinstance(e, urllib.error.URLError) or isinstance(e, OSError):
        return "인터넷에 연결할 수 없습니다 (연결 실패)"
    return f"새 버전을 확인하지 못했습니다 ({type(e).__name__})"


_cache = {"at": 0.0, "result": None}
_cache_lock = threading.Lock()


def check(timeout=10, use_cache=False):
    """{'ok': True, 'current', 'latest', 'newer', 'release'} 또는 {'ok': False, 'error'}"""
    import time
    if use_cache:
        with _cache_lock:
            r = _cache["result"]
            if r and time.monotonic() - _cache["at"] < CACHE_SEC:
                return dict(r)
    cur = current_version()
    if IS_MAC:
        try:
            m = _read_json(MAC_BASE + f"mac-{mac_arch()}.json", timeout)
            name = str(m.get("file") or "")
            rel = pick_manifest(m)
            if not rel or not name or "/" in name:
                return {"ok": False, "current": cur, "error": "올라온 버전이 없습니다"}
            rel["url"] = MAC_BASE + name
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "current": cur, "error": error_text(e)}
        out = {"ok": True, "current": cur, "latest": rel["version"], "newer": is_newer(rel["version"], cur), "release": rel}
        with _cache_lock:
            _cache.update(at=time.monotonic(), result=dict(out))
        return out
    if not sys.platform.startswith("win"):
        return {"ok": True, "current": cur, "latest": cur, "newer": False}
    rel, err = None, None
    try:
        rel = pick_manifest(_read_json(MANIFEST_URL, timeout))
    except Exception as e:  # noqa: BLE001
        err = e
    if not rel:
        # latest.json 이 없는 예전 릴리스(또는 github.com 이 막힌 경우)만 API 로 한 번 더
        try:
            rel = pick_release(_read_json(LATEST_URL, timeout))
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "current": cur, "error": error_text(err or e)}
    if not rel:
        return {"ok": False, "current": cur, "error": "올라온 버전이 없습니다"}
    out = {"ok": True, "current": cur, "latest": rel["version"],
           "newer": is_newer(rel["version"], cur), "release": rel}
    with _cache_lock:
        _cache.update(at=time.monotonic(), result=dict(out))
    return out


# ---------------------------------------------------------------- 내려받기 · 바꾸기
def exe_path():
    return os.path.abspath(sys.executable)


def old_path():
    return exe_path() + ".old"


def _mac_paths():
    b = app_bundle()
    if not b:
        return None
    d = os.path.dirname(b)
    return b, b + ".old", os.path.join(d, ".OTAlarm-update")


def cleanup_old():
    """업데이트 후 남은 이전 exe(.old)·덜 받은 파일 지우기(아직 실행 중이면 다음에)."""
    if not getattr(sys, "frozen", False):
        return
    if IS_MAC:
        import shutil
        mp = _mac_paths()
        for p in (mp[1:] if mp else ()):
            shutil.rmtree(p, ignore_errors=True)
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
        if not (sys.platform.startswith("win") or (IS_MAC and app_bundle())):
            return {"ok": False, "error": "이 컴퓨터에서는 프로그램 안 업데이트를 지원하지 않습니다"}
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
            if IS_MAC:
                b, old, work = _mac_paths()
                import shutil
                shutil.rmtree(work, ignore_errors=True)
                try:
                    os.makedirs(work)
                except PermissionError:
                    raise RuntimeError("이 폴더에는 파일을 쓸 수 없습니다(앱을 '응용 프로그램' 폴더로 옮겨 주세요)")
                new = os.path.join(work, "update.zip")
            else:
                new = exe_path() + ".download"
            self._set(state="downloading", pct=0)
            self._download(rel, new)
            self._set(state="applying", pct=100)
            if IS_MAC:
                mac_apply_and_restart(new, self._on_restart)
            else:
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
            raise RuntimeError("내려받지 못했습니다 — " + error_text(e))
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


def mac_apply_and_restart(zip_path, on_restart):
    """맥: zip 을 풀어 OTAlarm.app → OTAlarm.app.old, 새 앱 → OTAlarm.app. 새 앱을 띄우고 지금 앱 종료."""
    import shutil
    b, old, work = _mac_paths()
    r = subprocess.run(["/usr/bin/ditto", "-x", "-k", zip_path, work], capture_output=True, timeout=120)
    new_app = os.path.join(work, "OTAlarm.app")
    if r.returncode != 0 or not os.path.isdir(new_app):
        shutil.rmtree(work, ignore_errors=True)
        raise RuntimeError("내려받은 파일을 풀지 못했습니다")
    shutil.rmtree(old, ignore_errors=True)
    os.rename(b, old)                     # 실행 중인 앱도 이름 바꾸기는 됨
    try:
        os.rename(new_app, b)
    except Exception:
        os.rename(old, b)                 # 실패하면 원래대로
        shutil.rmtree(work, ignore_errors=True)
        raise RuntimeError("새 앱으로 바꾸지 못했습니다")
    subprocess.Popen(["/usr/bin/open", "-n", b, "--args", "--after-update", str(os.getpid())], close_fds=True)
    on_restart()


def wait_for_pid(pid, timeout_ms=20000):
    """업데이트 직후: 이전 프로그램이 완전히 끝날 때까지 기다림(단일 실행 포트가 비도록)."""
    if IS_MAC and pid:
        import time
        end = time.monotonic() + timeout_ms / 1000
        while time.monotonic() < end:
            try:
                os.kill(int(pid), 0)
            except (ProcessLookupError, PermissionError, OSError):
                return
            time.sleep(0.2)
        return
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
