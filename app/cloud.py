#!/usr/bin/env python3
"""
곁두리 계정 — 구글 로그인 + 캘린더 일정 동기화(Firebase)
=========================================================

로그인
  프로그램 창 안에서는 구글 로그인이 막혀 있어서, 기본 브라우저로 웹의 로그인 페이지
  (desktop-login.html)를 연다. 그 페이지에서 구글 로그인을 마치면 로그인 키(refresh token)를
  이 PC 안 주소(http://127.0.0.1:임시포트)로 넘겨 받는다. 키는 Windows DPAPI 로 암호화해
  %LOCALAPPDATA%\\OTAlarm\\account.json 에 둔다(다른 PC·다른 Windows 사용자는 못 풂).

실시간(카톡처럼 연결을 열어 둠)
  켜져 있는 동안 Firestore 와 연결 하나를 열어 두고(웹 SDK 와 같은 WebChannel 방식) 이 계정의
  일정이 바뀌면 서버가 바로 알려 준다 → 알림을 받으면 아래 동기화(바뀐 것만 받기)를 곧바로 돌림.
  연결 감시는 '마지막으로 맞춘 시각 이후 바뀐 문서'만 보므로 다시 붙어도 읽기(요금)가 거의 없다.
  연결이 안 되는 곳(회사 프록시 등)에서는 예전처럼 1분마다 확인.

동기화(웹과 같은 저장 구조)
  users/{uid}/events/{id} = {base(시작일), title, color, time, repeat, days, end, alarm, before, deleted, updatedAt}
  users/{uid}/lunar/{id}  = {title, color, lm, ld, yearly, ly, deleted, updatedAt}
  users/{uid}/memos/{id}  = {title, body, pin, at, deleted, updatedAt}      (메모장 — PC 끼리)
  1) 받기: 마지막으로 받은 뒤 바뀐 문서만(updatedAt 기준) → 이 PC 파일에 반영(지움 = deleted)
  2) 올리기: 마지막으로 서버와 맞춘 내용(synced)과 다른 것만 올림, 없어진 것은 deleted 로
  같은 일정을 양쪽에서 동시에 고친 경우는 서버(나중에 받은 쪽)가 이김.

표준 라이브러리만 사용(urllib · http.server · ctypes).
"""

import base64
import codecs
import datetime as _dt
import json
import os
import secrets
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import scheduler

API_KEY = "AIzaSyAVmekAxw5WCusZIYkSl52WI3IUNkbMyJk"   # 웹 앱 공개용 식별자(비밀 아님)
PROJECT = "gyeot-a4e18"
LOGIN_PAGE = "https://kwaho-stack.github.io/Alarm/desktop-login.html"
WEB_URL = "kwaho-stack.github.io/Alarm"
FS_ROOT = f"projects/{PROJECT}/databases/(default)/documents"
FS_URL = "https://firestore.googleapis.com/v1/" + FS_ROOT
TOKEN_URL = "https://securetoken.googleapis.com/v1/token?key=" + API_KEY
SYNC_EVERY = 60          # 초: 실시간 연결이 안 될 때 이만큼마다 받아 오기
LISTEN_URL = "https://firestore.googleapis.com/google.firestore.v1.Firestore/Listen/channel"
LISTEN_DB = f"projects/{PROJECT}/databases/(default)"
LISTEN_RENEW = 50 * 60   # 초: 로그인 키(1시간)가 끝나기 전에 연결을 새로 엶
LISTEN_READ_TIMEOUT = 75 # 초: 서버가 30초마다 '살아 있음'을 보냄 → 이만큼 조용하면 끊긴 것
LOGIN_TIMEOUT = 300      # 초: 브라우저 로그인 기다리는 최대 시간
OVERLAP = 10             # 초: 받아 오기 구간을 조금 겹쳐 놓치는 문서가 없게
EV_KEYS = ("title", "color", "time", "repeat", "days", "end", "alarm", "before", "gid", "etime", "memo")   # gid: 구글 일정 번호 · etime: 끝 시간 · memo: 메모(셋 다 있을 때만)
LUN_KEYS = ("title", "color", "lm", "ld", "yearly", "ly")
MEMO_KEYS = ("title", "body", "pin", "at")
KINDS = ("events", "lunar", "memos")   # 동기화하는 모음(Firestore 컬렉션 이름과 같음)


