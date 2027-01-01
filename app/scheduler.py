#!/usr/bin/env python3
"""
초과근무 기록 알람 스케줄러
==========================

- 평일: 저녁 6시~다음 날 아침 8시(0~8시, 18~23시) 매 시각 지정 분에 알람
- 휴일(토·일·공휴일): 프로그램이 켜져 있으면 매 시각(0~23시) 지정 분에 알람
- 알람 = 윈도우 알림 '초과근무 기록 할 시간입니다!' + 초과근무 페이지 열기
- 사용자가 바꾸는 건 '작동 시간(분)'(기본 05분). '랜덤'을 켜면 매 시각 0~55분 중 한 번을 새로 뽑아 그 시간에 1회만 작동

PC 가 잠자기였다가 깨어나도 지정 시각 후 GRACE_MIN 분 안이면 한 번 울린다.
같은 시각은 한 번만(재시작해도 유지).
"""

import datetime as _dt
import hashlib
import json
import os
import random
import secrets
import threading
import time

APP_DIR_NAME = "OTAlarm"
URL = "http://98.4.1.67:8001/sso/passni21/user/sso_redirect.jsp?app_id=nexin"
MESSAGE = "초과근무 기록 할 시간입니다!"
TITLE = "초과근무 기록 알람"

WEEKDAY_HOURS = tuple(range(0, 9)) + tuple(range(18, 24))   # 평일: 0~8시, 18~23시(저녁 6시~아침 8시)
HOLIDAY_HOURS = tuple(range(0, 24))    # 휴일: 매 시각
DEFAULT_MINUTE = 5
RANDOM_LAST = 55                       # 랜덤: 0~55분
GRACE_MIN = 10

# 공무원은 노동절(근로자의 날)에 출근하므로 휴일로 보지 않는다.
_NOT_OFF = ("노동절", "근로자")

# 한국 공휴일 표 — 빌드 때 tools/gen_holidays.py 가 holidays 라이브러리로 미리 계산해 둔 것.
# (라이브러리를 exe 에 넣지 않아 용량 절약. 표 범위 밖이면 주말만 휴일로 판단)
_HOLIDAY_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kr_holidays.json")
_kr_table = None


def _load_table():
    global _kr_table
    if _kr_table is None:
        try:
            with open(_HOLIDAY_FILE, "r", encoding="utf-8") as f:
                _kr_table = dict(json.load(f).get("holidays", {}))
        except Exception:
            _kr_table = {}
    return _kr_table


def short_holiday(name):
    """화면용 짧은 이름: 기독탄신일→성탄절, 신정연휴→신정, 설날·추석 전날/다음날→설날·추석 연휴, ○○ 대체 휴일→대체공휴일."""
    out = []
    for part in (p.strip() for p in str(name).split(";")):
        if not part:
            continue
        if "대체 휴일" in part or "대체휴일" in part:
            part = "대체공휴일"
        elif part in ("설날 전날", "설날 다음날"):
            part = "설날 연휴"
        elif part in ("추석 전날", "추석 다음날"):
            part = "추석 연휴"
        elif part == "기독탄신일":
            part = "성탄절"
        elif part == "신정연휴":
            part = "신정"
        if part not in out:
            out.append(part)
    return "; ".join(out)


def holiday_name(day):
    """공휴일이면 (화면용 짧은) 이름, 아니면 None (주말 제외)."""
    name = _load_table().get(f"{day.year:04d}-{day.month:02d}-{day.day:02d}")
    if not name or any(k in name for k in _NOT_OFF):
        return None
    return short_holiday(name)


# 사용자가 '평일 전환/휴일 전환'으로 직접 바꾼 날 {"YYYY-MM-DD": 휴일 여부} — 그날만 적용
_OVERRIDE = {}


def day_key(day):
    return f"{day.year:04d}-{day.month:02d}-{day.day:02d}"


def day_info(day, raw=False):
    """{'holiday': bool, 'reason': '토요일'|'설날'|None}. raw=True 면 직접 바꾼 것을 무시한 원래 판단."""
    if not raw and day_key(day) in _OVERRIDE:
        return {"holiday": bool(_OVERRIDE[day_key(day)]), "reason": None, "manual": True}
    name = holiday_name(day)
    if name:
        return {"holiday": True, "reason": name}
    if day.weekday() >= 5:
        return {"holiday": True, "reason": "토요일" if day.weekday() == 5 else "일요일"}
    return {"holiday": False, "reason": None}


