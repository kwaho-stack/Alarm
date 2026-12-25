#!/usr/bin/env python3
"""
이전 버전 막기(원격 차단)
========================

배포한 뒤에도 '몇 버전 이하는 그만 쓰게' 할 수 있도록, 프로그램이 서버의 설정 파일 하나를 확인한다.

- 설정 파일: GitHub 고정 릴리스 `policy` 의 policy.json (받는 데 비용 없음)
    {"win": {"min": "1.0.120", "ban": "1.0.110"},
     "mac": {"min": "", "ban": ""}, "android": {"min": "", "ban": ""},
     "msg": "관리자 문구(있을 때만 보임)"}
  · min: 이보다 낮은 버전은 '업데이트해야 쓸 수 있음'(업데이트 버튼 있음)
  · ban: 이 버전 이하는 영구 금지(사용도 업데이트도 안 됨). 한 번 걸리면 이 PC 에 기록함
         → 서버 설정을 되돌리거나 인터넷을 끊어도 그 버전은 다시 안 켜짐
- 확인: 켤 때 + 3시간마다
- 인터넷이 안 돼 확인을 못 하면: 마지막으로 확인한 뒤 4일째부터 위쪽에 알림, 7일이 지나면 막음
  (인터넷만 끊고 계속 쓰는 것을 막음). 마지막으로 받은 설정은 저장해 두고 그대로 적용.
- 개발 실행(묶은 exe/앱이 아님)에서는 확인하지 않는다.
"""

import json
import os
import ssl
import sys
import threading
import time
import urllib.request

import scheduler
import updater

REPO = updater.REPO
POLICY_URL = f"https://github.com/{REPO}/releases/download/policy/policy.json"
POLICY_API = f"https://api.github.com/repos/{REPO}/releases/tags/policy"   # 예비(위 주소가 막힌 곳)
CHECK_EVERY = 3 * 3600
WARN_DAYS = 4
GRACE_DAYS = 7
DAY = 86400

OK, WARN, UPDATE, BAN, STALE = "ok", "warn", "update", "ban", "stale"
BLOCKED = (UPDATE, BAN, STALE)


def platform_key():
    if sys.platform == "darwin":
        return "mac"
    return "win"


def _ver(v):
    return updater.parse_version(v)


def evaluate(pol, key, cur):
    """설정(pol) · 플랫폼 · 지금 버전 → (상태, 필요한 버전, 문구)."""
    pol = pol if isinstance(pol, dict) else {}
    p = pol.get(key) if isinstance(pol.get(key), dict) else {}
    msg = str(p.get("msg") or pol.get("msg") or "")[:200]
    c = _ver(cur)
    if not c:
        return OK, "", msg
    ban, mn = _ver(p.get("ban")), _ver(p.get("min"))
    if ban and c <= ban:
        return BAN, "", msg
    if mn and c < mn:
        return UPDATE, str(p.get("min")).lstrip("vV"), msg
    return OK, "", msg


def _open(url, timeout, accept):
    req = urllib.request.Request(url, headers={"User-Agent": updater.UA, "Accept": accept, "Cache-Control": "no-cache"})
    return urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context())


def fetch(timeout=15):
    """서버 설정 받기. 실패하면 예외."""
    try:
        with _open(POLICY_URL + "?t=" + str(int(time.time())), timeout, "application/json") as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception as first:  # noqa: BLE001
        try:
            with _open(POLICY_API, timeout, "application/vnd.github+json") as r:
                rel = json.loads(r.read().decode("utf-8"))
            a = next(x for x in rel.get("assets") or [] if x.get("name") == "policy.json")
            with _open(a["url"], timeout, "application/octet-stream") as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception:  # noqa: BLE001
            raise first


class Guard:
    """차단 상태를 들고 있고, 바뀌면 on_change(state) 를 부른다."""

    def __init__(self, on_change=None, directory=None, version=None, enabled=None, fetcher=None, clock=None):
        self.on_change = on_change
        self.dir = directory
        self.cur = version or updater.current_version()
        self.enabled = getattr(sys, "frozen", False) if enabled is None else enabled
        self.fetcher = fetcher or fetch
        self.clock = clock or time.time
        self.key = platform_key()
        self._lock = threading.Lock()
        self._thread = None
        st = self._read()
        if not st.get("first"):
            st["first"] = self.clock()
            self._write(st)
        self._st = st
        self.state = self._compute(checking=False)

    # ---- 파일
    def _path(self):
        return os.path.join(self.dir or scheduler.data_dir(), "policy.json")

    def _read(self):
        try:
            with open(self._path(), "r", encoding="utf-8") as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except Exception:
            return {}

    def _write(self, st):
        try:
            p = self._path()
            with open(p + ".tmp", "w", encoding="utf-8") as f:
                json.dump(st, f, ensure_ascii=False)
            os.replace(p + ".tmp", p)
        except Exception:
            pass

    # ---- 상태
    def _banned_here(self):
        b = _ver(self._st.get("banned"))
        c = _ver(self.cur)
        return bool(b and c and c <= b)

    def _compute(self, checking):
        base = {"current": self.cur, "need": "", "msg": "", "days_left": None}
        if not self.enabled:
            return dict(base, mode=OK)
        if self._banned_here():
            return dict(base, mode=BAN, msg=self._st.get("msg") or "")
        mode, need, msg = evaluate(self._st.get("policy"), self.key, self.cur)
        if mode != OK:
            return dict(base, mode=mode, need=need, msg=msg)
        last = max(float(self._st.get("ok_at") or 0), float(self._st.get("first") or 0))
        days = (self.clock() - last) / DAY
        if days > GRACE_DAYS:
            return dict(base, mode=STALE, msg=msg)
        if days >= WARN_DAYS:
            return dict(base, mode=WARN, msg=msg, days_left=max(1, int(GRACE_DAYS - days + 0.999)))
        return dict(base, mode=OK, msg=msg)

    def blocked(self):
        return self.state.get("mode") in BLOCKED

    def check(self):
        """서버 설정을 한 번 확인하고 상태를 돌려줌."""
        if not self.enabled:
            return self.state
        with self._lock:
            try:
                pol = self.fetcher()
                if not isinstance(pol, dict):
                    raise ValueError("형식이 아님")
                self._st.update(policy=pol, ok_at=self.clock())
                mode, _need, msg = evaluate(pol, self.key, self.cur)
                if mode == BAN:
                    self._st.update(banned=self.cur, msg=msg)   # 영구 기록 → 설정을 되돌려도 이 버전은 다시 안 켜짐
                    self._forget_activation()
                self._write(self._st)
            except Exception:  # noqa: BLE001
                pass
            old = self.state
            self.state = self._compute(checking=False)
        if self.state != old and self.on_change:
            try:
                self.on_change(dict(self.state))
            except Exception:
                pass
        return self.state

    def _forget_activation(self):
        """비밀번호를 묻던 예전 버전(v1.0.125 이하)의 인증 기록도 지워, 그 버전으로 되돌려 쓰지 못하게 함."""
        try:
            os.remove(os.path.join(self.dir or scheduler.data_dir(), "activation.json"))
        except Exception:
            pass

    def start(self):
        """켤 때 한 번 + 3시간마다(멈춘 상태여도 계속 확인 → 풀리면 바로 알 수 있게)."""
        if self._thread or not self.enabled:
            return
        def loop():
            while True:
                self.check()
                time.sleep(CHECK_EVERY)
        self._thread = threading.Thread(target=loop, name="policy", daemon=True)
        self._thread.start()