# ---------------------------------------------------------------- 키 암호화(Windows DPAPI)
def _protect(data):
    if sys.platform.startswith("win"):
        try:
            import ctypes
            from ctypes import wintypes

            class BLOB(ctypes.Structure):
                _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
            buf = ctypes.create_string_buffer(data, len(data))
            src, out = BLOB(len(data), buf), BLOB()
            if ctypes.windll.crypt32.CryptProtectData(ctypes.byref(src), None, None, None, None, 0x1, ctypes.byref(out)):
                enc = ctypes.string_at(out.pbData, out.cbData)
                ctypes.windll.kernel32.LocalFree(out.pbData)
                return "dpapi:" + base64.b64encode(enc).decode("ascii")
        except Exception:
            pass
    return "plain:" + base64.b64encode(data).decode("ascii")


def _unprotect(text):
    kind, _, b64 = str(text or "").partition(":")
    raw = base64.b64decode(b64.encode("ascii")) if b64 else b""
    if kind == "plain":
        return raw
    if kind == "dpapi" and sys.platform.startswith("win"):
        import ctypes
        from ctypes import wintypes

        class BLOB(ctypes.Structure):
            _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
        buf = ctypes.create_string_buffer(raw, len(raw))
        src, out = BLOB(len(raw), buf), BLOB()
        if ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(src), None, None, None, None, 0x1, ctypes.byref(out)):
            dec = ctypes.string_at(out.pbData, out.cbData)
            ctypes.windll.kernel32.LocalFree(out.pbData)
            return dec
    raise ValueError("로그인 키를 풀 수 없음")


# ---------------------------------------------------------------- Firestore 값 변환
def enc(v):
    if v is None:
        return {"nullValue": None}
    if isinstance(v, bool):
        return {"booleanValue": v}
    if isinstance(v, int):
        return {"integerValue": str(v)}
    if isinstance(v, float):
        return {"doubleValue": v}
    if isinstance(v, (list, tuple)):
        return {"arrayValue": {"values": [enc(x) for x in v]}}
    if isinstance(v, dict):
        return {"mapValue": {"fields": {k: enc(x) for k, x in v.items()}}}
    return {"stringValue": str(v)}


def dec(f):
    if not isinstance(f, dict) or not f:
        return None
    k, v = next(iter(f.items()))
    if k == "integerValue":
        return int(v)
    if k == "doubleValue":
        return float(v)
    if k == "arrayValue":
        return [dec(x) for x in (v or {}).get("values", [])]
    if k == "mapValue":
        return {a: dec(b) for a, b in ((v or {}).get("fields") or {}).items()}
    if k == "nullValue":
        return None
    return v   # stringValue · booleanValue · timestampValue


def doc_data(doc):
    """REST 문서 → (id, dict)"""
    fields = {k: dec(v) for k, v in (doc.get("fields") or {}).items()}
    did = str(fields.get("id") or doc.get("name", "").rsplit("/", 1)[-1])
    return did, fields


# ---------------------------------------------------------------- 일정 ↔ 평평한 표
def canon_event(base, ev):
    """일정 하나를 검증된 모양으로(같은 내용이면 늘 같은 JSON)."""
    c = scheduler.clean_events({base: [dict(ev, id=ev.get("id") or "x")]})
    if base not in c:
        return None
    e = c[base][0]
    return dict({"base": base}, **{k: e[k] for k in EV_KEYS if k in e})


def canon_lunar(ev):
    c = scheduler.clean_lunar([dict(ev, id=ev.get("id") or "x")])
    if not c:
        return None
    return {k: c[0][k] for k in LUN_KEYS if k in c[0]}


def flat_events(events):
    out = {}
    for base, evs in (events or {}).items():
        for ev in evs or []:
            c = canon_event(base, ev)
            if c and ev.get("id"):
                out[str(ev["id"])] = c
    return out


def unflat_events(flat):
    out = {}
    for eid, c in flat.items():
        ev = {"id": eid}
        ev.update({k: v for k, v in c.items() if k != "base"})
        out.setdefault(c["base"], []).append(ev)
    return scheduler.clean_events(out)


