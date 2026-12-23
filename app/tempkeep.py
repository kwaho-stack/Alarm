#!/usr/bin/env python3
"""임시 파일 보관함 — 웹·메일에서 '열기'로 연 문서를 고쳐 저장하면 사본을 따로 남겨 둠.

- 임시 폴더(%TEMP%, INetCache)와 직접 추가한 폴더의 변화를 윈도우가 알려 주면(ReadDirectoryChangesW)
  문서 파일만 골라, 저장이 끝난 뒤(0.8초 조용하면) 보관 폴더로 복사한다. 폴더를 계속 훑지 않음.
  문서를 붙잡은 채 저장하는 프로그램은 닫을 때에야 알림이 오므로, 최근에 연 문서 몇 개만 5초마다 크기·시각을 본다.
- 처음 나타난 문서는 '받은 그대로'라 기준으로만 기억하고, 그 뒤에 내용이 바뀌었을 때만 사본을 남긴다.
- 사본은 이 PC 에만(서버 안 씀) 원래 이름으로: 보관폴더\\2026-12-23\\보고서 (14시 32분).hwp
  읽기 전용으로 둬서, 사본을 열어 고친 것을 다시 임시로 저장하는 일이 없게 한다.
- 지우는 것은 목록(tempkeep.json)에 적힌 '우리가 만든 사본'뿐. 원본·다른 파일은 건드리지 않는다.
- 암호 걸린 문서·문서보안(DRM) 문서는 풀지 않고 그대로 복사한다."""

import hashlib
import json
import os
import re
import shutil
import stat
import sys
import threading
import time
import uuid

IS_WIN = sys.platform.startswith("win")
EXTS = {".hwp", ".hwpx", ".xls", ".xlsx", ".xlsm", ".xlsb", ".doc", ".docx", ".docm", ".ppt", ".pptx", ".pptm"}
DAYS = (7, 14, 30)
GBS = (1, 2, 5, 10)
MAX_VERS = 10           # 문서 하나에 남기는 저장본 수
SETTLE = 0.8            # 마지막 변화 뒤 이만큼 조용하면 저장이 끝난 것으로
GRACE = 8.0             # 처음 나타난 뒤 이 안의 변화는 아직 받는 중(또는 여는 중)으로
GONE = 3.0              # 지워진 지 이보다 지나 다시 생기면 새로 연 문서로(저장할 때 잠깐 지웠다 만드는 것과 구분)
SAME_DOC = 24 * 3600    # 프로그램을 다시 켠 뒤에도 이 안이면 같은 문서에 이어서
KNOWN_MAX = 5000
POLL = 5.0              # 최근에 연 문서는 이 간격으로 크기·시각만 확인(아래 poll 설명)
POLL_MAX = 40
POLL_AGE = 12 * 3600
CHUNK = 1 << 20
DAY_DIR = re.compile(r"^\d{4}-\d{2}-\d{2}$")
PART = re.compile(r"^\.[0-9a-f]{8}\.part$")
ZIP_DIR = re.compile(r"^(temp\d+_.*|7z[oes].*|rar\$.*|bnz\..*|_?aztmp.*|bandizip.*)$")


# ---------------------------------------------------------------- 도움 함수
def is_doc(path):
    n = os.path.basename(path)
    return not n.startswith(("~", ".")) and os.path.splitext(n)[1].lower() in EXTS


def _key(path):
    return os.path.normcase(_long(os.path.abspath(path)))


def _inside(path, folder):
    p, f = _key(path), _key(folder).rstrip("\\/")
    return p == f or p.startswith(f + os.sep)


def _long(path):
    """짧은 이름(C:\\Users\\HONGGI~1\\…) → 보통 이름. 아직 없는 파일이면 있는 윗폴더까지만."""
    if IS_WIN and "~" in path:
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(32768)
            if ctypes.windll.kernel32.GetLongPathNameW(ctypes.c_wchar_p(path), buf, 32768):
                return buf.value
        except Exception:
            return path
        up, name = os.path.split(path)
        if up and up != path:
            return os.path.join(_long(up), name)
    return path


def default_dir():
    return os.path.join(os.path.expanduser("~"), "곁두리 보관함")


