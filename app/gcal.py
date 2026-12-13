#!/usr/bin/env python3
"""
구글 캘린더 양방향 연동 (구글 '기본 캘린더' ↔ 곁두리 일정)
==========================================================

연결
  설정의 '구글 캘린더 연결' → 기본 브라우저로 구글 허락 화면(데스크톱 앱 OAuth, PKCE)을 열고
  http://127.0.0.1:임시포트/ 로 돌아온 코드를 키(refresh token)로 바꿔 gcal.json 에 둔다
  (Windows 는 DPAPI 로 암호화 — cloud._protect).

맞추기(5분마다 + 일정을 저장하거나 다른 기기 일정이 들어왔을 때)
  1) 받기: 구글에서 바뀐 것만(syncToken). 처음엔 1년 전부터 전부.
     구글 일정 → 곁두리 일정으로 바꿔 이 PC 일정 파일에 반영(구글에서 지움 = 여기서도 지움).
  2) 올리기: 마지막으로 구글과 맞춘 내용과 다른 일정만. 새 일정은 추가, 고친 일정은 바뀐 칸만
     고침(구글에만 있는 끝 시간 · 반복 끝날 등은 그대로 둠), 없어진 일정은 구글에서도 지움.
  같은 일정을 양쪽에서 동시에 고친 경우는 구글이 이김.

같은 일정이 두 번 생기지 않게
  곁두리에서 만든 일정은 구글 일정 번호를 곁두리 id 로부터 정해서 넣는다(gid_for) → 여러 기기가
  동시에 올려도 하나. 구글에서 만든 일정은 곁두리 id 를 구글 번호로부터 정하고(app_id_for)
  구글 번호를 일정의 gid 칸에 적어 둔다(계정 동기화로 다른 기기도 앎).

표준 라이브러리만 사용.
"""

import base64
import datetime as _dt
import hashlib
import json
import os
import secrets
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cloud
import scheduler

CLIENT_ID = "46595019557-8pdf9qi101mkh6hrar5f0mdbnrgq9qmd.apps.googleusercontent.com"
try:   # 빌드할 때 GitHub 비밀값으로 만들어 넣는 파일(저장소에는 없음)
    from gsecret import CLIENT_SECRET   # type: ignore
except Exception:
    CLIENT_SECRET = os.environ.get("GCAL_CLIENT_SECRET", "")

SCOPE_CAL = "https://www.googleapis.com/auth/calendar.events"
SCOPE = SCOPE_CAL + " openid email"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
API = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
SYNC_EVERY = 300          # 초: 따로 바뀐 게 없어도 이만큼마다 맞춤
CONNECT_TIMEOUT = 300     # 초: 브라우저에서 허락 기다리는 최대 시간
PAST_DAYS = 365           # 처음 연결할 때 이만큼 지난 일정부터 가져옴
MASS_DELETE = 5           # 한 번에 이보다 많이, 그리고 절반 넘게 없어지면 지우지 않고 다시 받아 옴
DEFAULT_TZ = "Asia/Seoul"

DOW = ["SU", "MO", "TU", "WE", "TH", "FR", "SA"]   # 0=일요일(화면과 같음)
TO_G_COLOR = {"green": "10", "amber": "5", "blue": "9", "red": "11", "pink": "4", "teal": "7", "prism": "3"}
FROM_G_COLOR = {"2": "green", "3": "prism", "4": "pink", "5": "amber", "6": "amber", "7": "teal",
                "9": "blue", "10": "green", "11": "red"}
BEFORES = (0, 5, 10, 30, 60)
GID_PREFIX = "gdk"        # 곁두리에서 만든 일정의 구글 번호 머리(base32hex 글자만)


# ---------------------------------------------------------------- 번호 맞추기
def gid_for(app_id):
    """곁두리 id → 구글 일정 번호(구글이 허락하는 a-v, 0-9 글자만)."""
    return GID_PREFIX + base64.b32hexencode(app_id.encode("utf-8")).decode("ascii").lower().rstrip("=")