def flat_lunar(items):
    out = {}
    for ev in items or []:
        c = canon_lunar(ev)
        if c and ev.get("id"):
            out[str(ev["id"])] = c
    return out


def unflat_lunar(flat):
    return scheduler.clean_lunar([dict({"id": i}, **c) for i, c in flat.items()])


def canon_memo(m):
    c = scheduler.clean_memos({"items": [dict(m, id=m.get("id") or "x")]})["items"]
    if not c:
        return None
    return {k: c[0][k] for k in MEMO_KEYS}


def flat_memos(data):
    out = {}
    for m in (data or {}).get("items") or []:
        c = canon_memo(m) if isinstance(m, dict) else None
        if c and m.get("id"):
            out[str(m["id"])] = c
    return out


def unflat_memos(flat):
    return scheduler.clean_memos({"items": [dict({"id": i}, **c) for i, c in flat.items()]})


# 모음별 읽기 · 쓰기 · 평평하게
_LOAD = {"events": lambda: scheduler.load_events(), "lunar": lambda: scheduler.load_lunar(),
         "memos": lambda: scheduler.load_memos()}
_SAVE = {"events": lambda d: scheduler.save_events(d), "lunar": lambda d: scheduler.save_lunar(d),
         "memos": lambda d: scheduler.save_memos(d)}
_FLAT = {"events": flat_events, "lunar": flat_lunar, "memos": flat_memos}
_UNFLAT = {"events": unflat_events, "lunar": unflat_lunar, "memos": unflat_memos}
_CANON = {"events": lambda f: canon_event(f.get("base") or "", f), "lunar": canon_lunar, "memos": canon_memo}


def merge_user_edit(base, new, cur):
    """화면이 base 를 보고 new 로 저장했는데 그사이 cur 로 바뀌었으면: 사용자가 바꾼 것만 cur 에 얹음."""
    out = dict(cur)
    for k in set(base) | set(new):
        if base.get(k) != new.get(k):
            if k in new:
                out[k] = new[k]
            else:
                out.pop(k, None)
    return out


def _ts(s):
    """Firestore 시각 문자열 → UTC datetime(소수 자릿수가 달라도 바르게 비교)"""
    import re
    m = re.match(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(\.\d+)?", str(s))
    if not m:
        return _dt.datetime(1970, 1, 1, tzinfo=_dt.timezone.utc)
    frac = (m.group(2) or ".0")[1:7].ljust(6, "0")
    return _dt.datetime.fromisoformat(m.group(1) + "." + frac + "+00:00")


def _js(o):
    return json.dumps(o, ensure_ascii=False, sort_keys=True)


# ---------------------------------------------------------------- HTTP
class CloudError(Exception):
    def __init__(self, msg, code=None):
        super().__init__(msg)
        self.code = code


def _http(method, url, body=None, token=None, form=False, timeout=20):
    headers = {}
    data = None
    if body is not None:
        if form:
            data = urllib.parse.urlencode(body).encode("utf-8")
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        else:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            return json.loads(raw.decode("utf-8")) if raw else {}
    except urllib.error.HTTPError as e:
        try:
            info = json.loads(e.read().decode("utf-8"))
        except Exception:
            info = {}
        err = info.get("error")
        msg = (err.get("message") if isinstance(err, dict) else err) or f"HTTP {e.code}"
        raise CloudError(str(msg), e.code)
    except (urllib.error.URLError, OSError) as e:
        raise CloudError("인터넷 연결을 확인해 주세요 (" + str(getattr(e, "reason", e)) + ")", "offline")


# ---------------------------------------------------------------- 로그인 받는 작은 서버(127.0.0.1)
_CALLBACK_HTML = """<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>곁두리 데스크</title>
<style>body{font-family:'Pretendard',-apple-system,'Malgun Gothic',sans-serif;display:flex;align-items:center;justify-content:center;
height:100vh;margin:0;color:#171717}div{text-align:center}b{font-size:20px}p{color:#777;font-size:14px}</style></head>
<body><div><b id="t">로그인 정보를 넘기는 중…</b><p id="s"></p></div><script>
var h=location.hash.slice(1);history.replaceState(null,"",location.pathname);
fetch("/done",{method:"POST",headers:{"Content-Type":"application/x-www-form-urlencoded"},body:h})
.then(function(r){return r.text()}).then(function(t){
 document.getElementById("t").textContent=t==="ok"?"로그인 완료!":"로그인하지 못했어요";
 document.getElementById("s").textContent=t==="ok"?"이 창을 닫고 곁두리 데스크로 돌아가세요.":"곁두리 데스크에서 다시 시도해 주세요.";});
</script></body></html>"""


class _LoginServer:
    def __init__(self, on_token):
        self.state = secrets.token_hex(16)
        self.on_token = on_token
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, text, ctype="text/plain; charset=utf-8"):
                b = text.encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(b)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                if self.path.split("?")[0] == "/callback":
                    self._send(200, _CALLBACK_HTML, "text/html; charset=utf-8")
                else:
                    self._send(404, "not found")

            def do_POST(self):
                if self.path != "/done":
                    return self._send(404, "not found")
                n = min(int(self.headers.get("Content-Length") or 0), 16384)
                q = urllib.parse.parse_qs(self.rfile.read(n).decode("utf-8"))
                g = lambda k: (q.get(k) or [""])[0]   # noqa: E731
                if not secrets.compare_digest(g("state"), outer.state) or not g("rt"):
                    return self._send(400, "bad")
                ok = outer.on_token({"rt": g("rt"), "uid": g("uid"), "email": g("email"), "name": g("name"), "photo": g("photo")})
                self._send(200, "ok" if ok else "fail")

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, name="login-callback", daemon=True).start()

    def close(self):
        try:
            self.httpd.shutdown()
            self.httpd.server_close()
        except Exception:
            pass