def default_roots():
    """살펴볼 임시 폴더들(윈도우). 겹치는 것은 하나로."""
    if not IS_WIN:
        return []
    local = os.environ.get("LOCALAPPDATA") or ""
    cand = [os.environ.get("TEMP"), os.environ.get("TMP"),
            local and os.path.join(local, "Temp"),
            local and os.path.join(local, "Microsoft", "Windows", "INetCache"),
            local and os.path.join(local, "Microsoft", "Windows", "Temporary Internet Files")]
    return _merge_roots([_long(c) for c in cand if c])


def _merge_roots(paths):
    out = []
    for p in paths:
        p = os.path.abspath(p)
        if not os.path.isdir(p) or any(_inside(p, o) for o in out):
            continue
        out = [o for o in out if not _inside(o, p)] + [p]
    return out


def origin(path, extra=()):
    """어디서 연 문서인지 — 폴더 이름을 보고 짐작. 모르면 '임시 폴더'."""
    parts = [x.lower() for x in re.split(r"[\\/]+", os.path.dirname(path))]
    if any(p == "microsoftedgedownloads" for p in parts):
        return "Edge에서 연 문서"
    if "content.outlook" in parts or "olk" in parts:
        return "아웃룩에서 연 문서"
    if any(ZIP_DIR.match(p) for p in parts):
        return "압축 파일에서 연 문서"
    if any(p.startswith("mozilla_") for p in parts):
        return "파이어폭스에서 연 문서"
    if any(p.startswith("kakaotalk") for p in parts):
        return "카카오톡에서 연 문서"
    if "inetcache" in parts or "temporary internet files" in parts:
        return "웹에서 연 문서"
    if any(_inside(path, e) for e in extra):
        return "추가한 폴더의 문서"
    return "임시 폴더에서 연 문서"


def _open_shared(path):
    """다른 프로그램(한글·엑셀)이 저장·이름 바꾸기를 하는 것을 막지 않게 '모두 공유'로 읽기."""
    if not IS_WIN:
        return open(path, "rb")
    import ctypes
    import msvcrt
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.restype = wintypes.HANDLE
    k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                              wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    h = k.CreateFileW(path, 0x80000000, 0x7, None, 3, 0x08000000, None)   # 읽기, 읽기·쓰기·지우기 공유
    if not h or h == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    return os.fdopen(msvcrt.open_osfhandle(h, os.O_RDONLY | os.O_BINARY), "rb")


def _up(path, n):
    for _ in range(n):
        path = os.path.dirname(path)
    return path


def _sig(st):
    return (st.st_size, st.st_mtime_ns)


def _copy_mark(src, dst):
    """'인터넷에서 받은 파일' 표시도 함께 복사(문서 매크로 보호가 그대로 되게)."""
    if not IS_WIN:
        return
    try:
        with open(src + ":Zone.Identifier", "rb") as f:
            data = f.read(4096)
        with open(dst + ":Zone.Identifier", "wb") as f:
            f.write(data)
    except OSError:
        pass


def _remove(path):
    """사본 지우기. 지웠거나 이미 없으면 True, 열려 있어 못 지우면 False."""
    try:
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
    except OSError:
        pass
    try:
        os.remove(path)
    except FileNotFoundError:
        pass
    except OSError:
        return False
    d = os.path.dirname(path)
    if DAY_DIR.match(os.path.basename(d)):
        try:
            os.rmdir(d)              # 비었을 때만 지워짐
        except OSError:
            pass
    return True


class _ReadError(Exception):
    pass


class _Moved(Exception):
    pass


