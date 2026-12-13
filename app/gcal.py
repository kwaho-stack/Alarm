#!/usr/bin/env python3
"""
구글 캘린더 일정 가져오기(한 번 복사하고 끝)
==========================================

계정 창의 '가져오기' → 기본 브라우저로 구글 허락 화면(데스크톱 앱 OAuth, PKCE)을 열고
http://127.0.0.1:임시포트/ 로 돌아온 코드로 잠깐 쓸 열쇠(access token)를 받아
구글 '기본 캘린더'의 일정(1년 전부터 앞으로)을 읽어 곁두리 일정으로 복사해 넣는다.
다 넣으면 열쇠는 바로 돌려줌(revoke) — 연결 정보는 남기지 않고, 그 뒤로 구글과 주고받는 것 없음.
가져온 일정은 보통 곁두리 일정(고치기·지우기 자유, 계정으로 다른 기기에도).

같은 일정이 두 번 생기지 않게
  곁두리 id 를 구글 일정 번호로부터 정하고(app_id_for: "g" + sha1 앞 16자 — 폰 · 웹도 같은 식)
  구글 번호를 일정의 gid 칸에 적어 둔다. 다시 가져올 때 이미 있는 gid · 이 기기에서 전에
  가져온 gid(gimport.json — 가져온 뒤 지운 일정이 되살아나지 않게)는 건너뜀.

반복
  매일 · 매주(요일) · 매월(같은 날) · 매년 반복은 곁두리 반복 일정 하나로.
  격주 · 횟수/끝날 있는 반복 · '둘째 화요일' 같은 것은 회차마다 따로(앞으로 1년까지).

표준 라이브러리만 사용.
"""

import base64
import datetime as _dt
import hashlib
import os
import secrets
import threading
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

SCOPE = "https://www.googleapis.com/auth/calendar.events"   # 구글 콘솔에 등록된 범위(읽기만 씀)
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
API = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
CONNECT_TIMEOUT = 300     # 초: 브라우저에서 허락 기다리는 최대 시간
PAST_DAYS = 365           # 이만큼 지난 일정부터
AHEAD_DAYS = 365          # 회차마다 따로 넣는 반복은 앞으로 이만큼까지
MAX_INSTANCES = 400       # 반복 하나에서 따로 넣는 회차 최대

DOW = ["SU", "MO", "TU", "WE", "TH", "FR", "SA"]   # 0=일요일(화면과 같음)
FROM_G_COLOR = {"2": "green", "3": "prism", "4": "pink", "5": "amber", "6": "amber", "7": "teal",
                "9": "blue", "10": "green", "11": "red"}
BEFORES = (0, 5, 10, 30, 60)
OLD_PREFIX = "gdk"        # 예전 양방향 연동 때 곁두리 일정을 구글에 올린 복사본 번호 머리 → 가져오지 않음


# ---------------------------------------------------------------- 번호
def app_id_for(gid):
    """구글 일정 번호 → 곁두리 id(늘 같은 값 → 여러 기기에서 가져와도 하나)."""
    return "g" + hashlib.sha1(gid.encode("utf-8")).hexdigest()[:16]


def _old_copy(gid):
    """예전 양방향 연동이 구글에 올린 곁두리 일정(번호 = gdk + base32hex(곁두리 id))인지."""
    if not gid.startswith(OLD_PREFIX):
        return False
    s = gid[len(OLD_PREFIX):].upper()
    try:
        t = base64.b32hexdecode(s + "=" * (-len(s) % 8)).decode("utf-8")
    except Exception:
        return False
    return 0 < len(t) <= 24 and t.isprintable()


# ---------------------------------------------------------------- 구글 → 곁두리
def _parse_dt(s):
    s = str(s)
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    d = _dt.datetime.fromisoformat(s)
    return d.astimezone() if d.tzinfo else d   # 이 PC 시간대로


def _js_dow(d):
    return (d.weekday() + 1) % 7


def parse_rrule(rec, base):
    """구글 반복 → (repeat, days, 그대로 옮길 수 있나). 반복 없으면 ("", [], True)."""
    rules = [str(x) for x in rec or [] if str(x).upper().startswith("RRULE:")]
    if not rules:
        return "", [], True
    if len(rules) > 1:
        return "", [], False
    p = dict(kv.split("=", 1) for kv in rules[0][6:].upper().split(";") if "=" in kv)
    f = p.pop("FREQ", "")
    p.pop("WKST", None)
    if p.pop("INTERVAL", "1") != "1" or "COUNT" in p or "UNTIL" in p:
        return "", [], False
    if f == "DAILY" and not p:
        return "weekly", list(range(7)), True
    if f == "WEEKLY" and set(p) <= {"BYDAY"}:
        days = [x.strip() for x in p.get("BYDAY", "").split(",") if x.strip()]
        if any(d not in DOW for d in days):
            return "", [], False
        return "weekly", sorted({DOW.index(d) for d in days}) or [_js_dow(base)], True
    if f == "MONTHLY" and (not p or p == {"BYMONTHDAY": str(base.day)}):
        return "monthly", [], True
    if f == "YEARLY" and (not p or p == {"BYMONTH": str(base.month)}
                          or p == {"BYMONTH": str(base.month), "BYMONTHDAY": str(base.day)}):
        return "yearly", [], True
    return "", [], False