_EVENT_COLORS = ("", "green", "amber", "blue", "red", "pink", "teal", "prism", "super")   # super: 막대에 색이 흐르는 일정
_EVENT_REPEAT = ("", "weekly", "monthly", "yearly")
_EVENT_BEFORE = (0, 5, 10, 30, 60)
MAX_SPAN_DAYS = 366     # 기간 일정 최대 길이


def clean_events(data):
    """캘린더 일정 검증: {"YYYY-MM-DD"(시작일): [{id, title(40자), color, time("HH:MM"|""), repeat, alarm, before,
    end("YYYY-MM-DD"|"": 기간 일정의 끝날), days([0~6]: 매주 반복 요일, 0=일요일), gid(구글 일정 번호, 있을 때만), etime("HH:MM" 끝 시간, 있을 때만), memo(1000자, 있을 때만)}]}"""
    import re
    out = {}
    if not isinstance(data, dict):
        return out
    for day, evs in data.items():
        if not (isinstance(day, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", day)) or not isinstance(evs, list):
            continue
        try:
            start = _dt.date.fromisoformat(day)
        except ValueError:
            continue
        keep = []
        for ev in evs[:50]:
            if not isinstance(ev, dict):
                continue
            title = str(ev.get("title") or "").strip()[:40]
            if not title:
                continue
            color = ev.get("color") or ""
            tm = str(ev.get("time") or "")
            if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", tm):
                tm = ""
            rep = ev.get("repeat") or ""
            rep = rep if rep in _EVENT_REPEAT else ""
            try:
                before = int(ev.get("before") or 0)
            except (TypeError, ValueError):
                before = 0
            end = str(ev.get("end") or "")
            try:
                e = _dt.date.fromisoformat(end) if end else None
                if not e or e <= start or (e - start).days >= MAX_SPAN_DAYS:
                    end = ""
            except ValueError:
                end = ""
            days = []
            if rep == "weekly" and isinstance(ev.get("days"), list):
                days = sorted({int(d) for d in ev["days"] if isinstance(d, (int, float)) and 0 <= int(d) <= 6})
            keep.append({"id": str(ev.get("id") or "")[:24] or f"{day}-{len(keep)}",
                         "title": title, "color": color if color in _EVENT_COLORS else "",
                         "time": tm, "repeat": rep,
                         "alarm": bool(ev.get("alarm")) and bool(tm),          # 알림은 시간이 있을 때만
                         "before": before if before in _EVENT_BEFORE else 0,
                         "end": end, "days": days})
            gid = str(ev.get("gid") or "")
            if re.fullmatch(r"[A-Za-z0-9_@.\-]{1,200}", gid):
                keep[-1]["gid"] = gid      # 구글 캘린더에서 가져온 일정의 구글 번호(없으면 칸도 없음)
            et = str(ev.get("etime") or "")
            if tm and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", et) and (end or et > tm):
                keep[-1]["etime"] = et     # 끝 시간(끝날 = end, 없으면 시작일 · 하루짜리면 시작보다 늦게)
            memo = str(ev.get("memo") or "")[:1000]
            if memo.strip():
                keep[-1]["memo"] = memo    # 메모(여러 줄, 있을 때만)
        if keep:
            out[day] = keep
    return out


def clean_lunar(data):
    """음력 일정 검증: [{id, title(40자), color, lm(1~12), ld(1~30), yearly, ly(한 번만일 때 음력 해)}] 최대 200개."""
    out = []
    if not isinstance(data, list):
        return out
    for ev in data[:200]:
        if not isinstance(ev, dict):
            continue
        title = str(ev.get("title") or "").strip()[:40]
        try:
            lm, ld = int(ev.get("lm")), int(ev.get("ld"))
        except (TypeError, ValueError):
            continue
        if not title or not (1 <= lm <= 12 and 1 <= ld <= 30):
            continue
        color = ev.get("color") or ""
        item = {"id": str(ev.get("id") or "")[:24] or f"lunar-{len(out)}", "title": title,
                "color": color if color in _EVENT_COLORS else "", "lm": lm, "ld": ld,
                "yearly": bool(ev.get("yearly"))}
        if not item["yearly"]:
            try:
                ly = int(ev.get("ly"))
            except (TypeError, ValueError):
                continue
            if not 1900 <= ly <= 2200:
                continue
            item["ly"] = ly
        out.append(item)
    return out


def _js_dow(d):
    """요일 번호(0=일요일 … 6=토요일, 화면과 같은 방식)."""
    return (d.weekday() + 1) % 7


def _starts_on(b, ev, s):
    """반복 규칙상 s 날에 일정이 시작하는지(s >= 시작일 b)."""
    rep = ev.get("repeat") or ""
    if not rep:
        return s == b
    if rep == "weekly":
        days = ev.get("days") or [_js_dow(b)]
        return _js_dow(s) in days
    if rep == "monthly":
        return s.day == b.day
    if rep == "yearly":
        return (s.month, s.day) == (b.month, b.day)
    return False


def _span(b, ev):
    end = ev.get("end") or ""
    try:
        e = _dt.date.fromisoformat(end) if end else None
    except ValueError:
        e = None
    return min(MAX_SPAN_DAYS, (e - b).days + 1) if e and e > b else 1


def covers(base, ev, day):
    """그날(day: date)이 이 일정(시작일 base 'YYYY-MM-DD')에 걸리는지 — 기간·반복 포함."""
    try:
        b = _dt.date.fromisoformat(base)
    except ValueError:
        return False
    if day < b:
        return False
    for o in range(_span(b, ev)):
        s = day - _dt.timedelta(days=o)
        if s < b:
            break
        if _starts_on(b, ev, s):
            return True
    return False


def occurrences(events, day):
    """그날 보이는 일정(기간·반복 포함) [(원래 날짜 'YYYY-MM-DD', 일정)] — 시간순(하루 종일 먼저)."""
    if isinstance(day, _dt.datetime):
        day = day.date()
    key = day_key(day)
    out = []
    for base, evs in events.items():
        if base > key:
            continue
        for ev in evs:
            if covers(base, ev, day):
                out.append((base, ev))
    out.sort(key=lambda x: x[1].get("time") or "")
    return out


EVENT_GRACE_MIN = 3      # 알림 시각을 이만큼 지나도(절전·잠깐 꺼짐) 아직 알림


def due_events(events, now, fired):
    """지금 알려야 할 일정 [(알림 키, 원래 날짜, 일정, 일정 시각)]. fired: 이미 알린 키 집합."""
    out = []
    for base, ev in occurrences(events, now.date()):
        if not (ev.get("alarm") and ev.get("time")):
            continue
        hh, mm = map(int, ev["time"].split(":"))
        at = _dt.datetime.combine(now.date(), _dt.time(hh, mm))
        notify_at = at - _dt.timedelta(minutes=int(ev.get("before") or 0))
        k = f"{now.date().isoformat()}|{ev.get('id')}|{ev['time']}|{ev.get('before') or 0}"
        if k in fired:
            continue
        if notify_at <= now < notify_at + _dt.timedelta(minutes=EVENT_GRACE_MIN):
            out.append((k, base, ev, at))
    return out


def _events_path():
    return os.path.join(data_dir(), "events.json")


def _lunar_path():
    return os.path.join(data_dir(), "lunar.json")


def load_lunar():
    try:
        with open(_lunar_path(), "r", encoding="utf-8") as f:
            return clean_lunar(json.load(f))
    except Exception:
        return []


def save_lunar(data):
    path = _lunar_path()
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(clean_lunar(data), f, ensure_ascii=False)
        os.replace(tmp, path)
        return True
    except Exception:
        return False


def load_events():
    try:
        with open(_events_path(), "r", encoding="utf-8") as f:
            return clean_events(json.load(f))
    except Exception:
        return {}


def save_events(data):
    path = _events_path()
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(clean_events(data), f, ensure_ascii=False)
        os.replace(tmp, path)
        return True
    except Exception:
        return False


# ---------------------------------------------------------------- 메모장
MEMO_MAX = 500           # 메모 개수
MEMO_TITLE = 100         # 제목 글자 수
MEMO_BODY = 20000        # 본문 글자 수(Firestore 문서 하나에 넉넉히 들어감)


def _memos_path():
    return os.path.join(data_dir(), "memos.json")


def _int0(v):
    try:
        return max(0, int(v or 0))
    except (TypeError, ValueError):
        return 0


def clean_memos(data):
    """메모 검증: {items:[{id, title(100자), body(20000자), pin(고정한 때 ms, 0=안 함), at(고친 때 ms)}] 최대 500}.
    제목·본문이 다 비어 있으면 버림. 같은 id 는 처음 것만."""
    if not isinstance(data, dict):
        data = {}
    items, ids = [], set()
    for m in (data.get("items") or [])[:MEMO_MAX]:
        if not isinstance(m, dict):
            continue
        mid = str(m.get("id") or "")[:24]
        title = str(m.get("title") or "").replace("\r", "").replace("\n", " ")[:MEMO_TITLE]
        body = str(m.get("body") or "").replace("\r\n", "\n").replace("\r", "\n")[:MEMO_BODY]
        if not mid or mid in ids or not (title.strip() or body.strip()):
            continue
        ids.add(mid)
        items.append({"id": mid, "title": title, "body": body, "pin": _int0(m.get("pin")), "at": _int0(m.get("at"))})
    return {"items": items}


def load_memos():
    try:
        with open(_memos_path(), "r", encoding="utf-8") as f:
            return clean_memos(json.load(f))
    except Exception:
        return clean_memos({})


def save_memos(data):
    path = _memos_path()
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(clean_memos(data), f, ensure_ascii=False)
        os.replace(tmp, path)
        return True
    except Exception:
        return False


# ---------------------------------------------------------------- 할 일 목록
def _todos_path():
    return os.path.join(data_dir(), "todos.json")


def _day(v):
    """'YYYY-MM-DD' 이면 그대로, 아니면 ''."""
    v = str(v or "")
    try:
        _dt.date.fromisoformat(v)
        return v if len(v) == 10 else ""
    except ValueError:
        return ""


def clean_todos(data):
    """할 일 검증: {lists:[{id,name(20자),color}] 최대 30, items:[{id,list,title(80자),done,doneAt,star,pin,
    start,end(YYYY-MM-DD),cal,color,memo(1000자),subs:[{id,t(80자),done}] 최대 30,order}] 최대 2000,
    cur, view, by, hide(완료한 일 접음), fold(접은 목록)}. 목록이 하나도 없으면 '업무' 하나."""
    if not isinstance(data, dict):
        data = {}
    lists, ids = [], set()
    for li in (data.get("lists") or [])[:30]:
        if not isinstance(li, dict):
            continue
        lid = str(li.get("id") or "")[:24]
        name = str(li.get("name") or "").strip()[:20]
        if not lid or not name or lid in ids:
            continue
        color = li.get("color") or ""
        lists.append({"id": lid, "name": name, "color": color if color in _EVENT_COLORS else ""})
        ids.add(lid)
    if not lists:
        lists = [{"id": "work", "name": "업무", "color": ""}]
        ids = {"work"}
    items = []
    for it in (data.get("items") or [])[:2000]:
        if not isinstance(it, dict):
            continue
        title = str(it.get("title") or "").strip()[:80]
        iid = str(it.get("id") or "")[:24]
        if not title or not iid:
            continue
        lid = str(it.get("list") or "")
        start, end = _day(it.get("start")), _day(it.get("end"))
        if start and not end:
            end = start
        if end and not start:
            start = end
        if start > end:
            start, end = end, start
        color = it.get("color") or ""
        subs = []
        for sb in (it.get("subs") or [])[:30]:
            if isinstance(sb, dict) and str(sb.get("t") or "").strip():
                subs.append({"id": str(sb.get("id") or "")[:24] or f"s{len(subs)}",
                             "t": str(sb.get("t")).strip()[:80], "done": bool(sb.get("done"))})
        try:
            order = float(it.get("order") or 0)
        except (TypeError, ValueError):
            order = 0.0
        try:
            done_at = int(it.get("doneAt") or 0)
        except (TypeError, ValueError):
            done_at = 0
        try:
            pin = max(0, int(it.get("pin") or 0))   # 고정한 때(0 = 고정 안 함) — 먼저 고정한 게 맨 위
        except (TypeError, ValueError):
            pin = 0
        items.append({"id": iid, "list": lid if lid in ids else lists[0]["id"], "title": title,
                      "done": bool(it.get("done")), "doneAt": done_at, "star": bool(it.get("star")), "pin": pin,
                      "start": start, "end": end, "cal": bool(it.get("cal")) and bool(start),
                      "color": color if color in _EVENT_COLORS else "",
                      "memo": str(it.get("memo") or "")[:1000], "subs": subs, "order": order})
    cur = str(data.get("cur") or "")
    view = str(data.get("view") or "")   # 보고 있는 목록(all 전체)
    fold = data.get("fold") if isinstance(data.get("fold"), list) else []   # 접어 둔 목록
    by = "added" if data.get("by") == "added" else "date"   # 날짜별로 묶기 / 추가한 순
    return {"lists": lists, "items": items, "cur": cur if cur in ids else lists[0]["id"],
            "view": view if view in ids else "all", "by": by,
            "hide": bool(data.get("hide")), "fold": [x["id"] for x in lists if x["id"] in fold]}


def load_todos():
    try:
        with open(_todos_path(), "r", encoding="utf-8") as f:
            return clean_todos(json.load(f))
    except Exception:
        return clean_todos({})


def save_todos(data):
    path = _todos_path()
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(clean_todos(data), f, ensure_ascii=False)
        os.replace(tmp, path)
        return True
    except Exception:
        return False


def data_dir():
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_DATA_HOME") \
        or os.path.join(os.path.expanduser("~"), ".local", "share")
    d = os.path.join(base, APP_DIR_NAME)
    try:
        os.makedirs(d, exist_ok=True)
    except Exception:
        pass
    return d


def clamp_minute(v):
    try:
        v = int(v)
    except (TypeError, ValueError):
        return DEFAULT_MINUTE
    return max(0, min(59, v))


def slots_on(day, minute):
    """그날 작동할 시각들. minute: 분(숫자) 또는 랜덤이면 그 시간의 분을 돌려주는 함수(pick)."""
    hours = HOLIDAY_HOURS if day_info(day)["holiday"] else WEEKDAY_HOURS
    base = _dt.datetime(day.year, day.month, day.day)
    return [base.replace(hour=h, minute=minute(base.replace(hour=h)) if callable(minute) else minute) for h in hours]


def slot_key(at):
    return at.strftime("%Y-%m-%d %H:%M")


def hour_fired(at, fired):
    """그 시간(18시, 19시 …)에 이미 작동했는지."""
    return any(k[:13] == slot_key(at)[:13] for k in fired)


def due_slot(minute, now, fired):
    """지금 울려야 할 시각(가장 최근 것) 또는 None."""
    if callable(minute):
        # 랜덤: 앞뒤 시각이 몇 분 차이일 수 있어(18:55 · 19:00) 가장 최근 것 하나만 보고, 한 시간에 1회만
        past = [at for day in (now - _dt.timedelta(days=1), now) for at in slots_on(day, minute) if at <= now]
        at = max(past) if past else None
        if at is None or (now - at).total_seconds() >= GRACE_MIN * 60 or hour_fired(at, fired):
            return None
        return at
    due = None
    for day in (now - _dt.timedelta(days=1), now):
        for at in slots_on(day, minute):
            delta = (now - at).total_seconds()
            if 0 <= delta < GRACE_MIN * 60 and slot_key(at) not in fired:
                if due is None or at > due:
                    due = at
    return due


OT_HOURS_PER_DAY = 4


def is_2nd_or_4th_friday(day):
    """그 달의 둘째·넷째 금요일(8~14일, 22~28일에 오는 금요일)."""
    return day.weekday() == 4 and (8 <= day.day <= 14 or 22 <= day.day <= 28)


def ot_capacity(today):
    """오늘(포함)부터 월말까지 남은 날 − 둘째·넷째 금요일, × 4시간."""
    start = _dt.date(today.year, today.month, today.day)
    nxt = _dt.date(start.year + (start.month == 12), start.month % 12 + 1, 1)
    last = nxt - _dt.timedelta(days=1)
    days = (last - start).days + 1
    excluded = sum(1 for i in range(days) if is_2nd_or_4th_friday(start + _dt.timedelta(days=i)))
    usable = days - excluded
    return {"days": days, "excluded": excluded, "usable": usable,
            "hours": usable * OT_HOURS_PER_DAY, "month": start.month, "last_day": last.day}


def next_slot(minute, now, fired=()):
    for i in range(3):
        day = now + _dt.timedelta(days=i)
        for at in slots_on(day, minute):
            if at > now and not (callable(minute) and hour_fired(at, fired)):
                return at
    return None


class Store:
    """설정(config.json: 작동 시간(분)) · 발화 기록(state.json)."""

    def __init__(self, directory=None):
        self.dir = directory or data_dir()
        self.lock = threading.Lock()
        first = self._first_run()
        cfg = self._read("config.json")
        cfg = cfg if isinstance(cfg, dict) else {}
        self.minute = clamp_minute(cfg.get("minute", DEFAULT_MINUTE))
        # 자동 알람 켜짐/꺼짐: 처음 설치한 PC 는 꺼짐, 그다음부터는 저장된 대로.
        # 전부터 쓰던 PC 인데 저장된 값이 없으면(설정을 바꾼 적 없음) 쓰던 대로 켜짐
        self.enabled = bool(cfg.get("enabled", not first))
        # 랜덤: 시간마다의 분은 seed 로 정해져 껐다 켜도 같음. fix = 켠 그 시간만 따로 정한 분 [시간, 분]
        self.random = cfg.get("random") is True
        self.random_seed = str(cfg.get("random_seed") or "")
        fx = cfg.get("random_fix")
        self.random_fix = [str(fx[0]), clamp_minute(fx[1])] if isinstance(fx, list) and len(fx) == 2 else None
        if self.random and not self.random_seed:
            self.random_seed = secrets.token_hex(8)
        self.update_auto = bool(cfg.get("update_auto", True))   # 시작할 때 새 버전 확인
        # 직접 바꾼 평일/휴일 — 오늘 것만 살림(지난 날 것은 자동으로 버려짐)
        ov = cfg.get("day_override")
        today = day_key(_dt.date.today())
        self.day_override = {today: bool(ov[today])} if isinstance(ov, dict) and today in ov else {}
        _OVERRIDE.clear()
        _OVERRIDE.update(self.day_override)
        st = self._read("state.json")
        self.fired = set(st.get("fired", [])) if isinstance(st, dict) else set()
        if first:
            self._save_config()   # 꺼짐으로 적어 둠 — 다음에 켤 때 전부터 쓰던 PC 로 보지 않게

    def _first_run(self):
        """데이터 폴더에 저장된 것(*.json)이 하나도 없으면 처음 켠 것."""
        try:
            return not any(n.endswith(".json") for n in os.listdir(self.dir))
        except FileNotFoundError:
            return True
        except OSError:
            return False

    def _read(self, name):
        try:
            with open(os.path.join(self.dir, name), "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return None

    def _write(self, name, data):
        try:
            path = os.path.join(self.dir, name)
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
            os.replace(tmp, path)
        except Exception:
            pass

    def get_minute(self):
        with self.lock:
            return self.minute

    def set_minute(self, v):
        with self.lock:
            self.minute = clamp_minute(v)
            m = self.minute
        self._save_config()
        return m

    def pick(self, hour):
        """랜덤일 때 그 시간(datetime)의 분."""
        k = hour.strftime("%Y-%m-%d %H")
        fx = self.random_fix
        if fx and fx[0] == k:
            return fx[1]
        return int(hashlib.sha256(f"{self.random_seed}|{k}".encode()).hexdigest(), 16) % (RANDOM_LAST + 1)

    def timing(self):
        """작동할 분: 숫자, 랜덤이면 pick."""
        with self.lock:
            return self.pick if self.random else self.minute

    def get_random(self):
        with self.lock:
            return self.random

    def set_random(self, on, now=None):
        now = now or _dt.datetime.now()
        with self.lock:
            on = bool(on)
            if on and not self.random:
                self.random_seed = self.random_seed or secrets.token_hex(8)
                self.random_fix = None
                # 이번 시간에 뽑힌 분이 이미 지났으면 남은 분에서 다시 뽑음(이번 시간을 건너뛰지 않게)
                if self.pick(now) <= now.minute:
                    left = random.randint(now.minute + 1, RANDOM_LAST) if now.minute < RANDOM_LAST else self.minute
                    if left > now.minute:
                        self.random_fix = [now.strftime("%Y-%m-%d %H"), left]
            self.random = on
        self._save_config()
        return on

    def get_enabled(self):
        with self.lock:
            return self.enabled

    def set_enabled(self, on):
        with self.lock:
            self.enabled = bool(on)
            v = self.enabled
        self._save_config()
        return v

    def get_update_auto(self):
        with self.lock:
            return self.update_auto

    def set_update_auto(self, on):
        with self.lock:
            self.update_auto = bool(on)
            v = self.update_auto
        self._save_config()
        return v

    def toggle_day(self, day):
        """그날 평일↔휴일 전환. 원래 판단과 같아지면 직접 바꾼 기록을 지움. 바뀐 휴일 여부를 돌려줌."""
        k = day_key(day)
        new = not day_info(day)["holiday"]
        with self.lock:
            self.day_override = {} if new == day_info(day, raw=True)["holiday"] else {k: new}
            _OVERRIDE.clear()
            _OVERRIDE.update(self.day_override)
        self._save_config()
        return new

    def _save_config(self):
        with self.lock:
            data = {"minute": self.minute, "enabled": self.enabled, "update_auto": self.update_auto,
                    "day_override": dict(self.day_override),
                    "random": self.random, "random_seed": self.random_seed, "random_fix": self.random_fix}
        self._write("config.json", data)

    def mark_fired(self, key, now):
        with self.lock:
            self.fired.add(key)
            cutoff = (now - _dt.timedelta(days=3)).strftime("%Y-%m-%d")
            self.fired = {k for k in self.fired if k[:10] >= cutoff}
            data = {"fired": sorted(self.fired)}
        self._write("state.json", data)

    def last_fired(self):
        """기록된 마지막 작동 시각(datetime) 또는 None."""
        with self.lock:
            keys = sorted(self.fired)
        for k in reversed(keys):
            try:
                return _dt.datetime.strptime(k, "%Y-%m-%d %H:%M")
            except ValueError:
                continue
        return None

    def fired_snapshot(self):
        with self.lock:
            return set(self.fired)


class Scheduler:
    """백그라운드 스레드. 시각이 되면 on_fire(at) 호출."""

    def __init__(self, store, on_fire, interval=5.0):
        self.store = store
        self.on_fire = on_fire
        self.interval = interval
        self._thread = None

    def tick(self, now=None):
        now = now or _dt.datetime.now()
        if not self.store.get_enabled():
            return None
        at = due_slot(self.store.timing(), now, self.store.fired_snapshot())
        if at is None:
            return None
        self.store.mark_fired(slot_key(at), now)
        try:
            self.on_fire(at)
        except Exception:
            pass
        return at

    def set_enabled(self, on, now=None):
        """켜고 끄기. 다시 켤 때 이미 지난(유예 시간 안의) 알람이 뒤늦게 울리지 않도록 처리."""
        if on and not self.store.get_enabled():
            now = now or _dt.datetime.now()
            at = due_slot(self.store.timing(), now, self.store.fired_snapshot())
            if at is not None:
                self.store.mark_fired(slot_key(at), now)
        return self.store.set_enabled(on)

    def set_random(self, on, now=None):
        """랜덤 켜고 끄기. 끌 때 이번 시간에 이미 작동했으면 정해 둔 분이 뒤늦게 또 울리지 않게."""
        now = now or _dt.datetime.now()
        if not on and self.store.get_random():
            fired = self.store.fired_snapshot()
            at = due_slot(self.store.get_minute(), now, fired)
            if at is not None and hour_fired(at, fired):
                self.store.mark_fired(slot_key(at), now)
        return self.store.set_random(on, now)

    def start(self):
        if self._thread and self._thread.is_alive():
            return

        def _loop():
            while True:
                try:
                    self.tick()
                except Exception:
                    pass
                time.sleep(self.interval)

        self._thread = threading.Thread(target=_loop, daemon=True)
        self._thread.start()