# ---------------------------------------------------------------- 보관함
class Keeper:
    def __init__(self, path, on_saved=None, on_error=None, roots=None, home=None, clock=time.time):
        self.path = path                      # 설정·목록 파일(tempkeep.json)
        self.on_saved = on_saved              # (문서 이름, 이 문서의 첫 사본인지)
        self.on_error = on_error              # (문서 이름)
        self._roots = roots                   # 시험용. None 이면 default_roots()
        self.clock = clock
        self.lock = threading.RLock()
        self.cfg = {"on": False, "dir": home or default_dir(), "days": 30, "gb": 2, "extra": [], "used": []}
        self.docs = []                        # [{id, name, src, from, vers:[{k, p, t, size, h}]}] — vers 는 새것부터
        self.trash = []                       # 열려 있어 못 지운 사본(나중에 다시 지움)
        self.err = ""
        self.known = {}                       # 살펴본 문서 → {sig, h, first, doc, seed}
        self.gone = {}
        self.pend = {}                        # 처리 기다리는 문서
        self.cv = threading.Condition()
        self.seeded = True
        self.began = 0.0
        self.watching = []
        self._gen = 0
        self._stops = []
        self._worker = None
        self._pruned = 0.0
        self._load()

    # ------------------------------------------------------------ 설정·목록 저장
    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            return
        if not isinstance(d, dict):
            return
        for k, v in (d.get("cfg") or {}).items():
            if k in self.cfg and isinstance(v, type(self.cfg[k])):
                self.cfg[k] = v
        self.docs = [x for x in d.get("docs") or [] if isinstance(x, dict) and x.get("vers")]
        self.trash = [x for x in d.get("trash") or [] if isinstance(x, str)]

    def _save(self):
        with self.lock:
            data = json.dumps({"v": 1, "cfg": self.cfg, "docs": self.docs, "trash": self.trash}, ensure_ascii=False)
            tmp = self.path + ".tmp"
            try:
                with open(tmp, "w", encoding="utf-8") as f:
                    f.write(data)
                os.replace(tmp, self.path)
            except OSError:
                pass

    # ------------------------------------------------------------ 켜기 · 끄기
    def start(self):
        """프로그램을 켤 때: 지난 사본 정리 + 켜 두었으면 살펴보기 시작."""
        if self.cfg["on"]:
            self._begin()
        elif self.docs or self.trash:
            threading.Thread(target=self.prune, daemon=True).start()

    def roots(self):
        base = default_roots() if self._roots is None else list(self._roots)
        return _merge_roots([_long(p) for p in base + self.cfg["extra"]])

    def _begin(self):
        self._end()
        with self.cv:
            self._gen += 1
            gen = self._gen
            self.pend.clear()
            self.known.clear()
            self.gone.clear()
            self.seeded = False
            self.began = self.clock()
        roots = self.roots()
        if IS_WIN:
            for r in roots:
                w = _Watch(r, self._feed, self._missed)
                if w.start():
                    self._stops.append(w)
            self.watching = [w.root for w in self._stops]
        else:
            self.watching = roots
        self.began = self.clock()                 # 이 뒤에 생긴 문서는 모두 알림으로 옴
        self._worker = threading.Thread(target=self._loop, args=(gen, roots), name="tempkeep", daemon=True)
        self._worker.start()

    def _end(self):
        for w in self._stops:
            w.stop()
        self._stops, self.watching = [], []
        with self.cv:
            self._gen += 1
            self.cv.notify_all()
        w, self._worker = self._worker, None
        if w and w is not threading.current_thread():
            w.join(5)

    def close(self):
        """프로그램을 끌 때: 방금 저장해 아직 못 옮긴 것까지 마저 보관."""
        running = self._worker is not None
        self._end()
        if running and self.seeded:
            for ev in list(self.pend.values()):
                try:
                    self._process(ev)
                except Exception:
                    pass

    # ------------------------------------------------------------ 변화 받기
    def _feed(self, items):
        for action, path in items:
            if is_doc(path):
                self.event(_long(path), action)

    def _missed(self, root):
        """한꺼번에 너무 많이 바뀌어 알림을 놓침 → 그 폴더의 문서만 한 번 견줘 봄."""
        for p, sig in self._walk([root]):
            kn = self.known.get(_key(p))
            if kn is None or kn["sig"] != sig:
                self.event(p, 3)

    def event(self, path, action=3):
        """action: 1 생김 · 2 지워짐 · 3 바뀜 · 4 옛 이름 · 5 새 이름"""
        if any(_inside(path, d) for d in self._homes()):
            return
        k, now = _key(path), self.clock()
        with self.cv:
            if action == 2:
                self.gone[k] = now
                if len(self.gone) > KNOWN_MAX:
                    self.gone.clear()
                return
            if action == 4:
                return
            g = self.gone.pop(k, None)
            if g is not None and now - g > GONE:
                self.known.pop(k, None)          # 지워졌다가 한참 뒤 다시 생김 = 새로 연 문서
            ev = self.pend.get(k)
            if ev is None:
                ev = self.pend[k] = {"path": path, "early": not self.seeded, "tries": 0}
            ev["last"], ev["due"] = now, now + SETTLE
            try:
                ev["sig"] = _sig(os.stat(path))
            except OSError:
                ev["sig"] = None
            self.cv.notify()

    def _homes(self):
        return [_long(d) for d in [self.cfg["dir"]] + self.cfg["used"]]

    def _walk(self, roots):
        """폴더 안의 문서들 → (경로, 크기·고친 시각)"""
        homes = {_key(d) for d in self._homes()}
        for r in roots:
            for base, dirs, files in os.walk(r):
                dirs[:] = [d for d in dirs if not d.lower().startswith("_mei") and _key(os.path.join(base, d)) not in homes]
                for n in files:
                    if is_doc(n):
                        p = os.path.join(base, n)
                        try:
                            yield p, _sig(os.stat(p))
                        except OSError:
                            continue

    def seed(self, roots=None):
        """이미 임시 폴더에 있던 문서들을 기준으로 기억(사본은 안 만듦)."""
        for p, sig in self._walk(self.roots() if roots is None else roots):
            if self.began and self._made(p) >= self.began - 0.05:
                continue                          # 훑는 사이 새로 생김: 받는 중일 수 있어 알림 쪽에 맡김
            self.known.setdefault(_key(p), {"p": p, "at": sig[1] / 1e9, "sig": sig, "h": None, "first": 0.0, "doc": None, "seed": True})
        self.seeded = True

    @staticmethod
    def _made(path):
        try:
            return os.stat(path).st_ctime         # 윈도우: 만든 시각
        except OSError:
            return 0.0

    def _loop(self, gen, roots):
        _background_io(True)
        try:
            self.seed(roots)
        except Exception:
            self.seeded = True
        _background_io(False)
        while gen == self._gen:
            if self.clock() - self._pruned > 6 * 3600:
                try:
                    self.prune()
                except Exception:
                    pass
            with self.cv:
                if gen != self._gen:
                    return
                now = self.clock()
                due = min((e["due"] for e in self.pend.values()), default=None)
                wait = 3600 if due is None else due - now
            if wait > 0:
                live = self.poll()
                with self.cv:
                    if gen != self._gen:
                        return
                    if not any(e["due"] <= self.clock() for e in self.pend.values()):
                        self.cv.wait(max(0.05, min(wait, POLL if live else 3600, SETTLE if self.pend else 3600)))
                continue
            self.tick()

    def poll(self):
        """최근에 연 문서가 붙잡힌 채 저장됐는지 크기·시각만 확인 → 아직 있는 문서 수.
        윈도우는 파일을 연 프로그램이 놓아 줄 때까지 '바뀜' 알림을 미루기도 함."""
        now = self.clock()
        live = sorted((kn for kn in list(self.known.values()) if now - kn["at"] < POLL_AGE), key=lambda x: -x["at"])[:POLL_MAX]
        n = 0
        for kn in live:
            try:
                sig = _sig(os.stat(kn["p"]))
            except OSError:
                continue
            n += 1
            if sig != kn["sig"] and sig[0] and _key(kn["p"]) not in self.pend:
                self.event(kn["p"], 3)
        return n

    def tick(self):
        """때가 된 문서들을 처리."""
        now = self.clock()
        with self.cv:
            ready = [k for k, e in self.pend.items() if e["due"] <= now]
            evs = [(k, self.pend.pop(k)) for k in ready]
        for k, ev in evs:
            try:
                again = self._process(ev)
            except Exception:
                again = False
            if again:                             # 아직 잠겨 있음(저장 중·독점으로 엶) → 조금 뒤 다시
                ev["tries"] += 1
                if ev["tries"] > 5000:
                    continue
                ev["due"] = self.clock() + (30 if again == "slow" else SETTLE if again == "soon" else 2 if ev["tries"] < 300 else 15)
                with self.cv:
                    self.pend.setdefault(k, ev)

    # ------------------------------------------------------------ 문서 하나 처리
    def _process(self, ev):
        """True·"slow" = 지금은 못 함(다시 해 보기)"""
        path, key = ev["path"], _key(ev["path"])
        try:
            st = os.stat(path)
        except OSError:
            return False
        if not stat.S_ISREG(st.st_mode):
            return False
        sig = _sig(st)
        kn = self.known.get(key)
        if kn is None:
            # 켜자마자 훑는 사이 저장된 '원래 있던 문서'면 기준이 아니라 저장으로 봄
            old = ev["early"] and st.st_ctime < self.began - 5
            if len(self.known) >= KNOWN_MAX:
                for x in list(self.known)[:KNOWN_MAX // 5]:
                    self.known.pop(x, None)
            kn = self.known[key] = {"p": path, "at": ev["last"], "sig": None, "h": None, "first": 0.0 if old else ev["last"], "doc": None, "seed": old}
        kn["at"] = max(kn["at"], ev["last"])
        if not st.st_size or kn["sig"] == sig:
            return False
        if ev.get("sig") not in (None, sig):      # 기다리는 사이 또 바뀜 = 아직 쓰는 중
            ev["sig"] = sig
            return "soon"
        fresh = not kn["seed"] and (kn["sig"] is None or (kn["doc"] is None and ev["last"] - kn["first"] < GRACE))
        if fresh:                                 # 받은 그대로 = 기준
            kn["sig"] = sig
            try:
                kn["h"] = self._read(path, None)
            except (_ReadError, _Moved):
                kn["h"] = None
            return False
        return self._keep(path, key, kn, sig)

    def _read(self, src, out):
        """끝까지 읽어 지문(해시)을 냄. out 이 있으면 거기에 쓰기. 읽는 사이 바뀌면 _Moved."""
        h = hashlib.blake2b(digest_size=16)
        try:
            before = _sig(os.stat(src))
            f = _open_shared(src)
        except OSError as e:
            raise _ReadError from e
        with f:
            while True:
                try:
                    b = f.read(CHUNK)
                except OSError as e:
                    raise _ReadError from e
                if not b:
                    break
                h.update(b)
                if out is not None:
                    out.write(b)
        try:
            if _sig(os.stat(src)) != before:
                raise _Moved
        except OSError as e:
            raise _ReadError from e
        return h.hexdigest()

    def _doc_for(self, key, kn, now):
        for d in self.docs:
            if kn["doc"] == d["id"]:
                return d
            if kn["doc"] is None and kn["seed"] and _key(d["src"]) == key and now - d["vers"][0]["t"] < SAME_DOC:
                return d
        return None

    def _keep(self, path, key, kn, sig):
        now = self.clock()
        name = os.path.basename(path)
        home = self.cfg["dir"]
        part = os.path.join(home, ".%s.part" % uuid.uuid4().hex[:8])
        try:
            os.makedirs(home, exist_ok=True)
            with open(part, "wb") as out:
                h = self._read(path, out)
        except (_ReadError, _Moved):
            _remove(part)
            return True
        except OSError:                           # 보관 폴더에 못 씀(꽉 참·없어진 드라이브)
            _remove(part)
            return self._fail(name, "보관 폴더에 저장하지 못했어요")
        with self.lock:
            doc = self._doc_for(key, kn, now)
            if h == kn["h"] or (doc and any(v["h"] == h for v in doc["vers"])):
                _remove(part)                     # 내용은 그대로(시각만 바뀜·같은 문서를 다시 엶)
                kn["sig"] = sig
                return False
            lt = time.localtime(now)
            day = os.path.join(home, time.strftime("%Y-%m-%d", lt))
            stem, ext = os.path.splitext(name)
            stem = stem[:120]
            try:
                os.makedirs(day, exist_ok=True)
                tag = f"{lt.tm_hour:02d}시 {lt.tm_min:02d}분"
                for i in range(100):
                    t = tag if i == 0 else f"{tag} {lt.tm_sec:02d}초" + ("" if i == 1 else f" {i}")
                    dst = os.path.join(day, f"{stem} ({t}){ext}")
                    if not os.path.exists(dst):
                        break
                os.rename(part, dst)
            except OSError:
                _remove(part)
                return self._fail(name, "보관 폴더에 저장하지 못했어요")
            _copy_mark(path, dst)
            try:
                os.chmod(dst, stat.S_IREAD)
            except OSError:
                pass
            first = doc is None
            if first:
                doc = {"id": uuid.uuid4().hex[:12], "name": name, "src": path,
                       "from": origin(path, self.cfg["extra"]), "vers": []}
            else:
                self.docs.remove(doc)
            doc["vers"].insert(0, {"k": uuid.uuid4().hex[:8], "p": dst, "t": now, "size": sig[0], "h": h})
            self.docs.insert(0, doc)
            kn["sig"], kn["doc"] = sig, doc["id"]
            self.err = ""
            self._trim(doc)
            self._save()
        if self.on_saved:
            self.on_saved(name, first)
        return False

    def _fail(self, name, why):
        """보관 폴더 문제: 화면에 알리고 30초마다 다시 해 봄. 알림은 문제가 생긴 첫 번만."""
        tell = not self.err
        self.err = why
        if tell and self.on_error:
            self.on_error(name)
        return "slow"

    # ------------------------------------------------------------ 정리
    def _drop(self, vers):
        for v in vers:
            if not _remove(v["p"]):
                self.trash.append(v["p"])

    def _trim(self, new=None):
        """저장본 10개 · 최대 용량 맞추기(방금 남긴 것은 지우지 않음)."""
        if new is not None:
            self._drop(new["vers"][MAX_VERS:])
            del new["vers"][MAX_VERS:]
        cap = self.cfg["gb"] << 30
        total = sum(v["size"] for d in self.docs for v in d["vers"])
        if total <= cap:
            return
        newest = max((v["t"] for d in self.docs for v in d["vers"]), default=0)
        for t, d, v in sorted(((v["t"], d, v) for d in self.docs for v in d["vers"]), key=lambda x: x[0]):
            if total <= cap or t == newest:
                break
            self._drop([v])
            d["vers"].remove(v)
            total -= v["size"]
        self.docs = [d for d in self.docs if d["vers"]]

    def prune(self):
        """기간이 지난 문서 지우기 + 사용자가 폴더에서 직접 지운 사본은 목록에서 빼기."""
        with self.lock:
            now = self._pruned = self.clock()
            limit = self.cfg["days"] * 86400
            keep = []
            for d in self.docs:
                if now - d["vers"][0]["t"] >= limit:
                    self._drop(d["vers"])
                    continue
                # 보관 폴더가 있던 드라이브가 안 보이면(외장 디스크를 뺌) 지워진 것으로 보지 않음
                d["vers"] = [v for v in d["vers"] if os.path.exists(v["p"]) or not os.path.isdir(_up(v["p"], 3))]
                if d["vers"]:
                    keep.append(d)
            self.docs = keep
            self._trim()
            again, self.trash = self.trash, []
            self.trash = [p for p in again if not _remove(p)]
            self._save()
        try:                                      # 복사하다 갑자기 꺼져 남은 조각
            for n in os.listdir(self.cfg["dir"]):
                p = os.path.join(self.cfg["dir"], n)
                if PART.match(n) and now - os.path.getmtime(p) > 3600:
                    _remove(p)
        except OSError:
            pass

    # ------------------------------------------------------------ 화면에서 부르는 것
    def state(self):
        with self.lock:
            if self.docs or self.trash:
                self.prune()
            now = self.clock()
            limit = self.cfg["days"] * 86400
            docs = [{"id": d["id"], "name": d["name"], "from": d["from"],
                     "left": max(1, int(-(-(d["vers"][0]["t"] + limit - now) // 86400))),
                     "vers": [{"k": v["k"], "t": v["t"], "size": v["size"]} for v in d["vers"]]} for d in self.docs]
            return {"on": self.cfg["on"], "dir": self.cfg["dir"], "days": self.cfg["days"], "gb": self.cfg["gb"],
                    "extra": list(self.cfg["extra"]), "watching": bool(self.watching), "err": self.err,
                    "bytes": sum(v["size"] for d in self.docs for v in d["vers"]), "docs": docs}

    def set(self, on=None, days=None, gb=None, dir=None, add=None, remove=None):  # noqa: A002
        """설정 바꾸기 → 오류 문구(없으면 빈 글자)."""
        restart = False
        with self.lock:
            c = self.cfg
            if days in DAYS:
                c["days"] = days
            if gb in GBS:
                c["gb"] = gb
            if dir:
                dir = os.path.abspath(dir)
                if any(_inside(r, dir) or _inside(dir, r) for r in self.roots()):
                    return "살펴보는 임시 폴더와 겹치는 폴더는 고를 수 없어요"
                if not self._writable(dir):
                    return "그 폴더에는 저장할 수 없어요. 다른 폴더를 골라 주세요"
                if c["dir"] not in c["used"]:
                    c["used"] = (c["used"] + [c["dir"]])[-20:]
                c["dir"], self.err = dir, ""
            if add:
                add = os.path.abspath(add)
                if os.path.dirname(add) == add:
                    return "드라이브 전체는 넣을 수 없어요. 폴더를 골라 주세요"
                if _inside(c["dir"], add) or _inside(add, c["dir"]):
                    return "보관 폴더와 겹치는 폴더는 넣을 수 없어요"
                if not any(_inside(add, r) for r in self.roots()):
                    c["extra"].append(add)
                    restart = True
            if remove in c["extra"]:
                c["extra"].remove(remove)
                restart = True
            if on is not None and bool(on) != c["on"]:
                if on and not self._writable(c["dir"]):
                    return "보관 폴더를 만들 수 없어요. 다른 폴더를 골라 주세요"
                c["on"] = bool(on)
                restart = True
            self._save()
        if restart:
            if self.cfg["on"]:
                self._begin()
            else:
                self._end()
        if days or gb:
            self.prune()
        return ""

    @staticmethod
    def _writable(d):
        try:
            os.makedirs(d, exist_ok=True)
            p = os.path.join(d, ".%s.part" % uuid.uuid4().hex[:8])
            with open(p, "wb"):
                pass
            os.remove(p)
            return True
        except OSError:
            return False

    def find(self, doc_id, ver=None):
        """→ (문서 이름, 사본 경로) 또는 None. ver 를 안 주면 마지막 저장본."""
        with self.lock:
            for d in self.docs:
                if d["id"] == doc_id:
                    for v in d["vers"]:
                        if ver is None or v["k"] == ver:
                            return (d["name"], v["p"]) if os.path.exists(v["p"]) else None
        return None

    def export(self, doc_id, ver, dst):
        """다른 곳에 저장: 보통 파일(읽기 전용 아님)로 복사."""
        got = self.find(doc_id, ver)
        if not got or not dst or _key(dst) == _key(got[1]):
            return False
        try:
            if os.path.exists(dst):
                os.chmod(dst, stat.S_IWRITE | stat.S_IREAD)
            shutil.copyfile(got[1], dst)
            _copy_mark(got[1], dst)
            return True
        except OSError:
            return False

    def delete(self, doc_id=None):
        """문서 하나(또는 전부)의 사본 지우기."""
        with self.lock:
            hit = [d for d in self.docs if doc_id is None or d["id"] == doc_id]
            for d in hit:
                self._drop(d["vers"])
            self.docs = [d for d in self.docs if d not in hit]
            ids = {d["id"] for d in hit}
            for kn in self.known.values():
                if kn["doc"] in ids:
                    kn["doc"], kn["seed"] = None, True    # 다음에 저장하면 새 문서로 다시 보관
            self._save()
        return bool(hit)


def _background_io(on):
    if not IS_WIN:
        return
    try:
        import ctypes
        k = ctypes.windll.kernel32
        k.GetCurrentThread.restype = ctypes.c_void_p
        k.SetThreadPriority(ctypes.c_void_p(k.GetCurrentThread()), 0x00010000 if on else 0x00020000)
    except Exception:
        pass


# ---------------------------------------------------------------- 윈도우 폴더 변화 받기
def _changes(root, raw):
    """FILE_NOTIFY_INFORMATION 덩어리 → [(무엇, 경로)]"""
    out, off = [], 0
    while True:
        nxt, action, ln = (int.from_bytes(raw[off + i:off + i + 4], "little") for i in (0, 4, 8))
        out.append((action, os.path.join(root, raw[off + 12:off + 12 + ln].decode("utf-16-le", "surrogatepass"))))
        if not nxt:
            return out
        off += nxt


class _Watch:
    """폴더 하나(아래 폴더 포함)의 변화를 기다리는 스레드. stop() 하면 바로 끝남."""

    def __init__(self, root, feed, missed):
        self.root, self.feed, self.missed = root, feed, missed
        self.h = None

    def start(self):
        import ctypes
        from ctypes import wintypes
        k = self.k = ctypes.WinDLL("kernel32", use_last_error=True)
        H, D, P = wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p
        k.CreateFileW.restype = H
        k.CreateFileW.argtypes = [wintypes.LPCWSTR, D, D, P, D, D, H]
        k.CreateEventW.restype = H
        k.CreateEventW.argtypes = [P, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
        k.ReadDirectoryChangesW.argtypes = [H, P, D, wintypes.BOOL, D, P, P, P]
        k.WaitForMultipleObjects.argtypes = [D, ctypes.POINTER(H), wintypes.BOOL, D]
        k.WaitForMultipleObjects.restype = D
        k.GetOverlappedResult.argtypes = [H, P, ctypes.POINTER(D), wintypes.BOOL]
        k.CancelIoEx.argtypes = [H, P]
        k.SetEvent.argtypes = k.ResetEvent.argtypes = k.CloseHandle.argtypes = [H]
        h = k.CreateFileW(self.root, 0x0001, 0x7, None, 3, 0x02000000 | 0x40000000, None)   # 폴더 열기 + 겹쳐 기다리기
        if not h or h == H(-1).value:
            return False
        self.h = h
        self.ev_io, self.ev_stop = k.CreateEventW(None, True, False, None), k.CreateEventW(None, True, False, None)
        self.ready = threading.Event()
        self.thread = threading.Thread(target=self._run, name="tempkeep-watch", daemon=True)
        self.thread.start()
        self.ready.wait(3)
        return True

    def stop(self):
        if self.h:
            self.k.SetEvent(self.ev_stop)
            self.thread.join(3)

    def _run(self):
        import ctypes
        from ctypes import wintypes

        class Overlapped(ctypes.Structure):
            _fields_ = [("Internal", ctypes.c_void_p), ("InternalHigh", ctypes.c_void_p),
                        ("Offset", wintypes.DWORD), ("OffsetHigh", wintypes.DWORD), ("hEvent", wintypes.HANDLE)]
        k, size = self.k, 64 * 1024
        buf = ctypes.create_string_buffer(size)
        got = wintypes.DWORD()
        evs = (wintypes.HANDLE * 2)(self.ev_stop, self.ev_io)
        try:
            while True:
                ov = Overlapped()
                ov.hEvent = self.ev_io
                k.ResetEvent(self.ev_io)
                if not k.ReadDirectoryChangesW(self.h, buf, size, True, 0x1 | 0x8 | 0x10, None, ctypes.byref(ov), None):
                    return                                  # 폴더가 없어짐 등
                self.ready.set()
                if k.WaitForMultipleObjects(2, evs, False, 0xFFFFFFFF) != 1:      # 그만
                    k.CancelIoEx(self.h, ctypes.byref(ov))
                    k.GetOverlappedResult(self.h, ctypes.byref(ov), ctypes.byref(got), True)
                    return
                if not k.GetOverlappedResult(self.h, ctypes.byref(ov), ctypes.byref(got), False):
                    return
                n = got.value
                raw = ctypes.string_at(buf, n) if n else b""
                try:
                    if n:
                        self.feed(_changes(self.root, raw))
                    else:
                        self.missed(self.root)
                except Exception:
                    pass
        finally:
            self.ready.set()
            for h in (self.h, self.ev_io, self.ev_stop):
                k.CloseHandle(h)
            self.h = None