def from_google(g):
    """구글 일정 → (곁두리 일정(canon, gid 없음), 반복을 그대로 옮길 수 있나). 못 바꾸면 (None, False)."""
    s, e = g.get("start") or {}, g.get("end") or {}
    etime = ""
    try:
        if s.get("date"):
            b = _dt.date.fromisoformat(s["date"])
            tm = ""
            ed = _dt.date.fromisoformat(e["date"]) - _dt.timedelta(days=1) if e.get("date") else b
        elif s.get("dateTime"):
            sd = _parse_dt(s["dateTime"])
            b, tm = sd.date(), sd.strftime("%H:%M")
            ee = _parse_dt(e["dateTime"]) if e.get("dateTime") else sd
            ed = (ee - _dt.timedelta(minutes=1)).date() if ee > sd else b   # 자정에 끝나면 그 전날까지
            if ee > sd:
                etime = "23:59" if ee.date() > ed else ee.strftime("%H:%M")
        else:
            return None, False
    except (ValueError, KeyError, TypeError):
        return None, False
    rep, days, ok = parse_rrule(g.get("recurrence"), b)
    rem = g.get("reminders") or {}
    pops = [o.get("minutes") for o in rem.get("overrides") or []
            if o.get("method") == "popup" and isinstance(o.get("minutes"), int)]
    alarm = bool(tm) and bool(pops) and not rem.get("useDefault")
    before = min(BEFORES, key=lambda x: abs(x - min(pops))) if alarm else 0
    ev = {"title": (g.get("summary") or "").strip() or "(제목 없음)",
          "color": FROM_G_COLOR.get(str(g.get("colorId") or ""), ""),
          "time": tm, "repeat": rep, "days": days,
          "end": ed.isoformat() if ed > b else "", "alarm": alarm, "before": before, "etime": etime}
    return cloud.canon_event(b.isoformat(), ev), ok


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
                head, sub = (("허락 완료!", "이 창을 닫고 곁두리 데스크로 돌아가세요. 일정을 가져오고 있어요.") if ok else
                             ("가져오지 못했어요", "곁두리 데스크에서 다시 시도해 주세요."))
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


