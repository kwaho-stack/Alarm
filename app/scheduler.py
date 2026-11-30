#!/usr/bin/env python3
"""
초과근무 알람 스케줄러
======================

- 평일(월~금): 저녁 18~23시 중 켜 둔 시각의 지정 분(기본 05분)에 발화
- 주말(토·일): 프로그램이 켜져 있으면 주말용으로 정해 둔 시각(0~23시)에 발화
- 발화 = 윈도우 알림 '초과근무 기록 할 시간입니다!' + 지정 페이지 열기

PC 가 잠자기/꺼져 있다가 깨어난 경우를 위해 지정 시각 이후 GRACE_MIN 분
이내면 늦게라도 한 번 발화한다. 같은 시각은 하루 한 번만(재시작해도 유지).
"""

import datetime as _dt
import json
import os
import threading
import time

APP_DIR_NAME = "Overdrive"
DEFAULT_URL = "http://98.4.1.67:8001/sso/passni21/user/sso_redirect.jsp?app_id=nexin"
MESSAGE = "초과근무 기록 할 시간입니다!"
TITLE = "초과근무 알림"

WEEKDAY_HOURS = list(range(18, 24))   # 평일 선택 가능 시각: 18~23시
WEEKEND_HOURS = list(range(0, 24))    # 주말 선택 가능 시각: 0~23시
GRACE_MIN = 10                        # 지정 시각 이후 이 시간(분) 안이면 늦게라도 발화


def data_dir():
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_DATA_HOME") \
        or os.path.join(os.path.expanduser("~"), ".local", "share")
    d = os.path.join(base, APP_DIR_NAME)
    try:
        os.makedirs(d, exist_ok=True)
    except Exception:
        pass
    return d


def default_config():
    return {
        "url": DEFAULT_URL,
        "autostart": True,
        "weekday": {"enabled": True, "minute": 5, "hours": list(WEEKDAY_HOURS)},
        "weekend": {"enabled": True, "minute": 5, "hours": list(WEEKDAY_HOURS)},
    }


def _norm_mode(raw, allowed, fallback):
    raw = raw if isinstance(raw, dict) else {}
    try:
        minute = int(raw.get("minute", fallback["minute"]))
    except (TypeError, ValueError):
        minute = fallback["minute"]
    minute = max(0, min(59, minute))
    hours = raw.get("hours", fallback["hours"])
    if not isinstance(hours, (list, tuple)):
        hours = fallback["hours"]
    clean = set()
    for h in hours:
        try:
            h = int(h)
        except (TypeError, ValueError):
            continue
        if h in allowed:
            clean.add(h)
    return {"enabled": bool(raw.get("enabled", fallback["enabled"])),
            "minute": minute, "hours": sorted(clean)}


def normalize(cfg):
    """외부(JS·파일) 입력을 안전한 설정 dict 로 정규화."""
    d = default_config()
    cfg = cfg if isinstance(cfg, dict) else {}
    url = str(cfg.get("url") or "").strip()
    return {
        "url": url or d["url"],
        "autostart": bool(cfg.get("autostart", d["autostart"])),
        "weekday": _norm_mode(cfg.get("weekday"), set(WEEKDAY_HOURS), d["weekday"]),
        "weekend": _norm_mode(cfg.get("weekend"), set(WEEKEND_HOURS), d["weekend"]),
    }


def is_weekend(day):
    return day.weekday() >= 5


def mode_for(day):
    return "weekend" if is_weekend(day) else "weekday"


def slots_on(cfg, day):
    """해당 날짜에 발화할 시각(datetime) 목록."""
    m = cfg[mode_for(day)]
    if not m["enabled"]:
        return []
    base = _dt.datetime(day.year, day.month, day.day)
    return [base.replace(hour=h, minute=m["minute"]) for h in m["hours"]]


def slot_key(at):
    return at.strftime("%Y-%m-%d %H:%M")


def due_slot(cfg, now, fired):
    """지금 발화해야 할 시각(가장 최근 것 하나) 또는 None."""
    due = None
    # 자정 직후를 위해 어제 것도 확인(23:05 + 유예가 0시를 넘는 경우)
    for day in (now - _dt.timedelta(days=1), now):
        for at in slots_on(cfg, day):
            delta = (now - at).total_seconds()
            if 0 <= delta < GRACE_MIN * 60 and slot_key(at) not in fired:
                if due is None or at > due:
                    due = at
    return due


def next_slot(cfg, now):
    """다음 발화 예정 시각(datetime) 또는 None. 최대 8일 앞까지 탐색."""
    for i in range(8):
        day = now + _dt.timedelta(days=i)
        for at in slots_on(cfg, day):
            if at > now:
                return at
    return None


class Store:
    """설정(config.json)·발화 기록(state.json) 파일 저장소."""

    def __init__(self, directory=None):
        self.dir = directory or data_dir()
        self.lock = threading.Lock()
        self.config = normalize(self._read("config.json"))
        st = self._read("state.json") or {}
        self.fired = set(st.get("fired", [])) if isinstance(st, dict) else set()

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
                json.dump(data, f, ensure_ascii=False, indent=1)
            os.replace(tmp, path)
        except Exception:
            pass

    def get(self):
        with self.lock:
            return json.loads(json.dumps(self.config))

    def set(self, cfg):
        with self.lock:
            self.config = normalize(cfg)
            snap = json.loads(json.dumps(self.config))
        self._write("config.json", snap)
        return snap

    def mark_fired(self, key, now):
        with self.lock:
            self.fired.add(key)
            # 3일 지난 기록은 정리
            cutoff = (now - _dt.timedelta(days=3)).strftime("%Y-%m-%d")
            self.fired = {k for k in self.fired if k[:10] >= cutoff}
            data = {"fired": sorted(self.fired)}
        self._write("state.json", data)

    def fired_snapshot(self):
        with self.lock:
            return set(self.fired)


class Scheduler:
    """백그라운드 스레드. 지정 시각이 되면 on_fire(at, cfg) 호출."""

    def __init__(self, store, on_fire, interval=5.0):
        self.store = store
        self.on_fire = on_fire
        self.interval = interval
        self._thread = None

    def tick(self, now=None):
        now = now or _dt.datetime.now()
        cfg = self.store.get()
        at = due_slot(cfg, now, self.store.fired_snapshot())
        if at is None:
            return None
        self.store.mark_fired(slot_key(at), now)
        try:
            self.on_fire(at, cfg)
        except Exception:
            pass
        return at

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
