"""
다이어리 — 날짜마다 한 장(마음 기록 + 일기)
================================================
저장: 이 PC 의 data_dir/diary.json. 내용이 민감해서 통째로 암호화해 둔다(Windows DPAPI — 다른 PC·다른 Windows 사용자는 못 풂.
      맥에는 DPAPI 가 없어 모양만 바꿔 둠).
      로그인하면 계정과 맞춘다(cloud.py 의 "diary" 모음, 문서 하나 = 하루).
파일 안 내용: {owner: 이 다이어리 주인 계정(uid, 로그인 전이면 ""), fresh: 파일이 없거나 깨져서 새로 만든 것(True 면 서버 것을 전부 다시 받음),
              days: {"YYYY-MM-DD": 하루치}, lock: 비밀번호(없으면 None)}
주인: 여러 사람이 쓰는 PC 에서 다른 계정으로 로그인하면, 앞사람 다이어리는 diary-<계정>.json 으로 치워 두고 새 계정에 올리지 않는다.
비밀번호: 숫자 네 자리. 화면을 잠그는 용도(서버에 올라간 내용을 암호화하지는 않음). 확인은 파이썬이 하고, 잠긴 동안에는 내용을 화면에 넘기지 않는다.
"""

import datetime as _dt
import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time

import scheduler

LINES = 6                    # 칭찬할 것 · 감사할 것 줄 수
TEXTS = {"w1": 60, "w2": 60, "sit": 1000, "emo": 1000, "body": 1000, "want": 1000, "fix": 1000, "worst": 1000,
         "pos": 200, "text": 20000}
ICONS = ("sun", "rain", "score", "good", "thanks", "sit", "emo", "body", "want", "worst", "real", "prob", "fix", "pos")   # ui/emoji.js 의 그림
ONE_LINE = ("w1", "w2", "pos")
LINE_MAX = 100
RELOCK = ("now", "5", "quit")  # 다시 잠그기: 나가면 바로 · 5분 뒤 · 프로그램 끌 때
LOCK_ID = "lock"             # 비밀번호도 같은 모음에 올려 다른 PC 에서도 잠기게
RELOCK_5 = 5 * 60           # 초
ROUNDS = 200000
TRIES, WAIT = 5, 30          # 5번 틀리면 30초 기다림

_io = threading.RLock()


def _path(name="diary.json"):
    return os.path.join(scheduler.data_dir(), name)


# ---------------------------------------------------------------- 검증
def _text(v, n, one=False):
    v = str(v or "").replace("\r\n", "\n").replace("\r", "\n")
    return (v.replace("\n", " ") if one else v)[:n]


def _pct(v):
    """0~100, 아직 안 정했으면 -1"""
    try:
        v = int(v)
    except (TypeError, ValueError):
        return -1
    return v if 0 <= v <= 100 else -1


def is_day(v):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(v or "")):
        return False
    try:
        _dt.date.fromisoformat(v)
        return True
    except ValueError:
        return False


def clean_day(d):
    """하루치 검증(늘 모든 칸이 있는 모양, real·done 은 있을 때만). 다 비어 있으면 None."""
    if not isinstance(d, dict):
        return None
    out = {k: _text(d.get(k), n, k in ONE_LINE) for k, n in TEXTS.items()}
    for k in ("good", "thanks"):
        v = d.get(k) if isinstance(d.get(k), (list, tuple)) else []
        out[k] = [_text(x, LINE_MAX, True) for x in list(v)[:LINES]]
        out[k] += [""] * (LINES - len(out[k]))
    out["score"], out["prob"] = _pct(d.get("score", -1)), _pct(d.get("prob", -1))
    used = any(out[k].strip() for k in TEXTS) or any(x.strip() for k in ("good", "thanks") for x in out[k]) \
        or out["score"] >= 0 or out["prob"] >= 0
    real = _text(d.get("real"), 1000)             # 현실적으로 보면(나중에 생긴 칸). 비면 두지 않음 → 예전 글을 전부 다시 올리지 않게
    if real.strip():
        out["real"], used = real, True
    if d.get("done") is True:                     # 마음 기록을 끝까지 씀(다음에 열면 한눈에 보기). 아닐 때는 칸을 두지 않음
        out["done"] = True
    return out if used else None


def clean_lock(v):
    if not isinstance(v, dict) or not re.fullmatch(r"[0-9a-f]{32}", str(v.get("salt") or "")) or \
            not re.fullmatch(r"[0-9a-f]{64}", str(v.get("hash") or "")):
        return None
    return {"salt": v["salt"], "hash": v["hash"], "relock": v.get("relock") if v.get("relock") in RELOCK else "5"}