def app_id_from_gid(gid):
    """gid_for 로 만든 번호면 원래 곁두리 id, 아니면 None."""
    if not gid.startswith(GID_PREFIX):
        return None
    s = gid[len(GID_PREFIX):].upper()
    try:
        t = base64.b32hexdecode(s + "=" * (-len(s) % 8)).decode("utf-8")
    except Exception:
        return None
    return t if 0 < len(t) <= 24 and t.isprintable() else None


def app_id_for(gid):
    """구글에서 만든 일정의 곁두리 id(늘 같은 값 → 여러 기기가 받아도 하나)."""
    return app_id_from_gid(gid) or "g" + hashlib.sha1(gid.encode("utf-8")).hexdigest()[:16]


def _core(c):
    return {k: v for k, v in c.items() if k != "gid"}


def _norm(c):
    """비교용: 끝 시간이 없는 하루짜리 시간 일정은 구글처럼 '시작 + 1시간'에 끝나는 것으로 봄
    (안 그러면 올린 일정이 끝 시간을 달고 돌아와 한 번 더 바뀐 것으로 잡힘)."""
    c = _core(c)
    if c.get("time") and not c.get("etime") and not c.get("end"):
        h, m = map(int, c["time"].split(":"))
        t = h * 60 + m + 60
        if t < 24 * 60:
            c = dict(c, etime="%02d:%02d" % divmod(t, 60))
    return c


def _key(c):
    return cloud._js(_norm(c))


# ---------------------------------------------------------------- 구글 ↔ 곁두리 변환
def _parse_dt(s):
    s = str(s)
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    d = _dt.datetime.fromisoformat(s)
    return d.astimezone() if d.tzinfo else d   # 이 PC 시간대로


def _js_dow(d):
    return (d.weekday() + 1) % 7


def parse_rrule(rec, base):
    """구글 반복 → (repeat, days). 격주·횟수 같은 건 가장 가까운 것으로."""
    for line in rec or []:
        if not str(line).upper().startswith("RRULE:"):
            continue
        p = dict(kv.split("=", 1) for kv in str(line)[6:].upper().split(";") if "=" in kv)
        f = p.get("FREQ", "")
        if f == "DAILY":
            return "weekly", list(range(7))
        if f == "WEEKLY":
            ds = sorted({DOW.index(x[-2:]) for x in p.get("BYDAY", "").split(",") if x[-2:] in DOW})
            return "weekly", ds or [_js_dow(base)]
        if f == "MONTHLY":
            return "monthly", []
        if f == "YEARLY":
            return "yearly", []
    return "", []