# ---------------------------------------------------------------- 가져오기
class GImport:
    def __init__(self, cl, on_status=None, on_change=None):
        self.cloud = cl                                    # 일정 파일 잠금 · 계정 동기화 깨우기에 씀
        self.on_status = on_status or (lambda info: None)
        self.on_change = on_change or (lambda: None)       # 가져와서 이 PC 일정이 바뀜 → 화면 다시 그림
        self.http = cloud._http                            # 통신(테스트에서 가짜로 바꿔 끼움)
        self._srv = None
        self._status = {"state": "idle", "error": None, "n": 0}

    def info(self):
        return {"configured": bool(CLIENT_SECRET), "status": dict(self._status)}

    def _emit(self):
        try:
            self.on_status(self.info())
        except Exception:
            pass

    def _set(self, **kw):
        self._status = {"state": "idle", "error": None, "n": 0, **kw}
        self._emit()

    def forget_old_link(self):
        """예전 양방향 연동이 남긴 연결 키(gcal.json)가 있으면 구글에 돌려주고 지움."""
        st = self.cloud._read("gcal.json", None)
        if not st:
            return
        try:
            rt = cloud._unprotect(st["rt"]).decode("utf-8") if st.get("rt") else ""
            if rt:
                self.http("POST", REVOKE_URL, {"token": rt}, form=True, timeout=10)
        except Exception:
            pass
        self.cloud._remove("gcal.json")

    # ---- 브라우저에서 허락 → 가져오기
    def start(self, open_browser=True):
        if not CLIENT_SECRET:
            self._set(state="error", error="이 버전에는 구글 연동 키가 없어요")
            return self.info()
        if self._status.get("state") == "importing":
            return self.info()
        self.cancel()
        verifier = secrets.token_urlsafe(48)
        state = secrets.token_hex(16)
        box = {}

        def got(code, err=None):
            threading.Thread(target=self._close_srv, daemon=True).start()   # 답을 보낸 뒤 서버 닫기(상태는 그대로)
            if not code:
                self._set(state="error", error="허락하지 않았어요" if err == "access_denied" else "가져오지 못했어요")
                return False
            try:
                r = self.http("POST", TOKEN_URL, {"code": code, "client_id": CLIENT_ID, "client_secret": CLIENT_SECRET,
                                                  "redirect_uri": box["redirect"], "grant_type": "authorization_code",
                                                  "code_verifier": verifier}, form=True)
                if SCOPE not in str(r.get("scope") or "") or not r.get("access_token"):
                    raise cloud.CloudError("캘린더 권한에 체크하고 다시 해 주세요")
            except Exception as e:
                self._set(state="error", error=str(e))
                return False
            self._set(state="importing")
            threading.Thread(target=self.run, args=(r["access_token"],), name="gcal-import", daemon=True).start()
            return True

        srv = _CodeServer(state, got)
        self._srv = srv
        box["redirect"] = f"http://127.0.0.1:{srv.port}/"
        url = AUTH_URL + "?" + urllib.parse.urlencode({
            "client_id": CLIENT_ID, "redirect_uri": box["redirect"], "response_type": "code", "scope": SCOPE,
            "code_challenge": _b64url(hashlib.sha256(verifier.encode("ascii")).digest()),
            "code_challenge_method": "S256", "state": state, "prompt": "select_account"})
        self._status = {"state": "waiting", "error": None, "n": 0, "url": url}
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

    def _close_srv(self):
        srv, self._srv = self._srv, None
        if srv:
            srv.close()

    def cancel(self):
        self._close_srv()
        if self._status.get("state") == "waiting":
            self._set(state="idle")
        return self.info()

    def run(self, token):
        """열쇠로 가져와 넣고 열쇠는 돌려줌. 결과는 상태로 알림."""
        try:
            n = self.import_with(token)
            self._set(state="done", n=n)
        except cloud.CloudError as e:
            self._set(state="error", error="인터넷 연결을 확인해 주세요" if e.code == "offline" else str(e))
        except Exception as e:
            self._set(state="error", error=str(e))
        finally:
            try:
                self.http("POST", REVOKE_URL, {"token": token}, form=True, timeout=10)
            except Exception:
                pass
        return self.info()

    # ---- 읽기 · 넣기
    def _get_all(self, url, q, token):
        items, page = [], None
        while True:
            if page:
                q["pageToken"] = page
            r = self.http("GET", url + "?" + urllib.parse.urlencode(q), token=token, timeout=30)
            items += r.get("items") or []
            page = r.get("nextPageToken")
            if not page:
                return items

    def collect(self, token, now=None):
        """구글 기본 캘린더 → [(구글 번호, 곁두리 일정 canon)]."""
        now = now or _dt.datetime.now(_dt.timezone.utc)
        fmt = "%Y-%m-%dT%H:%M:%SZ"
        t_min = (now - _dt.timedelta(days=PAST_DAYS)).strftime(fmt)
        t_max = (now + _dt.timedelta(days=AHEAD_DAYS)).strftime(fmt)
        out = []
        for g in self._get_all(API, {"timeMin": t_min, "maxResults": "250", "singleEvents": "false"}, token):
            gid = g.get("id") or ""
            if not gid or g.get("status") == "cancelled" or g.get("recurringEventId") or _old_copy(gid):
                continue                           # 반복의 한 회차만 바꾼 것 · 예전 연동이 올린 복사본은 건너뜀
            c, ok = from_google(g)
            if not c:
                continue
            if ok:
                out.append((gid, c))
                continue
            # 곁두리 반복으로 못 옮김 → 회차마다 따로
            inst = self._get_all(API + "/" + urllib.parse.quote(gid) + "/instances",
                                 {"timeMin": t_min, "timeMax": t_max, "maxResults": "250"}, token)
            for i in inst[:MAX_INSTANCES]:
                if i.get("status") == "cancelled" or not i.get("id"):
                    continue
                ci, _ = from_google(dict(i, recurrence=None))
                if ci:
                    out.append((i["id"], ci))
        return out

    def import_with(self, token):
        """가져와서 이 PC 일정에 넣기 → 새로 넣은 개수."""
        found = self.collect(token)
        st = self.cloud._read("gimport.json", None) or {}
        done = set(st.get("done") or [])
        n = 0
        with self.cloud.lock:
            flat = cloud.flat_events(scheduler.load_events())
            have = {c.get("gid") for c in flat.values() if c.get("gid")}
            for gid, c in found:
                aid = app_id_for(gid)
                if gid in have or gid in done or aid in flat:
                    done.add(gid)
                    continue
                flat[aid] = dict(c, gid=gid)
                have.add(gid)
                done.add(gid)
                n += 1
            if n:
                scheduler.save_events(cloud.unflat_events(flat))
        self.cloud._write("gimport.json", {"done": sorted(done)})
        if n:
            self.cloud.rev += 1
            try:
                self.on_change()          # 화면 다시 그림
            except Exception:
                pass
            self.cloud.request_sync()     # 계정(다른 기기)에도 올림
        return n