def clean(raw):
    raw = raw if isinstance(raw, dict) else {}
    days = {}
    for k, v in (raw.get("days") if isinstance(raw.get("days"), dict) else {}).items():
        c = clean_day(v) if is_day(k) else None
        if c:
            days[k] = c
    return {"owner": str(raw.get("owner") or ""), "fresh": bool(raw.get("fresh")), "days": days, "lock": clean_lock(raw.get("lock"))}


# ---------------------------------------------------------------- 파일
def load():
    with _io:
        try:
            with open(_path(), "r", encoding="utf-8") as f:
                box = json.load(f)
        except FileNotFoundError:
            return clean({"fresh": True})
        except (OSError, PermissionError):
            raise                                 # 잠깐 못 읽음 → 빈 것으로 여기면 지워질 수 있으니 이번 일은 그만둠
        except ValueError:
            box = None
        try:
            import cloud
            return clean(json.loads(cloud._unprotect(box["box"]).decode("utf-8")))
        except Exception:
            # 깨졌거나 풀 수 없음(다른 PC 에서 옮겨 온 파일 등) → 버리지 않고 옆에 치워 두고 새로 시작
            try:
                os.replace(_path(), _path("diary.bad-%d.json" % int(time.time())))
            except OSError:
                pass
            return clean({"fresh": True})


def save(raw):
    import cloud
    with _io:
        p = _path()
        tmp = p + ".tmp"
        text = json.dumps(clean(raw), ensure_ascii=False).encode("utf-8")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"box": cloud._protect(text)}, f)
        os.replace(tmp, p)
        return True


def own(uid):
    """이 계정(uid)의 다이어리로 바꿈. 앞사람 것이면 치워 두고, 전에 치워 둔 내 것이 있으면 되돌림 → 바뀌었는지."""
    with _io:
        raw = load()
        if raw["owner"] == uid:
            return False
        if not raw["owner"]:                      # 로그인 전에 쓰던 것 → 이 계정 것으로(동기화하며 합쳐짐)
            save(dict(raw, owner=uid))
            return False
        side = lambda u: _path("diary-" + hashlib.sha256(u.encode()).hexdigest()[:16] + ".json")
        if os.path.exists(_path()):
            os.replace(_path(), side(raw["owner"]))
        if os.path.exists(side(uid)):
            os.replace(side(uid), _path())
        raw = load()
        save(dict(raw, owner=uid))
        return True


# ---------------------------------------------------------------- 동기화용 평평한 표(id → 내용)
def flat(raw):
    out = dict(raw["days"])
    if raw["lock"]:
        out[LOCK_ID] = raw["lock"]
    return out


def canon(f):
    return clean_lock(f) if f.get("salt") else clean_day(f)


def save_flat(fl):
    raw = load()
    raw["days"] = {k: v for k, v in fl.items() if k != LOCK_ID}
    raw["lock"] = fl.get(LOCK_ID)
    return save(raw)


def mark(c):
    """'서버와 맞춘 내용' 기록(sync.json)에는 다이어리 글을 그대로 두지 않고 지문만."""
    return "#" + hashlib.sha256(json.dumps(c, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- 비밀번호
def _hash(pin, salt):
    return hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), bytes.fromhex(salt), ROUNDS).hex()


def make_lock(pin, relock="5"):
    salt = secrets.token_hex(16)
    return clean_lock({"salt": salt, "hash": _hash(pin, salt), "relock": relock})


def good_pin(pin):
    return bool(re.fullmatch(r"[0-9]{4}", str(pin or "")))