def from_google(g):
    """구글 일정 → (곁두리 일정(canon, gid 없음), 걸리는 분 또는 None). 못 바꾸면 (None, None)."""
    s, e = g.get("start") or {}, g.get("end") or {}
    dur = None
    etime = ""
    try:
        if s.get("date"):
            b = _dt.date.fromisoformat(s["date"])
            tm = ""
            ed = _dt.date.fromisoformat(e["date"]) - _dt.timedelta(days=1) if e.get("date") else b
        elif s.get("dateTime"):
            sd = _parse_dt(s["dateTime"])
            b, tm = sd.date(), sd.strftime("%H:%M")
            ee = _parse_dt(e["dateTime"]) if e.get("dateTime") else sd + _dt.timedelta(hours=1)
            dur = max(0, int((ee - sd).total_seconds() // 60))
            ed = (ee - _dt.timedelta(minutes=1)).date() if ee > sd else b   # 자정에 끝나면 그 전날까지
            if ee > sd:
                etime = "23:59" if ee.date() > ed else ee.strftime("%H:%M")
        else:
            return None, None
    except (ValueError, KeyError, TypeError):
        return None, None
    rep, days = parse_rrule(g.get("recurrence"), b)
    rem = g.get("reminders") or {}
    pops = [o.get("minutes") for o in rem.get("overrides") or []
            if o.get("method") == "popup" and isinstance(o.get("minutes"), int)]
    alarm = bool(tm) and bool(pops) and not rem.get("useDefault")
    before = min(BEFORES, key=lambda x: abs(x - min(pops))) if alarm else 0
    ev = {"title": (g.get("summary") or "").strip() or "(제목 없음)",
          "color": FROM_G_COLOR.get(str(g.get("colorId") or ""), ""),
          "time": tm, "repeat": rep, "days": days,
          "end": ed.isoformat() if ed > b else "", "alarm": alarm, "before": before, "etime": etime}
    return cloud.canon_event(b.isoformat(), ev), dur


def to_google(c, tz, dur=None):
    """곁두리 일정 → 구글 일정 내용(전부)."""
    b = _dt.date.fromisoformat(c["base"])
    ed = _dt.date.fromisoformat(c["end"]) if c.get("end") else b
    if c.get("time"):
        h, m = map(int, c["time"].split(":"))
        st = _dt.datetime.combine(b, _dt.time(h, m))
        if c.get("etime"):                      # 끝 시간이 있으면 끝날 그 시각(23:59 = 다음 날 0시)
            eh, em = map(int, c["etime"].split(":"))
            et = (_dt.datetime.combine(ed + _dt.timedelta(days=1), _dt.time(0, 0)) if c["etime"] == "23:59"
                  else _dt.datetime.combine(ed, _dt.time(eh, em)))
            if et <= st:
                et = st + _dt.timedelta(minutes=60)
        else:
            et = st + _dt.timedelta(minutes=dur if dur is not None else 60)
            if (et - _dt.timedelta(minutes=1)).date() != max(ed, b) and not (dur == 0 and ed == b):
                et = _dt.datetime.combine(ed, _dt.time(h, m)) + _dt.timedelta(minutes=60)   # 끝날을 바꿨으면 새로
        fmt = "%Y-%m-%dT%H:%M:00"
        start, end = {"dateTime": st.strftime(fmt), "timeZone": tz}, {"dateTime": et.strftime(fmt), "timeZone": tz}
    else:
        start, end = {"date": b.isoformat()}, {"date": (ed + _dt.timedelta(days=1)).isoformat()}
    rep = c.get("repeat") or ""
    if rep == "weekly":
        rec = ["RRULE:FREQ=WEEKLY;BYDAY=" + ",".join(DOW[d] for d in (c.get("days") or [_js_dow(b)]))]
    elif rep in ("monthly", "yearly"):
        rec = ["RRULE:FREQ=" + rep.upper()]
    else:
        rec = []
    alarm = bool(c.get("alarm")) and bool(c.get("time"))
    return {"summary": c["title"], "start": start, "end": end, "recurrence": rec,
            "colorId": TO_G_COLOR.get(c.get("color") or ""),
            "reminders": {"useDefault": False,
                          "overrides": [{"method": "popup", "minutes": int(c.get("before") or 0)}] if alarm else []}}


# 곁두리 칸 → 구글 칸(고친 칸만 올릴 때)
_FIELDS = (({"title"}, ("summary",)),
           ({"base", "time", "end", "etime"}, ("start", "end")),
           ({"repeat", "days"}, ("recurrence",)),
           ({"color"}, ("colorId",)),
           ({"alarm", "before", "time"}, ("reminders",)))


def patch_body(old, new, full):
    out = {}
    for keys, gkeys in _FIELDS:
        if any(old.get(k) != new.get(k) for k in keys):
            out.update({g: full[g] for g in gkeys})
    return out


# ---------------------------------------------------------------- 허락 받는 작은 서버(127.0.0.1)
_DONE_HTML = """<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>곁두리 데스크</title>
<style>body{font-family:'Pretendard',-apple-system,'Malgun Gothic',sans-serif;display:flex;align-items:center;justify-content:center;
height:100vh;margin:0;color:#171717}div{text-align:center}b{font-size:20px}p{color:#777;font-size:14px}</style></head>
<body><div><b>%s</b><p>%s</p></div></body></html>"""


class _CodeServer:
    def __init__(self, state, on_code):
        outer = self
        self.state = state

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                g = lambda k: (q.get(k) or [""])[0]   # noqa: E731
                if not g("state") and not g("code") and not g("error"):
                    self.send_response(404)
                    self.end_headers()
                    return
                ok = False
                if secrets.compare_digest(g("state"), outer.state) and g("code"):
                    ok = on_code(g("code"))
                elif g("error"):
                    on_code(None, g("error"))
                head, sub = (("구글 캘린더 연결 완료!", "이 창을 닫고 곁두리 데스크로 돌아가세요.") if ok else
                             ("연결하지 못했어요", "곁두리 데스크에서 다시 시도해 주세요."))
                b = (_DONE_HTML % (head, sub)).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(b)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(b)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, name="gcal-callback", daemon=True).start()

    def close(self):
        try:
            self.httpd.shutdown()
            self.httpd.server_close()
        except Exception:
            pass


def _b64url(b):
    return base64.urlsafe_b64encode(b).decode("ascii").rstrip("=")


def _jwt_email(tok):
    try:
        p = tok.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)).decode("utf-8")).get("email") or ""
    except Exception:
        return ""