# ---------------------------------------------------------------- 실시간 연결(WebChannel)
class _Chunks:
    """WebChannel 응답 조각 풀기: '길이\n' + JSON(길이는 UTF-16 글자 수) 이 이어서 옴."""

    def __init__(self):
        self.buf = ""

    @staticmethod
    def _take(text, units):
        n = 0
        for i, ch in enumerate(text):
            if n >= units:
                return i
            n += 2 if ord(ch) > 0xFFFF else 1
        return len(text) if n >= units else -1

    def feed(self, text):
        self.buf += text
        out = []
        while True:
            nl = self.buf.find("\n")
            if nl < 0:
                break
            head = self.buf[:nl].strip()
            if not head.isdigit():
                raise ValueError("bad chunk")
            end = self._take(self.buf[nl + 1:], int(head))
            if end < 0:
                break
            out.append(json.loads(self.buf[nl + 1:nl + 1 + end]))
            self.buf = self.buf[nl + 1 + end:]
        return out


def listen_events(arrays, state):
    """서버가 보낸 [번호, 내용] 묶음을 읽어 state 를 고친다.
    돌려줌: 'changed'(일정이 바뀜) · 'error' · 'close' · None.
    state: {'aid': 마지막 번호, 'current': 처음 결과를 다 받은 target 번호들, 'targets': 전체 target 번호들,
            'pending': 처음 결과에 문서가 있었는지(있으면 다 받은 뒤 한 번 맞춤)}"""
    result = None
    for item in arrays:
        if not isinstance(item, list) or len(item) < 2:
            continue
        state["aid"] = item[0]
        body = item[1]
        if isinstance(body, dict):                       # {"__sm__": {"status": ...}} = 오류
            return "error"
        if not isinstance(body, list):
            continue
        for m in body:
            if m in ("close", "stop"):
                return "close"
            if not isinstance(m, dict):
                continue
            tc = m.get("targetChange")
            if tc:
                if tc.get("cause") or tc.get("targetChangeType") == "REMOVE":
                    return "error"
                if tc.get("targetChangeType") == "CURRENT":
                    state["current"] |= set(tc.get("targetIds") or state["targets"])
                    if state["current"] >= state["targets"] and state.get("pending"):
                        state["pending"] = False
                        result = "changed"
                continue
            if any(k in m for k in ("documentChange", "documentDelete", "documentRemove")):
                if state["current"] >= state["targets"]:
                    result = "changed"
                else:
                    state["pending"] = True
    return result