class Diary:
    """화면이 부르는 것. 잠겨 있으면 내용을 주지도 받지도 않음."""

    def __init__(self, cloud):
        self.cloud = cloud
        self.owner = None            # 지금 열어 본 다이어리의 주인(계정이 바뀌면 다시 잠금)
        self.opened = False          # 비밀번호를 풀었음(또는 걸려 있지 않을 때 열었음)
        self.left = None             # 다이어리에서 나간 때(다시 잠그기 시간 재기)
        self.fails, self.until = 0, 0.0
        cloud.diary_open = self.is_open

    def is_open(self):
        return self.opened

    def _state(self, raw):
        if self.owner and raw["owner"] != self.owner:
            self.opened = False
        self.owner = raw["owner"]
        if not raw["lock"]:
            self.opened = True
        elif self.opened and self.left is not None:
            gone = time.time() - self.left
            if {"now": True, "5": not 0 <= gone < RELOCK_5, "quit": False}[raw["lock"]["relock"]]:
                self.opened = False
        st = {"locked": not self.opened, "pin": bool(raw["lock"]), "relock": raw["lock"]["relock"] if raw["lock"] else "5",
              "wait": max(0, int(self.until - time.time() + 0.999))}
        if self.opened:
            st["marks"] = sorted(raw["days"])
        return st

    def state(self):
        """다이어리로 들어옴."""
        with self.cloud.lock:
            st = self._state(load())
            self.left = None
            return st

    def leave(self):
        """다이어리에서 나감. 비밀번호가 없으면 '열어 둔 것'으로 남기지 않음(다른 PC 에서 걸면 다음엔 물어보게)."""
        with self.cloud.lock:
            if self.left is None:
                self.left = time.time()
            if not load()["lock"]:
                self.opened = False
            return True

    def day(self, day):
        """하루치(없으면 빈 것). 잠겨 있으면 None."""
        with self.cloud.lock:
            raw = load()
            if self._state(raw)["locked"] or not is_day(day):
                return None
            return raw["days"].get(day) or {}

    def write(self, day, patch):
        """고친 칸만 받아 하루치에 얹음(그사이 다른 PC 에서 고친 칸은 그대로) → 쓴 날 목록. 못 쓰면 None."""
        if not is_day(day) or not isinstance(patch, dict):
            return None
        with self.cloud.lock:
            raw = load()
            if self._state(raw)["locked"]:
                return None
            c = clean_day(dict(raw["days"].get(day) or {}, **patch))
            if c:
                raw["days"][day] = c
            else:
                raw["days"].pop(day, None)
            save(raw)
            marks = sorted(raw["days"])
        self.cloud.request_soft_sync()
        return marks

    # ---- 비밀번호
    def _check(self, lock, pin):
        if time.time() < self.until:
            return False
        if good_pin(pin) and hmac.compare_digest(_hash(str(pin), lock["salt"]), lock["hash"]):
            self.fails = 0
            return True
        self.fails += 1
        if self.fails >= TRIES:
            self.fails, self.until = 0, time.time() + WAIT
        return False

    def unlock(self, pin):
        with self.cloud.lock:
            raw = load()
            ok = not raw["lock"] or self._check(raw["lock"], pin)
            if ok:
                self.opened, self.left = True, None
            st = dict(self._state(raw), ok=ok)
        if ok and not raw["owner"]:
            self.cloud.request_sync()             # 로그인 전에 쓰던 잠긴 다이어리 → 이제 계정과 맞춤
        return st

    def lock(self):
        with self.cloud.lock:
            raw = load()
            if raw["lock"]:
                self.opened = False
            return self._state(raw)

    def set_pin(self, pin, relock="5", cur=None):
        """걸기 · 바꾸기(바꿀 때는 지금 비밀번호 cur 도)."""
        with self.cloud.lock:
            raw = load()
            if self._state(raw)["locked"] or not good_pin(pin) or (raw["lock"] and not self._check(raw["lock"], cur)):
                return dict(self._state(raw), ok=False)
            raw["lock"] = make_lock(str(pin), relock)
            save(raw)
            st = dict(self._state(raw), ok=True)
        self.cloud.request_soft_sync()
        return st

    def clear_pin(self, cur):
        with self.cloud.lock:
            raw = load()
            if self._state(raw)["locked"] or (raw["lock"] and not self._check(raw["lock"], cur)):
                return dict(self._state(raw), ok=False)
            raw["lock"] = None
            save(raw)
            st = dict(self._state(raw), ok=True)
        self.cloud.request_soft_sync()
        return st

    def set_relock(self, relock):
        with self.cloud.lock:
            raw = load()
            st = self._state(raw)
            if st["locked"] or not raw["lock"] or relock not in RELOCK:
                return st
            raw["lock"]["relock"] = relock
            save(raw)
            st = self._state(raw)
        self.cloud.request_soft_sync()
        return st

    def check_pin(self, pin):
        """바꾸기·없애기 첫 단계: 지금 비밀번호가 맞는지."""
        with self.cloud.lock:
            raw = load()
            ok = not raw["lock"] or self._check(raw["lock"], pin)
            return dict(self._state(raw), ok=ok)

    def forgot(self):
        """비밀번호를 잊음: 이 다이어리 주인 계정으로 구글 로그인을 다시 하면 비밀번호를 없앰."""
        acc = self.cloud.account()
        owner = load()["owner"]
        if not acc or not owner or acc["uid"] != owner:
            return {"ok": False, "why": "login" if owner else "none"}
        self.cloud.login_start(verify=self._verified)
        return {"ok": True}

    def _verified(self, uid):
        with self.cloud.lock:
            raw = load()
            if raw["owner"] != uid:
                return
            raw["lock"] = None
            save(raw)
            self.opened, self.left, self.fails, self.until = True, None, 0, 0.0
        self.cloud.request_soft_sync()