# ---------------------------------------------------------------- 연동
class GCal:
    def __init__(self, cl, on_status=None, on_change=None):
        self.cloud = cl                                    # 일정 파일 잠금 · 계정 동기화 깨우기에 씀
        self.on_status = on_status or (lambda info: None)
        self.on_change = on_change or (lambda: None)       # 구글에서 받은 것으로 이 PC 일정이 바뀜 → 화면 다시 그림
        self.http = cloud._http                            # 통신(테스트에서 가짜로 바꿔 끼움)
        self._lock = threading.Lock()
        self._kick = threading.Event()
        self._thread = None
        self._srv = None
        self._access, self._access_exp = None, 0.0
        self._status = {"state": "idle", "at": None, "error": None}

    # ---- 파일
    def _read(self):
        return self.cloud._read("gcal.json", None) or {}

    def _write(self, data):
        self.cloud._write("gcal.json", data)

    def connected(self):
        return bool(self._read().get("rt"))

    def info(self):
        st = self._read()
        return {"configured": bool(CLIENT_SECRET), "connected": bool(st.get("rt")), "email": st.get("email") or "",
                "status": dict(self._status)}

    def _emit(self):
        try:
            self.on_status(self.info())
        except Exception:
            pass

    def _set(self, **kw):
        self._status = dict(self._status, **kw)
        self._emit()

    # ---- 연결(브라우저에서 허락)
    def connect(self, open_browser=True):
        if not CLIENT_SECRET:
            self._set(state="error", error="이 버전에는 구글 연동 키가 없어요")
            return self.info()
        self.cancel()
        verifier = secrets.token_urlsafe(48)
        state = secrets.token_hex(16)
        box = {}

        def got(code, err=None):
            if not code:
                self._set(state="error", error="허락하지 않았어요" if err == "access_denied" else "연결하지 못했어요")
                threading.Thread(target=self.cancel, daemon=True).start()
                return False
            try:
                r = self.http("POST", TOKEN_URL, {"code": code, "client_id": CLIENT_ID, "client_secret": CLIENT_SECRET,
                                                  "redirect_uri": box["redirect"], "grant_type": "authorization_code",
                                                  "code_verifier": verifier}, form=True)
                if SCOPE_CAL not in str(r.get("scope") or ""):
                    raise cloud.CloudError("캘린더 권한에 체크하고 다시 연결해 주세요")
                if not r.get("refresh_token"):
                    raise cloud.CloudError("연결 키를 받지 못했어요. 다시 연결해 주세요")
                self._write({"email": _jwt_email(r.get("id_token") or ""),
                             "rt": cloud._protect(r["refresh_token"].encode("utf-8")),
                             "since": _dt.datetime.now().isoformat(timespec="seconds"), "ev": {}})
                self._access = r.get("access_token")
                self._access_exp = time.time() + int(r.get("expires_in") or 3600) - 60
                self._set(state="syncing", error=None)
                self.request_sync()
                return True
            except Exception as e:
                self._set(state="error", error=str(e))
                return False
            finally:
                threading.Thread(target=self.cancel, daemon=True).start()

        srv = _CodeServer(state, got)
        self._srv = srv
        box["redirect"] = f"http://127.0.0.1:{srv.port}/"
        url = AUTH_URL + "?" + urllib.parse.urlencode({
            "client_id": CLIENT_ID, "redirect_uri": box["redirect"], "response_type": "code", "scope": SCOPE,
            "code_challenge": _b64url(hashlib.sha256(verifier.encode("ascii")).digest()),
            "code_challenge_method": "S256", "state": state, "access_type": "offline", "prompt": "consent"})
        self._status = {"state": "waiting", "at": None, "error": None, "url": url}
        t = threading.Timer(CONNECT_TIMEOUT, lambda s=srv: self._timeout(s))
        t.daemon = True
        t.start()
        if open_browser:
            try:
                webbrowser.open(url)
            except Exception:
                pass
        self._emit()
        return self.info()

    def reopen(self):
        url = self._status.get("url")
        if url and self._status.get("state") == "waiting":
            try:
                webbrowser.open(url)
            except Exception:
                pass
        return self.info()

    def _timeout(self, srv):
        if self._srv is srv and self._status.get("state") == "waiting":
            self.cancel()
            self._set(state="error", error="시간이 지났어요. 다시 눌러 주세요")

    def cancel(self):
        srv, self._srv = self._srv, None
        if srv:
            srv.close()
        if self._status.get("state") == "waiting":
            self._status = {"state": "idle", "at": None, "error": None}
            self._emit()
        return self.info()

    def disconnect(self):
        """연결 끊기: 키를 지우고 구글에도 알림. 이 PC 일정(받아 온 것 포함)은 그대로."""
        st = self._read()
        with self._lock:
            try:
                rt = cloud._unprotect(st["rt"]).decode("utf-8") if st.get("rt") else ""
                if rt:
                    self.http("POST", REVOKE_URL, {"token": rt}, form=True, timeout=10)
            except Exception:
                pass
            self.cloud._remove("gcal.json")
            self._access, self._access_exp = None, 0.0
            self._status = {"state": "idle", "at": None, "error": None}
        self._emit()
        return self.info()

    def _token(self):
        if self._access and time.time() < self._access_exp:
            return self._access
        st = self._read()
        if not st.get("rt"):
            raise cloud.CloudError("연결이 필요해요", "signed_out")
        try:
            r = self.http("POST", TOKEN_URL, {"grant_type": "refresh_token", "client_id": CLIENT_ID,
                                              "client_secret": CLIENT_SECRET,
                                              "refresh_token": cloud._unprotect(st["rt"]).decode("utf-8")}, form=True)
        except cloud.CloudError as e:
            if e.code in (400, 401):
                raise cloud.CloudError("구글 연결이 풀렸어요. 연결을 끊고 다시 연결해 주세요", "expired")
            raise
        self._access = r["access_token"]
        self._access_exp = time.time() + int(r.get("expires_in") or 3600) - 60
        return self._access

    # ---- 돌리기
    def start(self):
        if self._thread:
            return

        def loop():
            while True:
                self._kick.wait(SYNC_EVERY)
                time.sleep(3 if self._kick.is_set() else 0)   # 연달아 저장하면 한 번에
                self._kick.clear()
                if self.connected():
                    try:
                        self.sync()
                    except Exception:
                        pass
        self._thread = threading.Thread(target=loop, name="gcal-sync", daemon=True)
        self._thread.start()
        if self.connected():
            self.request_sync()

    def request_sync(self):
        self._kick.set()

    def sync(self):
        with self._lock:
            if not self.connected():
                return self.info()
            self._set(state="syncing", error=None)
            try:
                changed = self._sync()
                self._status = {"state": "ok", "at": _dt.datetime.now().strftime("%H:%M"), "error": None}
            except cloud.CloudError as e:
                changed = False
                self._status = {"state": "offline" if e.code == "offline" else "error", "at": self._status.get("at"),
                                "error": str(e)}
            except Exception as e:
                changed = False
                self._status = {"state": "error", "at": self._status.get("at"), "error": str(e)}
        self._emit()
        if changed:
            self.cloud.rev += 1
            try:
                self.on_change()          # 화면 다시 그림
            except Exception:
                pass
            self.cloud.request_sync()     # 계정(다른 기기)에도 올림
        return self.info()

    def _list(self, token, st):
        """구글에서 바뀐 일정 받기 → (items, 다음 syncToken, 시간대)."""
        items, page, tz, nxt = [], None, None, None
        q = {"showDeleted": "true", "maxResults": "250"}
        if st.get("sync"):
            q["syncToken"] = st["sync"]
        else:
            since = _dt.datetime.now(_dt.timezone.utc) - _dt.timedelta(days=PAST_DAYS)
            q["timeMin"] = since.strftime("%Y-%m-%dT%H:%M:%SZ")
        while True:
            if page:
                q["pageToken"] = page
            r = self.http("GET", API + "?" + urllib.parse.urlencode(q), token=token, timeout=30)
            items += r.get("items") or []
            tz = r.get("timeZone") or tz
            page = r.get("nextPageToken")
            if not page:
                nxt = r.get("nextSyncToken")
                break
        return items, nxt, tz

    def _sync(self):
        token = self._token()
        st = self._read()
        evs = st.setdefault("ev", {})          # 곁두리 id → {gid, c(마지막으로 맞춘 내용), dur}
        try:
            items, nxt, tz = self._list(token, st)
        except cloud.CloudError as e:
            if e.code != 410:
                raise
            st["sync"] = None                  # 받기 표가 너무 오래됨 → 처음부터 다시
            items, nxt, tz = self._list(token, st)
        tz = tz or st.get("tz") or DEFAULT_TZ
        changed = False

        # 1) 받기 → 이 PC 일정 파일
        with self.cloud.lock:
            flat = cloud.flat_events(scheduler.load_events())
            by_gid = {v["gid"]: k for k, v in evs.items() if v.get("gid")}
            for aid, c in flat.items():
                by_gid.setdefault(c.get("gid") or gid_for(aid), aid)
            for g in items:
                gid = g.get("id")
                if not gid or g.get("recurringEventId"):
                    continue                   # 반복 일정의 한 회차만 바꾼 것은 건너뜀
                aid = by_gid.get(gid) or app_id_for(gid)
                if g.get("status") == "cancelled":
                    if aid in flat:
                        flat.pop(aid)
                        changed = True
                    evs.pop(aid, None)
                    continue
                c, dur = from_google(g)
                if not c:
                    continue
                if gid != gid_for(aid):
                    c["gid"] = gid
                info = evs.get(aid)
                if info and info.get("c") == _key(c):
                    info["dur"] = dur          # 이미 맞춘 내용(내가 올린 것이 돌아옴 · 여기서 지운 것은 그대로)
                    continue
                evs[aid] = {"gid": gid, "c": _key(c), "dur": dur}
                if flat.get(aid) != c:
                    flat[aid] = c
                    changed = True
            if changed:
                scheduler.save_events(cloud.unflat_events(flat))
            # 2) 올릴 것 고르기
            ops = []
            for aid, c in flat.items():
                info = evs.get(aid)
                if info and info.get("c") == _key(c):
                    continue
                gid = (info or {}).get("gid") or c.get("gid") or gid_for(aid)
                full = to_google(c, tz, (info or {}).get("dur"))
                if info:
                    body = patch_body(json.loads(info["c"]), _norm(c), full)
                    ops.append(("patch", aid, gid, body, c))
                else:
                    ops.append(("insert", aid, gid, full, c))
            gone = [aid for aid in evs if aid not in flat]
            if len(gone) > MASS_DELETE and len(gone) * 2 > len(evs):
                for aid in gone:               # 이 PC 일정이 한꺼번에 사라짐(파일 문제 등) → 구글은 그대로 두고 다시 받음
                    evs.pop(aid, None)
                st["sync"] = None
                nxt = None
                gone = []
            ops += [("delete", aid, evs[aid].get("gid") or gid_for(aid), None, None) for aid in gone]

        # 3) 구글에 올리기
        adopt, drop = {}, set()
        for kind, aid, gid, body, c in ops:
            url = API + "/" + urllib.parse.quote(gid)
            try:
                if kind == "delete":
                    try:
                        self.http("DELETE", url, token=token)
                    except cloud.CloudError as e:
                        if e.code not in (404, 410):
                            raise
                    evs.pop(aid, None)
                    continue
                if kind == "patch":
                    if body:
                        try:
                            self.http("PATCH", url, body, token=token)
                        except cloud.CloudError as e:
                            if e.code not in (404, 410):
                                raise
                            drop.add(aid)      # 구글에서 지운 일정 → 여기서도 지움
                            evs.pop(aid, None)
                            continue
                    evs[aid] = dict(evs[aid], c=_key(c))
                    continue
                try:
                    self.http("POST", API, dict(body, id=gid), token=token)
                    evs[aid] = {"gid": gid, "c": _key(c), "dur": None}
                except cloud.CloudError as e:
                    if e.code != 409:
                        raise
                    g = self.http("GET", url, token=token)   # 이미 있음(다른 기기가 올림 · 구글에서 지움)
                    if g.get("status") == "cancelled":
                        drop.add(aid)
                        evs.pop(aid, None)
                        continue
                    c2, dur = from_google(g)
                    if c2:
                        if gid != gid_for(aid):
                            c2["gid"] = gid
                        adopt[aid] = c2
                        evs[aid] = {"gid": gid, "c": _key(c2), "dur": dur}
            except cloud.CloudError as e:
                if e.code == "offline" or e.code in (401, 403, 429) or (isinstance(e.code, int) and e.code >= 500):
                    st["ev"], st["tz"] = evs, tz
                    self._write(dict(self._read(), ev=evs, tz=tz))
                    raise
                # 이 일정만 구글이 안 받음(잘못된 내용 등) → 다음에 다시 시도하지 않게 맞춘 것으로 둠
                evs[aid] = {"gid": gid, "c": _key(c) if c else "", "dur": None, "err": str(e)[:120]}

        # 4) 구글 쪽이 이긴 것 반영
        if adopt or drop:
            with self.cloud.lock:
                flat = cloud.flat_events(scheduler.load_events())
                for aid in drop:
                    if flat.pop(aid, None) is not None:
                        changed = True
                for aid, c2 in adopt.items():
                    if flat.get(aid) != c2:
                        flat[aid] = c2
                        changed = True
                if changed:
                    scheduler.save_events(cloud.unflat_events(flat))
        cur = self._read()
        if cur.get("rt"):                      # 그사이 연결을 끊었으면 저장 안 함
            cur.update({"ev": evs, "tz": tz, "sync": nxt or st.get("sync")})
            self._write(cur)
        return changed