def listen_targets(uid, since):
    """이 계정의 events · lunar · memos 에서 since 이후 바뀐 문서만 지켜보는 요청(모음마다 하나)."""
    out = []
    for i, col in enumerate(KINDS):
        q = {"from": [{"collectionId": col}]}
        if since:
            q["where"] = {"fieldFilter": {"field": {"fieldPath": "updatedAt"}, "op": "GREATER_THAN",
                                          "value": {"timestampValue": since}}}
        out.append({"database": LISTEN_DB, "addTarget": {"targetId": 2 + 2 * i,
                    "query": {"parent": f"{FS_ROOT}/users/{uid}", "structuredQuery": q}}})
    return out


def _listen_url(**q):
    qs = {"database": LISTEN_DB, "VER": "8"}
    qs.update(q)
    qs.update({"zx": secrets.token_hex(6), "t": "1"})
    return LISTEN_URL + "?" + urllib.parse.urlencode(qs)


# ---------------------------------------------------------------- 계정 + 동기화
class Cloud:
    def __init__(self, on_change=None, on_status=None, directory=None):
        self.dir = directory
        self.on_change = on_change or (lambda: None)     # 받아 온 일정으로 이 PC 파일이 바뀌었을 때
        self.on_status = on_status or (lambda st: None)  # 계정·동기화 상태가 바뀌었을 때
        self.lock = threading.RLock()                    # 일정 파일 읽기·쓰기(화면 저장과 동기화가 겹치지 않게)
        self.rev = 0                                     # 받아 온 내용으로 파일이 바뀔 때마다 +1
        self._base = {}                                  # 화면이 마지막으로 불러간 내용: kind → (rev, flat)
        self._sync_lock = threading.Lock()
        self._kick = threading.Event()
        self._id_token, self._id_exp = None, 0.0
        self._login = None                               # 진행 중인 브라우저 로그인
        self._login_state = {"state": "idle"}
        self._status = {"state": "idle", "at": None, "error": None, "uploaded": None}
        self._thread = None
        self._listen_thread = None
        self.live = False                                # 실시간 연결이 살아 있는지
        self.http = _http                                # 통신(테스트에서 가짜로 바꿔 끼움)

    # ---- 파일
    def _path(self, name):
        return os.path.join(self.dir or scheduler.data_dir(), name)

    def _read(self, name, default):
        try:
            with open(self._path(name), "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return default

    def _write(self, name, data):
        p = self._path(name)
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, p)

    def _remove(self, name):
        try:
            os.remove(self._path(name))
        except OSError:
            pass

    # ---- 계정
    def account(self):
        a = self._read("account.json", None)
        if not isinstance(a, dict) or not a.get("uid") or not a.get("rt"):
            return None
        return {"uid": a["uid"], "email": a.get("email") or "", "name": a.get("name") or "", "photo": a.get("photo") or ""}

    def info(self):
        """화면용: 계정 · 로그인 진행 · 동기화 상태."""
        return {"account": self.account(), "login": dict(self._login_state), "sync": dict(self._status), "web": WEB_URL}

    def _refresh_token(self):
        a = self._read("account.json", None)
        if not a:
            raise CloudError("로그인이 필요해요", "signed_out")
        return _unprotect(a["rt"]).decode("utf-8")

    def id_token(self):
        if self._id_token and time.time() < self._id_exp - 60:
            return self._id_token
        try:
            r = self.http("POST", TOKEN_URL, {"grant_type": "refresh_token", "refresh_token": self._refresh_token()}, form=True)
        except CloudError as e:
            if e.code in (400, 401, 403):
                # 키가 만료·취소됨 → 다시 로그인해야 함(이 PC 일정은 그대로)
                self.logout(keep_status=True)
                raise CloudError("로그인이 만료됐어요. 다시 로그인해 주세요", "signed_out")
            raise
        self._id_token = r.get("id_token")
        self._id_exp = time.time() + int(r.get("expires_in") or 3600)
        new_rt = r.get("refresh_token")
        if new_rt and new_rt != self._refresh_token():
            a = self._read("account.json", {})
            a["rt"] = _protect(new_rt.encode("utf-8"))
            self._write("account.json", a)
        return self._id_token

    # ---- 브라우저 로그인
    def login_start(self, open_browser=True):
        self.login_cancel()

        def got(info):
            try:
                r = self.http("POST", TOKEN_URL, {"grant_type": "refresh_token", "refresh_token": info["rt"]}, form=True)
                uid = r.get("user_id") or info.get("uid")
                if not uid or (info.get("uid") and info["uid"] != uid):
                    raise CloudError("계정 정보가 맞지 않아요")
                prev = self._read("account.json", {}) or {}
                self._write("account.json", {"uid": uid, "email": info.get("email") or "", "name": info.get("name") or "",
                                             "photo": info.get("photo") or "",
                                             "rt": _protect((r.get("refresh_token") or info["rt"]).encode("utf-8"))})
                if prev.get("uid") != uid:
                    self._remove("sync.json")     # 다른 계정 → 처음부터 맞춤(이 PC 일정은 새 계정에 합쳐짐)
                self._id_token = r.get("id_token")
                self._id_exp = time.time() + int(r.get("expires_in") or 3600)
                self._login_state = {"state": "done"}
                self._emit()
                threading.Thread(target=self._first_sync, daemon=True).start()
                return True
            except Exception as e:
                self._login_state = {"state": "error", "error": str(e)}
                self._emit()
                return False
            finally:
                threading.Thread(target=self.login_cancel, kwargs={"keep_state": True}, daemon=True).start()

        srv = _LoginServer(got)
        self._login = srv
        url = LOGIN_PAGE + "?" + urllib.parse.urlencode({"port": srv.port, "state": srv.state})
        self._login_state = {"state": "waiting", "url": url, "until": time.time() + LOGIN_TIMEOUT}
        threading.Timer(LOGIN_TIMEOUT, lambda s=srv: self._login_timeout(s)).start()
        if open_browser:
            try:
                webbrowser.open(url)
            except Exception:
                pass
        self._emit()
        return self.info()

    def _login_timeout(self, srv):
        if self._login is srv and self._login_state.get("state") == "waiting":
            self.login_cancel()
            self._login_state = {"state": "error", "error": "로그인 시간이 지났어요. 다시 눌러 주세요"}
            self._emit()

    def login_reopen(self):
        url = self._login_state.get("url")
        if url:
            try:
                webbrowser.open(url)
            except Exception:
                pass
        return self.info()

    def login_cancel(self, keep_state=False):
        srv, self._login = self._login, None
        if srv:
            if keep_state:
                time.sleep(0.3)   # 브라우저에 '완료' 답을 보낼 시간
            srv.close()
        if not keep_state:
            self._login_state = {"state": "idle"}
        return self.info()

    def logout(self, keep_status=False):
        self._remove("account.json")
        self._remove("sync.json")
        self._id_token, self._id_exp = None, 0.0
        self._login_state = {"state": "idle"}
        if not keep_status:
            self._status = {"state": "idle", "at": None, "error": None, "uploaded": None}
        else:
            self._status = dict(self._status, state="error", error="로그인이 만료됐어요. 다시 로그인해 주세요")
        self._emit()
        return self.info()

    def _emit(self):
        try:
            self.on_status(self.info())
        except Exception:
            pass

    # ---- 화면이 일정을 불러가고 저장할 때(그사이 받아 온 내용과 합침)
    def load_for_ui(self, kind):
        with self.lock:
            data = _LOAD[kind]()
            self._base[kind] = (self.rev, _FLAT[kind](data))
            return data

    def save_from_ui(self, kind, data):
        with self.lock:
            flat_new = _FLAT[kind](data)
            rev, base = self._base.get(kind, (self.rev, None))
            if base is not None and rev != self.rev:
                cur = _FLAT[kind](_LOAD[kind]())
                flat_new = merge_user_edit(base, flat_new, cur)
                data = _UNFLAT[kind](flat_new)
                merged = True
            else:
                merged = False
            ok = _SAVE[kind](data)
            self._base[kind] = (self.rev, flat_new)
        if merged:
            self._safe_change()
        self.request_sync()
        return ok

    def _safe_change(self):
        try:
            self.on_change()
        except Exception:
            pass

    # ---- 동기화
    def start(self):
        if self._thread:
            return
        def loop():
            while True:
                kicked = self._kick.wait(SYNC_EVERY)
                if not kicked and self.live:
                    continue        # 실시간 연결 중: 바뀌었다는 알림(또는 저장)이 올 때만 맞춤 — 따로 확인 안 함
                time.sleep(1.5 if kicked else 0)   # 연달아 저장하면 한 번에 올림
                self._kick.clear()
                if self.account():
                    try:
                        self.sync()
                    except Exception:
                        pass
        self._thread = threading.Thread(target=loop, name="cloud-sync", daemon=True)
        self._thread.start()
        self._listen_thread = threading.Thread(target=self._listen_loop, name="cloud-live", daemon=True)
        self._listen_thread.start()
        if self.account():
            self.request_sync()

    def request_sync(self):
        self._kick.set()

    # ---- 실시간 연결: 바뀌면 서버가 바로 알려 줌 → 곧바로 동기화
    def _listen_loop(self):
        wait = 2
        while True:
            acc = self.account()
            last = (self._read("sync.json", {}) or {}).get("last") if acc else None
            if not acc or not last:          # 로그인 전 · 첫 동기화 전에는 기다림
                self.live = False
                time.sleep(5)
                continue
            try:
                ok = self._listen_once(acc["uid"], last)
            except Exception:
                ok = False
            self.live = False
            if ok:
                wait = 2
                continue
            time.sleep(wait)                 # 잘 안 되면 점점 길게 쉬었다가 다시(최대 5분)
            wait = min(wait * 2, 300)

    def _listen_once(self, uid, since):
        """연결 하나를 열어 두고 알림을 기다림. 정상적으로 다시 열어야 할 때 True, 오류면 False."""
        token = self.id_token()
        msgs = listen_targets(uid, since)
        body = {"count": str(len(msgs)), "ofs": "0"}
        for i, m in enumerate(msgs):
            body[f"req{i}___data__"] = json.dumps(m)
        hdr = {"Authorization": "Bearer " + token, "Content-Type": "application/x-www-form-urlencoded",
               "google-cloud-resource-prefix": LISTEN_DB}
        req = urllib.request.Request(_listen_url(RID=str(secrets.randbelow(80000) + 10000), CVER="22",
                                                 **{"X-HTTP-Session-Id": "gsessionid"}),
                                     data=urllib.parse.urlencode(body).encode("utf-8"), headers=hdr, method="POST")
        with urllib.request.urlopen(req, timeout=30) as r:
            gsid = r.headers.get("X-HTTP-Session-Id") or ""
            first = _Chunks().feed(r.read().decode("utf-8"))
        sid = first[0][0][1][1]
        state = {"aid": 0, "current": set(), "targets": {m["addTarget"]["targetId"] for m in msgs}, "pending": False}
        if listen_events([a for c in first for a in c], state) == "error":
            return False
        started = time.time()
        while True:
            q = {"RID": "rpc", "SID": sid, "CI": "0", "AID": str(state["aid"]), "TYPE": "xmlhttp"}
            if gsid:
                q["gsessionid"] = gsid
            req = urllib.request.Request(_listen_url(**q), headers={"Authorization": "Bearer " + token})
            with urllib.request.urlopen(req, timeout=LISTEN_READ_TIMEOUT) as r:
                dec = codecs.getincrementaldecoder("utf-8")()
                chunks = _Chunks()
                while True:
                    b = r.read1(65536) if hasattr(r, "read1") else r.read(65536)
                    if not b:
                        break
                    got = listen_events([a for c in chunks.feed(dec.decode(b)) for a in c], state)
                    if got == "error":
                        self._id_token = None     # 키 문제일 수 있으니 다음엔 새 키로
                        return False
                    if got == "close":
                        return True
                    if state["current"] >= state["targets"]:
                        self.live = True
                    if got == "changed":
                        self.request_sync()
                    acc = self.account()
                    if not acc or acc["uid"] != uid or time.time() - started > LISTEN_RENEW:
                        return True              # 로그아웃 · 다른 계정 · 키 바꿀 때 → 새로 엶

    def _first_sync(self):
        try:
            self.sync(first=True)
        except Exception:
            pass

    def _query(self, uid, col, since, token):
        q = {"from": [{"collectionId": col}]}
        if since:
            q["where"] = {"fieldFilter": {"field": {"fieldPath": "updatedAt"}, "op": "GREATER_THAN_OR_EQUAL",
                                          "value": {"timestampValue": since}}}
        rows = self.http("POST", f"{FS_URL}/users/{uid}:runQuery", {"structuredQuery": q}, token=token, timeout=30)
        return [r["document"] for r in rows if isinstance(r, dict) and r.get("document")]

    def sync(self, first=False):
        """받기 → 올리기. 결과 상태를 돌려줌."""
        with self._sync_lock:
            return self._sync(first)

    def _sync(self, first):
        acc = self.account()
        if not acc:
            return self.info()
        self._status = dict(self._status, state="syncing", error=None)
        self._emit()
        changed = False
        try:
            token = self.id_token()
            uid = acc["uid"]
            st = self._read("sync.json", {})
            if st.get("uid") != uid:
                st = {"uid": uid, "last": None, "synced": {}}
            synced = st.get("synced") or {}
            since = None
            if st.get("last"):
                since = (_ts(st["last"]) - _dt.timedelta(seconds=OVERLAP)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
            remote = {c: self._query(uid, c, since, token) for c in KINDS}
            # 1) 받기 → 이 PC 파일에 반영
            newest = st.get("last")
            with self.lock:
                flats = {k: _FLAT[k](_LOAD[k]()) for k in KINDS}
                dirty = set()
                for col, docs in remote.items():
                    cur = flats[col]
                    for d in docs:
                        did, f = doc_data(d)
                        up = f.get("updatedAt") or d.get("updateTime")
                        if up and (not newest or _ts(up) > _ts(newest)):
                            newest = up
                        key = col + "|" + did
                        if f.get("deleted"):
                            if key not in synced:
                                continue   # 이미 지운 것으로 맞춰 둠(이 PC 에서 같은 id 를 새로 만든 경우도 그대로)
                            synced.pop(key, None)
                            if did in cur:
                                cur.pop(did)
                                changed = True
                                dirty.add(col)
                            continue
                        c = _CANON[col](f)
                        if not c:
                            continue
                        if synced.get(key) == _js(c):
                            continue   # 이미 맞춘 내용(겹쳐 받은 것) → 이 PC 에서 고치거나 지운 게 있으면 그대로 둠
                        synced[key] = _js(c)
                        if cur.get(did) != c:
                            cur[did] = c
                            changed = True
                            dirty.add(col)
                if changed:
                    for k in dirty:
                        _SAVE[k](_UNFLAT[k](flats[k]))
                    self.rev += 1
                # 2) 올리기: 서버와 맞춘 내용(synced)과 다른 것만
                now = {}
                for k in KINDS:
                    now.update({k + "|" + i: v for i, v in flats[k].items()})
            writes, uploaded = [], 0
            for key, c in now.items():
                j = _js(c)
                if synced.get(key) != j:
                    writes.append((key, c))
                    synced[key] = j
                    uploaded += 1
            for key in [k for k in synced if k not in now]:
                writes.append((key, None))
                synced.pop(key, None)
            for i in range(0, len(writes), 400):
                body = {"writes": []}
                for key, c in writes[i:i + 400]:
                    col, did = key.split("|", 1)
                    fields = {"id": enc(did), "deleted": enc(c is None)}
                    if c is not None:
                        fields.update({k: enc(v) for k, v in c.items()})
                    body["writes"].append({"update": {"name": f"{FS_ROOT}/users/{uid}/{col}/{did}", "fields": fields},
                                           "updateTransforms": [{"fieldPath": "updatedAt", "setToServerValue": "REQUEST_TIME"}]})
                self.http("POST", f"{FS_URL}:commit", body, token=token, timeout=30)
            st.update({"last": newest, "synced": synced})
            self._write("sync.json", st)
            self._status = {"state": "ok", "at": _dt.datetime.now().strftime("%H:%M"), "error": None,
                            "uploaded": uploaded if first else self._status.get("uploaded")}
        except CloudError as e:
            self._status = dict(self._status, state="offline" if e.code == "offline" else "error", error=str(e))
        except Exception as e:   # 예상 못 한 오류도 화면에 알림
            self._status = dict(self._status, state="error", error=str(e))
        self._emit()
        if changed:
            self._safe_change()
        return self.info()
