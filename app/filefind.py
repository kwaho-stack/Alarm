"""
파일 찾기 — 이 컴퓨터의 파일·폴더 이름 목록(색인)을 만들어 두고, 글자를 칠 때마다 바로 찾는다(Everything 방식).

- 처음 한 번: 드라이브(윈도우는 고정 디스크, 맥은 홈·응용 프로그램)를 훑어 이름 목록을 만든다.
  관리자 권한이 필요 없는 방식(폴더 훑기). 만드는 동안에도 찾을 수 있다.
- 목록은 이 컴퓨터 안(data_dir/fileindex.dat)에만 저장하고 밖으로 보내지 않는다.
- 그 뒤로는 저장해 둔 목록을 바로 쓴다. 윈도우는 바뀐 폴더가 어디인지만 기억해 두었다가(ReadDirectoryChangesW)
  검색을 시작할 때 그 폴더만 다시 읽는다(sync). 가만히 있을 때는 목록이 바뀌지 않고, 전체를 다시 훑는 것은
  '다시 훑기'를 누를 때만. 기억해 둔 폴더는 fileindex.pending 에도 적어 갑자기 꺼져도 이어서 반영한다.
  맥은 바뀐 폴더를 알 수 없어서, 탭을 열 때 목록이 오래됐으면(RESCAN_AGE) 뒤에서 전체를 다시 훑는다.

메모리(Everything 처럼 빽빽하게): 파일마다 파이썬 객체를 만들지 않는다.
  이름 = 소문자 바이트 덩어리 하나(UTF-8, 이름마다 \\n 으로 끝남) + 대문자였던 자리 표시(글자당 1비트)
  폴더 = 전체 경로 대신 '부모 번호'만 → 경로는 화면에 보일 때 거슬러 올라가 만든다
  크기·날짜·부모·표시 = 숫자 배열
  정렬한 결과 = 숫자 배열(항목당 4바이트)
  → 파일 100만 개에 대략 50MB. 이것도 파일 찾기를 보는 동안만: 탭을 떠나면 목록을 통째로 메모리에서 내리고(parked)
  바뀐 폴더 이름만 기억하다가, 다시 열면 파일에서 읽어(100만 개에 1초 안팎) 그 폴더들만 반영한다.

찾기: 소문자 덩어리에서 bytes.find(C 속도)로 후보를 찾고 조건을 확인한다.
  띄어쓰기 = 모두 포함 · | = 또는 · !낱말 = 빼기 · "띄어 쓴 구절" · * ? = 이름 전체 패턴
  \\ 나 / 가 든 낱말 = 위치(경로)에서 · ext:hwp;pdf · folder: · file: · size:>10mb · dm:today · path: · regex:
"""

import array
import bisect
import datetime as _dt
import fnmatch
import marshal
import os
import queue
import re
import subprocess
import sys
import threading
import time

IS_WIN = sys.platform.startswith("win")
IS_MAC = sys.platform == "darwin"
VERSION = 4                # 3 = 종류 번호만 옛것(읽을 때 새로 매김)
ENC = "surrogatepass"      # 윈도우 파일 이름엔 짝 없는 UTF-16 글자가 있을 수 있음

# 종류 — 한컴 파일도 하는 일에 맞춰(한셀은 엑셀에, 한쇼는 PPT 에). 여기 없는 것(메모장 · 웹 문서 · 프로그램 · 바로가기 …)은 모두 기타
CAT_EXT = {
    "hwp": set("hwp hwpx hwt hml hwtx".split()),
    "xls": set("xls xlsx xlsm xlsb xlt xltx csv ods cell nxl nxt".split()),
    "pdf": set("pdf".split()),
    "doc": set("doc docx docm dot dotx rtf odt".split()),
    "ppt": set("ppt pptx pptm pps ppsx pot potx odp show hpt hcdt".split()),
    "img": set("jpg jpeg jpe png gif bmp tif tiff webp heic heif ico svg psd ai raw cr2 nef dng wmf emf".split()),
    "zip": set("zip 7z rar alz egg tar gz tgz bz2 xz cab iso lzh lha arj jar".split()),
    "media": set("mp3 wav wma m4a aac flac ogg mid midi mp4 avi mkv mov wmv flv webm m4v mpg mpeg ts 3gp".split()),
}
CATS = ("etc", "folder", "hwp", "xls", "pdf", "doc", "ppt", "img", "zip", "media")   # 자리 = 종류 번호(0 = 기타)
EXT_CAT = {x: c for c, xs in CAT_EXT.items() for x in xs}
EXT_CAT_B = {x.encode(): c for x, c in EXT_CAT.items()}

# 훑지 않는 폴더(이름) · 경로 끝부분
SKIP_NAMES = {"$recycle.bin", "system volume information", "$windows.~bt", "$windows.~ws", "$winreagent",
              "config.msi", "msocache", "recovery", "$sysreset", "windows.old"}
SKIP_TAILS = ("\\windows\\winsxs", "\\windows\\installer", "\\windows\\servicing", "\\windows\\softwaredistribution")

FILE_ATTRIBUTE_REPARSE_POINT = 0x400
LINK_TAGS = (0xA0000003, 0xA000000C)   # 정션(마운트 지점) · 심볼릭 링크 — OneDrive 같은 클라우드 파일(다른 태그)은 그대로 훑음
F_ALIVE, F_DIR = 1, 2
CAT_SHIFT = 2           # flags 의 2번째 비트부터 종류 번호(CAT_CODE)
BIG = 0xFFFFFFFF        # 크기 칸에 못 담는 4GB 이상 표시
_UPPER = re.compile(rb"[A-Z]").finditer
# 목록 파일(수십 MB)은 드물게 저장: 바뀐 폴더가 JOUR_MAX 개 넘게 쌓였을 때(그래도 SAVE_EVERY 초에 한 번) 또는 SAVE_MAX 초마다.
# 그 사이 바뀐 것은 작은 기록 파일(fileindex.pending)에 있어서 잃어버리지 않음
SAVE_EVERY, SAVE_MAX, JOUR_MAX = 600, 6 * 3600, 3000
MISSED = "?missed"      # 기록 파일에서 '놓친 변화가 있음' 표시
ALL_AGE = 15            # 전체 목록(빈 검색)은 파일이 바뀌어도 이 초마다만 다시 정렬(100만 개 정렬 ≈ 1초)
CAT_CODE = {c: i for i, c in enumerate(CATS)}
PARK_JOUR, PARK_EVERY = 5000, 3600   # 목록을 내려 둔 동안 바뀐 폴더가 이만큼 쌓이면(그래도 이 초에 한 번) 잠깐 올려 정리
PREP_DELAY = 180         # 목록이 없는 PC: 프로그램을 켜고 이만큼 뒤에 천천히 한 번 만듦
SYNC_FIRST = 200         # 다시 올릴 때 바뀐 폴더가 이 이하면 반영까지 마친 뒤 보여 줌(보는 중에 줄이 움직이지 않게)
RESCAN_AGE = 6 * 3600   # (맥) 저장해 둔 목록이 이보다 오래됐으면 켤 때 뒤에서 다시 훑음


def ext_of(name):
    i = name.rfind(".")
    return name[i + 1:].lower() if 0 < i < len(name) - 1 else ""


def drive_label(top):
    """맨 위 폴더 이름: 윈도우 'C:\\' → 'C:', 그 밖엔 폴더 이름(없으면 경로 그대로)."""
    if IS_WIN or re.fullmatch(r"[A-Za-z]:[\\/]?", top):
        return top.rstrip("\\/")
    return os.path.basename(top.rstrip("/")) or top


def _ext_b(low):
    i = low.rfind(b".")
    return low[i + 1:] if 0 < i < len(low) - 1 else b""


def cat_of(name, is_dir):
    if is_dir:
        return "folder"
    return EXT_CAT.get(ext_of(name), "etc")


def _enc(name):
    """이름 → (원래 UTF-8, 소문자 UTF-8). 두 길이는 항상 같게(소문자로 길이가 바뀌는 드문 글자는 영문만 소문자로)."""
    b = name.encode("utf-8", ENC)
    lo = name.lower().encode("utf-8", ENC)
    if len(lo) != len(b):
        lo = b.lower()
    return b, lo


def default_roots():
    """찾을 곳: 윈도우 = 고정 디스크(C:\\ D:\\ …), 맥 = 홈·응용 프로그램."""
    if IS_WIN:
        import ctypes
        k = ctypes.windll.kernel32
        mask = k.GetLogicalDrives()
        out = []
        for i in range(26):
            if mask & (1 << i):
                r = chr(65 + i) + ":\\"
                if k.GetDriveTypeW(r) == 3:      # DRIVE_FIXED
                    out.append(r)
        return out or ["C:\\"]
    if IS_MAC:
        return [os.path.expanduser("~"), "/Applications"]
    return [os.path.expanduser("~")]


def _skip_dir(name, full):
    n = name.lower()
    if n in SKIP_NAMES:
        return True
    if IS_WIN:
        f = full.lower()
        return any(f.endswith(t) for t in SKIP_TAILS)
    # 맥·리눅스: 숨김 폴더와 ~/Library(캐시 덩어리)는 뺌
    return name.startswith(".") or full == os.path.join(os.path.expanduser("~"), "Library")



class _Data:
    """색인 내용. 항목 번호(k)는 바뀌지 않음(지우면 alive 만 끔) → 찾는 동안 목록이 바뀌어도 안전.
    폴더 번호(di)는 항목과 따로: 맨 위(드라이브)는 항목이 없고 경로 글자를 직접 가짐.
    이름은 소문자 한 벌만 두고, 대문자였던 자리를 비트(글자당 1비트)로 표시해 원래 이름을 되살린다."""

    def __init__(self):
        self.lb = bytearray()             # 소문자 이름(UTF-8)을 \n 으로 끝내 이어 붙임
        self.up = bytearray()             # lb 의 i 번째 바이트가 원래 영문 대문자였는지(비트)
        self.odd = {}                     # k → 원래 이름(영문 말고 다른 대문자가 든 드문 이름만)
        self.offs = array.array("I")      # k → 이름 시작 위치
        self.parent = array.array("i")    # k → 부모 폴더 번호
        self.flags = bytearray()          # k → F_ALIVE | F_DIR | 종류(<< CAT_SHIFT)
        self.size = array.array("I")      # k → 크기(4GB 이상은 BIG 이라 적고 big 에)
        self.big = {}
        self.mtime = array.array("I")
        self.nxt = array.array("i")       # k → 같은 폴더의 다음 항목(-1 = 끝)
        self.first = array.array("i")     # 폴더 번호 → 안의 첫 항목(-1 = 빔)
        self.ditem = array.array("I")     # 폴더 번호 → 그 폴더 항목(k). 맨 위는 '넣을 때의 항목 수'(순서대로 커지게)
        self.droot = array.array("H")     # 폴더 번호 → 몇 번째 맨 위(드라이브) 아래인지
        self.tops = []                    # 맨 위 경로들(예: "C:\\")
        self.topdi = []                   # 맨 위 경로의 폴더 번호
        self.dead = 0
        self._fd = {}                     # 경로(소문자) → 폴더 번호 (바뀐 폴더 찾기용 작은 캐시)

    @property
    def n(self):
        return len(self.flags)

    # ---- 읽기
    def _end(self, k):
        return self.offs[k + 1] - 1 if k + 1 < len(self.offs) else len(self.lb) - 1

    def raw(self, k):
        """원래 이름(UTF-8 바이트)."""
        s, e = self.offs[k], self._end(k)
        b = self.lb[s:e]
        bits = int.from_bytes(self.up[s >> 3:(e >> 3) + 1], "little") >> (s & 7)
        bits &= (1 << (e - s)) - 1
        if bits:
            if k in self.odd:
                return self.odd[k]
            while bits:
                low = bits & -bits
                b[low.bit_length() - 1] -= 32
                bits ^= low
        return bytes(b)

    def name(self, k):
        return self.raw(k).decode("utf-8", ENC)

    def low(self, k):
        return bytes(self.lb[self.offs[k]:self._end(k)])

    def size_of(self, k):
        s = self.size[k]
        return self.big.get(k, s) if s == BIG else s

    def dir_of(self, k):
        """폴더 항목(k) → 폴더 번호. ditem 이 커지는 순서라 바로 찾음."""
        return bisect.bisect_right(self.ditem, k) - 1

    def kids(self, di):
        k = self.first[di]
        while k >= 0:
            yield k
            k = self.nxt[k]

    def dir_path(self, di):
        parts = []
        while di not in self.topdi:
            k = self.ditem[di]
            parts.append(self.name(k))
            di = self.parent[k]
        base = self.tops[self.droot[di]]
        return os.path.join(base, *reversed(parts)) if parts else base

    def path_of(self, k):
        return os.path.join(self.dir_path(self.parent[k]), self.name(k))

    def alive_dir(self, di):
        return di in self.topdi or bool(self.flags[self.ditem[di]] & F_ALIVE)

    def find_dir(self, path):
        """경로 → 폴더 번호(모르면 None). 맨 위부터 한 칸씩 안의 이름을 비교해 내려감."""
        norm = os.path.normpath(path)
        key = norm.lower()
        di = self._fd.get(key)
        if di is not None and di < len(self.ditem) and self.alive_dir(di):
            return di
        best = -1
        for i, t in enumerate(self.tops):
            tl = os.path.normpath(t).lower()
            if (key == tl or key.startswith(tl.rstrip("\\/") + os.sep)) and (best < 0 or len(tl) > len(self.tops[best])):
                best = i
        if best < 0:
            return None
        rest = norm[len(os.path.normpath(self.tops[best]).rstrip("\\/")):].strip("\\/")
        di = self.topdi[best]
        for comp in [c for c in re.split(r"[\\/]+", rest) if c] if rest else []:
            lc = _enc(comp)[1]
            nxt = None
            for k in self.kids(di):
                if self.flags[k] & (F_ALIVE | F_DIR) == F_ALIVE | F_DIR and self.low(k) == lc:
                    nxt = self.dir_of(k)
                    break
            if nxt is None:
                return None
            di = nxt
        if len(self._fd) > 4000:
            self._fd.clear()
        self._fd[key] = di
        return di

    def has_top(self, path):
        return os.path.normpath(path).lower() in [os.path.normpath(t).lower() for t in self.tops]

    # ---- 추가·삭제
    def _add_dir(self, item, root):
        self.ditem.append(item)
        self.droot.append(root)
        self.first.append(-1)
        return len(self.ditem) - 1

    def add_top(self, path):
        di = self._add_dir(self.n, len(self.tops))
        self.tops.append(path)
        self.topdi.append(di)
        return di

    def add(self, name, pdi, is_dir, size, mtime):
        k = len(self.flags)
        b, lo = _enc(name.replace("\n", " "))
        at = len(self.lb)
        self.offs.append(at)
        self.lb += lo + b"\n"
        need = (len(self.lb) + 7) >> 3
        if need > len(self.up):
            self.up += bytes(need - len(self.up))
        if b != lo:
            up = self.up
            for m in _UPPER(b):
                i = at + m.start()
                up[i >> 3] |= 1 << (i & 7)
            if b.lower() != lo:              # 영문 말고 다른 글자의 대문자(É, Д …) → 이름을 통째로
                self.odd[k] = b
                up[at >> 3] |= 1 << (at & 7)
        size = 0 if is_dir else max(0, int(size))
        if size >= BIG:
            self.big[k] = size
            size = BIG
        self.size.append(size)
        self.mtime.append(min(max(0, int(mtime)), 0xFFFFFFFF))
        self.parent.append(pdi)
        self.nxt.append(self.first[pdi])
        if is_dir:
            self._add_dir(k, self.droot[pdi])
            f = F_ALIVE | F_DIR | CAT_CODE["folder"] << CAT_SHIFT
        else:
            f = F_ALIVE | CAT_CODE[EXT_CAT_B.get(_ext_b(lo), "etc")] << CAT_SHIFT
        self.flags.append(f)
        self.first[pdi] = k
        return k

    def update(self, k, size, mtime):
        """파일 크기·고친 시각 바꾸기 → 정말 달라졌는지."""
        size, mtime = max(0, int(size)), min(max(0, int(mtime)), 0xFFFFFFFF)
        if self.size_of(k) == size and self.mtime[k] == mtime:
            return False
        self.big.pop(k, None)
        if size >= BIG:
            self.big[k] = size
        self.size[k] = min(size, BIG)
        self.mtime[k] = mtime
        return True

    def kill(self, k):
        stack = [k]
        while stack:
            k = stack.pop()
            if not self.flags[k] & F_ALIVE:
                continue
            self.flags[k] &= ~F_ALIVE
            self.dead += 1
            if self.flags[k] & F_DIR:
                di = self.dir_of(k)
                stack.extend(self.kids(di))
                self.first[di] = -1
        self._fd.clear()

    def tidy(self, di):
        """폴더 안 줄에서 지운 항목 빼기."""
        prev = -1
        for k in list(self.kids(di)):
            if self.flags[k] & F_ALIVE:
                if prev < 0:
                    self.first[di] = k
                else:
                    self.nxt[prev] = k
                prev = k
        if prev < 0:
            self.first[di] = -1
        else:
            self.nxt[prev] = -1

    # ---- 저장·읽기
    _SAVED = ("offs", "parent", "size", "mtime", "ditem", "droot")

    def dump(self, f, lock=None):
        """파일로 저장. 통째로 복사하지 않고 조금씩 씀(메모리가 잠깐 두 배로 뛰지 않게).
        덧붙기만 하는 것은 저장을 시작한 때의 길이까지만, 고쳐지는 작은 것만 잠깐 복사."""
        with lock or _Nop():
            copy = {"flags": self.flags[:], "size": self.size[:], "mtime": self.mtime[:], "up": self.up[:]}
            lens = {a: len(getattr(self, a)) for a in ("lb",) + self._SAVED}
            head = (VERSION, len(copy["flags"]), lens, len(copy["up"]), dict(self.odd), dict(self.big), list(self.tops), list(self.topdi))
        marshal.dump(head, f)
        f.write(copy["flags"])
        f.write(copy["up"])
        for a in ("lb",) + self._SAVED:
            src, n = copy.get(a) or getattr(self, a), lens[a]
            for i in range(0, n, 1 << 20):
                f.write(src[i:min(n, i + (1 << 20))])

    def _recat(self):
        """옛 목록 파일의 종류 번호를 지금 것으로(디스크를 다시 훑지 않게 이름만 보고)."""
        lb, fl, offs, end = self.lb, self.flags, self.offs, len(self.lb)
        codes = {x: CAT_CODE[c] << CAT_SHIFT for x, c in EXT_CAT_B.items()}
        for k in range(len(fl)):
            f = fl[k] & (F_ALIVE | F_DIR)
            if f & F_DIR:
                fl[k] = f | CAT_CODE["folder"] << CAT_SHIFT
                continue
            s, e = offs[k], (offs[k + 1] if k + 1 < len(offs) else end) - 1
            i = lb.rfind(b".", s, e)
            fl[k] = f | (codes.get(bytes(lb[i + 1:e]), 0) if i > s else 0)

    @classmethod
    def load(cls, f):
        t = marshal.load(f)
        if not isinstance(t, tuple) or t[0] not in (3, VERSION):
            raise ValueError("version")
        ver, n, lens, nup, odd, big, tops, topdi = t
        d = cls()

        def blob(size):
            b = bytearray(size)
            if f.readinto(b) != size:
                raise ValueError("short")
            return b
        d.flags = blob(n)
        d.up = blob(nup)
        d.lb = blob(lens["lb"])
        for a in cls._SAVED:
            getattr(d, a).fromfile(f, lens[a])
        d.odd, d.big, d.tops, d.topdi = odd, big, tops, topdi
        if not (len(d.offs) == len(d.parent) == len(d.size) == len(d.mtime) == n) or len(d.ditem) != len(d.droot):
            raise ValueError("broken")
        if d.lb.count(b"\n") != n or len(d.up) < (len(d.lb) + 7) >> 3:
            raise ValueError("broken names")
        if ver != VERSION:
            d._recat()
        d.first = array.array("i", [-1]) * len(d.ditem)
        d.nxt = array.array("i", [-1]) * n
        first, nxt, par, fl = d.first, d.nxt, d.parent, d.flags
        dead = 0
        for k in range(n):
            if fl[k] & F_ALIVE:
                p = par[k]
                nxt[k] = first[p]
                first[p] = k
            else:
                dead += 1
        d.dead = dead
        return d


# ---------------------------------------------------------------- 검색 문법(Everything 과 비슷하게)
_SIZE_WORDS = {"empty": (0, 0), "tiny": (0, 10 << 10), "small": (10 << 10, 100 << 10), "medium": (100 << 10, 1 << 20),
               "large": (1 << 20, 16 << 20), "huge": (16 << 20, 128 << 20), "gigantic": (128 << 20, 1 << 62)}
_UNIT = {"": 1, "b": 1, "k": 1 << 10, "kb": 1 << 10, "m": 1 << 20, "mb": 1 << 20, "g": 1 << 30, "gb": 1 << 30, "t": 1 << 40, "tb": 1 << 40}


def _size_val(s):
    m = re.fullmatch(r"([\d.]+)\s*([kmgt]?b?)", s.strip())
    if not m:
        raise ValueError(s)
    return int(float(m.group(1)) * _UNIT[m.group(2)])


def _cmp_range(v, lo_fn):
    """'>10mb' '<=5' '1mb..5mb' '=3' 'large' → (작은 값, 큰 값) 포함 범위."""
    v = v.strip().lower()
    if ".." in v:
        a, b = v.split("..", 1)
        return lo_fn(a)[0], lo_fn(b)[1]
    for op in (">=", "<=", ">", "<", "="):
        if v.startswith(op):
            lo, hi = lo_fn(v[len(op):])
            return {">=": (lo, 1 << 62), "<=": (-1 << 62, hi), ">": (hi + 1, 1 << 62), "<": (-1 << 62, lo - 1), "=": (lo, hi)}[op]
    return lo_fn(v)


def _size_range(v):
    def one(s):
        s = s.strip()
        if s in _SIZE_WORDS:
            return _SIZE_WORDS[s]
        x = _size_val(s)
        return x, x
    return _cmp_range(v, one)


def _date_range(v, now=None):
    now = now or _dt.datetime.now()
    today = _dt.datetime(now.year, now.month, now.day)

    def ts(d):
        return int(time.mktime(d.timetuple()))

    def one(s):
        s = s.strip()
        mon = lambda y, m: _dt.datetime(y + (m - 1) // 12, (m - 1) % 12 + 1, 1)  # noqa: E731
        if s == "today":
            a, b = today, today + _dt.timedelta(days=1)
        elif s == "yesterday":
            a, b = today - _dt.timedelta(days=1), today
        elif s in ("thisweek", "lastweek"):
            a = today - _dt.timedelta(days=today.weekday()) - _dt.timedelta(days=7 if s == "lastweek" else 0)
            b = a + _dt.timedelta(days=7)
        elif s in ("thismonth", "lastmonth"):
            m = today.month - (1 if s == "lastmonth" else 0)
            a, b = mon(today.year, m), mon(today.year, m + 1)
        elif s in ("thisyear", "lastyear"):
            y = today.year - (1 if s == "lastyear" else 0)
            a, b = _dt.datetime(y, 1, 1), _dt.datetime(y + 1, 1, 1)
        else:
            m = re.fullmatch(r"last(\d+)(day|week|month|year)s?", s)
            if m:
                n, u = int(m.group(1)), m.group(2)
                days = {"day": 1, "week": 7, "month": 30, "year": 365}[u] * n
                a, b = today - _dt.timedelta(days=days - 1), today + _dt.timedelta(days=1)
            else:
                p = [int(x) for x in re.split(r"[-./]", s) if x]
                if len(p) == 1:
                    a, b = _dt.datetime(p[0], 1, 1), _dt.datetime(p[0] + 1, 1, 1)
                elif len(p) == 2:
                    a, b = mon(p[0], p[1]), mon(p[0], p[1] + 1)
                elif len(p) == 3:
                    a = _dt.datetime(p[0], p[1], p[2])
                    b = a + _dt.timedelta(days=1)
                else:
                    raise ValueError(s)
        return ts(a), ts(b) - 1
    return _cmp_range(v, one)


def _split_query(q):
    """따옴표 안은 한 낱말로. '|'(따옴표 밖)는 '또는' 경계 → [[낱말, …], …]"""
    branches, cur, tok, inq = [], [], "", False
    for ch in q:
        if ch == '"':
            inq = not inq
            tok += ch
        elif not inq and ch.isspace():
            if tok:
                cur.append(tok)
            tok = ""
        elif not inq and ch == "|":
            if tok:
                cur.append(tok)
            tok = ""
            branches.append(cur)
            cur = []
        else:
            tok += ch
    if tok:
        cur.append(tok)
    branches.append(cur)
    return [b for b in branches if b]


class _Term:
    """낱말 하나 = 조건 하나. kind: name·wild·regex·path·ext·folder·file·size·dm"""
    __slots__ = ("kind", "neg", "b", "s", "rx", "lo", "hi", "exts")

    def __init__(self, kind, neg=False):
        self.kind, self.neg = kind, neg
        self.b = b""
        self.s = ""
        self.rx = None
        self.lo = self.hi = 0
        self.exts = ()


def _parse_term(tok):
    neg = False
    while tok.startswith("!") and len(tok) > 1:
        neg = not neg
        tok = tok[1:]
    low = tok.lower()
    m = re.match(r"(ext|folder|file|size|dm|datemodified|path|regex):(.*)$", low, re.S)
    if m:
        fn, arg = m.group(1), tok[m.end(1) + 1:]
        argl = arg.lower().strip('"')
        if fn == "ext":
            t = _Term("ext", neg)
            t.exts = tuple(x.strip(". ").encode("utf-8", ENC) for x in re.split(r"[;,]", argl) if x.strip(". "))
            return [t] if t.exts else []
        if fn in ("folder", "file"):
            out = [_Term(fn, neg)]
            if argl:
                out += _parse_term(("!" if neg else "") + arg)
            return out
        if fn == "size":
            t = _Term("size", neg)
            t.lo, t.hi = _size_range(argl)
            return [t]
        if fn in ("dm", "datemodified"):
            t = _Term("dm", neg)
            t.lo, t.hi = _date_range(argl)
            return [t]
        if fn == "path":
            t = _Term("path", neg)
            t.s = argl.replace("/", "\\") if IS_WIN else argl
            return [t] if t.s else []
        if fn == "regex":
            t = _Term("regex", neg)
            t.rx = re.compile(arg.strip('"'), re.I)
            return [t]
    quoted = len(low) >= 2 and low[0] == '"' and low[-1] == '"'
    if quoted:
        low = low[1:-1]
    elif '"' in low:
        low = low.replace('"', "")
    if not low:
        return []
    if not quoted and ("\\" in low or "/" in low):
        t = _Term("path", neg)
        t.s = low.replace("/", "\\") if IS_WIN else low
        return [t]
    if not quoted and ("*" in low or "?" in low):
        t = _Term("wild", neg)
        t.rx = re.compile(fnmatch.translate(low), re.S)
        lits = [x for x in re.split(r"[*?]+", low) if x]
        t.b = max(lits, key=len).encode("utf-8", ENC) if lits else b""
        return [t]
    t = _Term("name", neg)
    t.b = low.encode("utf-8", ENC)
    return [t]


def parse_query(q):
    """검색어 → [[_Term, …], …] (바깥 = 또는, 안 = 모두). 잘못된 문법은 보통 낱말로."""
    out = []
    for br in _split_query(q or ""):
        terms = []
        for tok in br:
            try:
                terms += _parse_term(tok)
            except (ValueError, re.error, OverflowError):
                t = _Term("name")
                t.b = tok.lower().encode("utf-8", ENC)
                terms.append(t)
        if terms:
            out.append(terms)
    return out


class Index:
    def __init__(self, path=None, roots=None):
        self.path = path
        self.roots = list(roots) if roots else None
        self.lock = threading.RLock()
        self.d = _Data()
        self.state = "off"            # off → loading → scanning → ready ↔ parked(안 보는 동안 목록을 메모리에서 내려 둠)
        self.hold = True              # 목록을 메모리에 둘지(파일 찾기를 보는 중). False 면 틈날 때 내림
        self._gentle = False
        self._building = 0            # 훑어서 저장까지 끝나기 전에는 내리지 않음
        self.ver = 0                  # 내용이 바뀔 때마다 +1(화면이 다시 찾을지 판단)
        self.scan_info = {}           # 훑는 중: {root, n, done, total}
        self.updated = 0.0
        self._pending = set()         # 바뀐 폴더(소문자 아닌 원래 경로)
        self._pend_lock = threading.Lock()
        self._scan_gen = 0
        self._watch_handles = []
        self._last = array.array("i")   # 마지막 찾기 결과(항목 번호)
        self._last_gen = 0
        self.epoch = 0                # 목록을 통째로 바꾼 횟수. 바뀌면 옛 항목 번호는 다른 파일이므로 쓰면 안 됨
        self._allc = None             # 빈 검색(전체 목록) 정렬 결과 저장 — 바뀌어도 ALL_AGE 초마다만 다시
        self._rescanning = False
        self._apply_lock = threading.RLock()   # 바뀐 폴더 반영·저장은 한 번에 하나만
        self._saved_at = time.time()
        self._jour = set()            # 마지막 저장 뒤 바뀐 폴더 모두(반영했어도 저장 전이면 남겨 둠)
        self._jour_new = []           # 그중 아직 기록 파일에 안 적은 것
        self.missed = False           # 너무 많이 바뀌어 윈도우가 일부를 알려 주지 못함 → 화면에 '다시 훑기' 권함
        self._watching = False
        self._raw = queue.SimpleQueue()        # 윈도우가 알려 준 변화(아직 안 풀어 본 것)
        self.idle = False             # 창이 트레이에 있음
        self._touched = set()         # 다시 훑는 동안 바뀐 폴더(새 목록으로 바꾼 뒤 다시 읽음)

    # ------------------------------------------------------------ 시작
    def start(self):
        """화면에서 '파일 찾기'를 열 때마다: 내려 둔 목록을 다시 읽고(없으면 새로 훑기), 감시 시작."""
        with self.lock:
            self.hold = True
            if self.state not in ("off", "parked"):
                return
            self.state = "loading"
        threading.Thread(target=self._boot, name="ff-boot", daemon=True).start()

    def prepare(self, build=True, delay=PREP_DELAY):
        """프로그램을 켤 때: 저장해 둔 목록이 있으면 읽지 않고 바뀐 폴더만 기억하기 시작.
        없으면(build) 조금 뒤 낮은 우선순위로 한 번 만들어 저장하고 메모리에서 내림."""
        with self.lock:
            if self.state != "off":
                return
            self.hold = False
            if self._saved_ok():
                self.state = "parked"
        if self.state == "parked":
            self.start_watch()
        elif build:
            t = threading.Timer(delay, self._prepare)
            t.daemon = True
            t.start()

    def _prepare(self):
        with self.lock:
            if self.state != "off":           # 그 사이 화면에서 먼저 엶
                return
            self.state = "loading"
        self.start_watch()
        self.rescan(background=True)

    def _saved_ok(self):
        """쓸 수 있는 목록 파일이 있는지(머리말만 봄)."""
        try:
            with open(self.path, "rb") as f:
                t = marshal.load(f)
            return isinstance(t, tuple) and t[0] in (3, VERSION)
        except Exception:
            return False

    def start_watch(self):
        """바뀐 폴더 기억하기 시작. 목록을 읽기 전에 먼저 켜 두어도 됨(그 사이 바뀐 것을 놓치지 않게)."""
        with self.lock:
            if self._watching:
                return
            self._watching = True
            if self.roots is None:
                try:
                    self.roots = default_roots()
                except Exception:
                    self.roots = [os.path.expanduser("~")]
        self._read_journal()
        if IS_WIN:
            threading.Thread(target=self._unpack_loop, name="ff-unpack", daemon=True).start()
            for r in self.roots:
                threading.Thread(target=self._watch, args=(r,), name="ff-watch", daemon=True).start()
        threading.Thread(target=self._tick_loop, name="ff-tick", daemon=True).start()

    def _load(self):
        """목록 파일 → 메모리. 항목 번호가 달라질 수 있어 epoch 를 올림."""
        if not self.path or not os.path.exists(self.path):
            return False
        try:
            with open(self.path, "rb") as f:
                d = _Data.load(f)
            if d.dead > max(20000, d.n // 5):
                d = _compacted(d)
            with self.lock:
                self.d = d
                self.ver += 1
                self.epoch += 1
                self.updated = os.path.getmtime(self.path)
            return True
        except Exception:
            return False

    def _boot(self):
        self.start_watch()
        with self._apply_lock:
            loaded = self._load()
            if loaded:
                if len(self._pending) <= SYNC_FIRST:
                    self._apply()
                with self.lock:
                    self.state = "ready"
        if loaded:
            if not IS_WIN and time.time() - self.updated > RESCAN_AGE:
                time.sleep(20)             # 켜자마자 디스크를 긁지 않게 잠깐 쉬고, 꺼져 있던 동안 바뀐 것 맞추기
                with self.lock:
                    if self.state != "ready" or not self.hold or self._rescanning:
                        return             # 그 사이 탭을 떠나 목록을 내림
                    self._rescanning = True
                self.rescan(background=True)
        else:
            self.rescan(background=False)

    def unload(self):
        """안 보는 동안: 목록까지 메모리에서 내림. 아직 저장 안 된 변화는 '바뀐 폴더'로 되돌려 다음에 다시 읽음."""
        if not self.path:
            return False
        with self._apply_lock:
            if self.hold or self.state != "ready" or self._rescanning or self._building or not os.path.exists(self.path):
                return False
            if len(self._jour) > SYNC_FIRST and time.time() - self._saved_at > SAVE_EVERY:
                self._save()                  # 많이 바뀌었으면 저장해 둬야 다음에 빨리 열림
            with self.lock:
                if self.hold or self.state != "ready" or self._rescanning or self._building:
                    return False
                self.release()
                self.d = _Data()
                self.epoch += 1
                self.state = "parked"
                with self._pend_lock:
                    self._pending |= self._jour
        return True

    def leave(self):
        """파일 찾기 탭을 떠남(또는 창을 트레이로 내림)."""
        with self.lock:
            self.hold = False
        self.release()
        return self.unload()                  # 훑는 중이면 끝난 뒤 _tick 이 내림

    def _tidy_parked(self):
        """오래 안 열어 바뀐 폴더가 많이 쌓임 → 잠깐 올려 반영·저장하고 다시 내림."""
        _background_io(True)
        try:
            with self._apply_lock:
                with self.lock:
                    if self.state != "parked":
                        return
                if not self._load():
                    self._saved_at = time.time()
                    return
                with self.lock:
                    if self.state != "parked":    # 읽는 사이 화면에서 엶 → 그쪽이 이어서 함
                        return
                    self.state = "ready"
                self.sync()
                self._save()
            self.unload()
        finally:
            _background_io(False)

    # ------------------------------------------------------------ 훑기
    def rescan(self, background=True):
        """전체 다시 훑기. 처음(목록 없음)엔 바로 살아 있는 목록에 넣어 훑는 중에도 찾게 하고,
        목록이 이미 있으면 새 목록을 따로 만든 뒤 한 번에 바꾼다."""
        with self.lock:
            self._scan_gen += 1
            gen = self._scan_gen
            first = self.d.n == 0
            if first:
                self.state = "scanning"
            self._building += 1
        self._gentle = background and first       # 켜고 나서 저절로 만드는 중: 화면에서 열면 바로 제 속도로
        if background:
            _background_io(True)
        try:
            target = self.d if first else _Data()
            with self._pend_lock:
                self._pending.clear()
                self._touched.clear()
                self._rescanning = not first
                self.missed = False
            total = len(self.roots)
            for i, r in enumerate(self.roots):
                self.scan_info = {"root": r, "n": target.n, "done": i, "total": total, "part": 0.0}
                self._scan_root(target, r, gen, live=first)
                if gen != self._scan_gen:
                    return
            with self.lock:
                if not first:
                    self.d = target
                    self.epoch += 1
                    self.release()           # 옛 번호로 된 결과는 버림 → 화면이 새로 찾음
                self.state = "ready"
            with self._pend_lock:
                self._rescanning = False
                self._pending |= self._touched
                self._touched.clear()
            with self.lock:
                self.ver += 1
                self.updated = time.time()
                self.scan_info = {}
            self._save()
        finally:
            with self.lock:
                self._building -= 1
            with self._pend_lock:
                self._rescanning = False
            if background:
                _background_io(False)

    def _scan_root(self, d, root, gen, live):
        if not os.path.isdir(root):
            return
        with self.lock if live else _Nop():
            if d.has_top(root):
                return
            rdi = d.add_top(root)
        try:
            top = sum(1 for e in os.scandir(root) if _is_dir(e))
        except OSError:
            top = 0
        seen_top = 0
        stack = [(rdi, root)]
        batch = turn = 0
        while stack:
            if gen != self._scan_gen:
                return
            di, path = stack.pop()
            if live and self._gentle:
                if self.hold:
                    self._gentle = False
                    _background_io(False)
                else:
                    turn += 1
                    if turn % 25 == 0:
                        time.sleep(0.005)         # 다른 일(알람·화면)에 자주 양보
            rows = _list_dir(path)
            if rows is None:
                continue
            sub = []
            with self.lock if live else _Nop():
                for name, isd, size, mt, full in rows:
                    d.add(name, di, isd, size, mt)
                    if isd:
                        sub.append((len(d.ditem) - 1, full))
                batch += len(rows)
                if live and batch >= 20000:
                    self.ver += 1
                    batch = 0
            stack.extend(reversed(sub))
            if os.path.dirname(path) == root:
                seen_top += 1
                if top:
                    self.scan_info["part"] = min(1.0, seen_top / top)
            self.scan_info["n"] = d.n - d.dead
        if live:
            with self.lock:
                self.ver += 1

    # ------------------------------------------------------------ 바뀐 폴더 고치기
    def rescan_async(self):
        """화면의 '다시 훑기' 단추."""
        if self.state == "ready" and not self._rescanning:
            self._rescanning = True        # 바로 표시(겹쳐 누르기 막기)
            threading.Thread(target=self.rescan, args=(True,), name="ff-rescan", daemon=True).start()

    def touch(self, path):
        """path(폴더)가 바뀌었다고 기억만 함. 목록에는 sync() 때 반영."""
        with self._pend_lock:
            self._pending.add(path)
            if path not in self._jour:
                self._jour.add(path)
                self._jour_new.append(path)
            if self._rescanning:
                self._touched.add(path)

    def sync(self):
        """기억해 둔 바뀐 폴더만 다시 읽어 목록에 반영 → 달라진 것이 있는지. 검색을 시작할 때 화면이 부름."""
        if self.state != "ready":
            return False
        return self._apply()

    def _apply(self):
        with self._apply_lock:
            with self._pend_lock:
                todo = list(self._pending)
                self._pending.clear()
            if not todo:
                return False
            # 지워진 폴더는 남아 있는 윗폴더로 모음(임시 폴더 수천 개가 지워져도 윗폴더 한 번만 읽게)
            there, dirs = {}, set()
            for p in todo:
                while p:
                    if p not in there:
                        there[p] = os.path.isdir(p)
                    if there[p]:
                        dirs.add(p)
                        break
                    up = os.path.dirname(p.rstrip("\\/"))
                    p = up if up != p else ""
            changed, done = False, set()
            for p in sorted(dirs, key=len):          # 윗폴더부터
                try:
                    changed |= self.refresh_dir(p, done)
                except Exception:
                    pass
            if changed:
                with self.lock:
                    self.ver += 1
            return changed

    def _tick_loop(self):
        while True:
            time.sleep(2)
            try:
                self._tick()
            except Exception:
                pass

    def _tick(self):
        """2초마다: 바뀐 폴더를 기록 파일에 덧붙임. 많이 쌓였거나 오래됐으면 반영해서 목록 파일을 새로 저장."""
        self._write_journal()
        since = time.time() - self._saved_at
        if self.state == "parked":
            if len(self._pending) > PARK_JOUR and since > PARK_EVERY:
                self._tidy_parked()
            return
        if not self.hold and self.unload():      # 탭을 떠난 뒤 훑기가 끝남 등
            return
        if self.state != "ready" or self._rescanning or not self._jour or \
                not (len(self._jour) > JOUR_MAX and since > SAVE_EVERY or since > SAVE_MAX):
            return
        with self._apply_lock:
            self.sync()
            d = self.d
            # 지운 자리가 많이 쌓이면 메모리에서 빈자리만 없앰(디스크는 안 훑음). 보고 있을 때는 미룸
            if d.dead > max(200000, d.n // 3) and (self.idle or not self._last):
                nd = _compacted(d)
                with self.lock:
                    if self.d is d:
                        self.d = nd
                        self.epoch += 1
                        self.release()
            self._save()

    # ---- 바뀐 폴더 기록 파일
    def _jour_path(self):
        return os.path.splitext(self.path)[0] + ".pending" if self.path else ""

    def _read_journal(self):
        try:
            with open(self._jour_path(), "rb") as f:
                got = {x for x in f.read().decode("utf-8", ENC).split("\n") if x}
        except (OSError, ValueError):
            return
        with self._pend_lock:
            self.missed = self.missed or MISSED in got
            got.discard(MISSED)
            self._pending |= got
            self._jour |= got

    def _write_journal(self, whole=False):
        p = self._jour_path()
        if not p:
            return
        with self._pend_lock:                # 순서가 섞이지 않게 잠근 채로 씀(짧은 글자 몇 줄)
            rows = list(self._jour) if whole else self._jour_new
            if whole and self.missed:
                rows.append(MISSED)
            if not rows and not whole:
                return
            self._jour_new = []
            try:
                with open(p, "wb" if whole else "ab") as f:
                    f.write("".join(x + "\n" for x in rows).encode("utf-8", ENC))
            except OSError:
                pass

    def refresh_dir(self, path, done=None):
        """폴더 하나를 다시 읽어 목록과 맞춘다(없어진 것 지우기, 새것 넣기, 크기·날짜 고치기).
        done: 이번에 이미 읽은 폴더들(같은 윗폴더를 여러 번 읽지 않게)."""
        if done is not None:
            if path in done:
                return False
            done.add(path)
        d = self.d
        with self.lock:
            di = d.find_dir(path)
        if di is None or not os.path.isdir(path):
            # 모르는 폴더(새로 생김)나 없어진 폴더 → 윗폴더를 다시 읽으면 함께 맞춰짐
            parent = os.path.dirname(path.rstrip("\\/"))
            return self.refresh_dir(parent, done) if parent and parent != path else False
        rows = _list_dir(path)
        if rows is None:
            return False
        ents = [(n, isd, size, mt) for n, isd, size, mt, _ in rows]
        changed = False
        new_dirs = []
        with self.lock:
            if d is not self.d:
                return False
            have = {d.low(k): k for k in d.kids(di) if d.flags[k] & F_ALIVE}
            for name, isd, size, mt in ents:
                b, lo = _enc(name.replace("\n", " "))
                k = have.pop(lo, None)
                if k is not None and bool(d.flags[k] & F_DIR) == isd and d.raw(k) == b:
                    if not isd and d.update(k, size, mt):
                        changed = True
                    continue
                if k is not None:
                    d.kill(k)
                d.add(name, di, isd, size, mt)
                if isd:
                    new_dirs.append((len(d.ditem) - 1, os.path.join(path, name)))
                changed = True
            for k in have.values():
                d.kill(k)
                changed = True
            d.tidy(di)
        # 새로 생긴(또는 옮겨 온) 폴더는 안까지 훑음
        for sdi, full in new_dirs:
            self._scan_sub(d, sdi, full)
        return changed

    def _scan_sub(self, d, di, path):
        stack = [(di, path)]
        while stack:
            di, path = stack.pop()
            rows = _list_dir(path)
            if rows is None:
                continue
            with self.lock:
                if d is not self.d:
                    return
                for name, isd, size, mt, full in rows:
                    d.add(name, di, isd, size, mt)
                    if isd:
                        stack.append((len(d.ditem) - 1, full))

    # ------------------------------------------------------------ 윈도우: 바뀐 것 따라가기
    def _watch(self, root):
        import ctypes
        from ctypes import wintypes
        k = ctypes.windll.kernel32
        k.CreateFileW.restype = wintypes.HANDLE
        k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                  wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        k.ReadDirectoryChangesW.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, wintypes.BOOL,
                                            wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p, ctypes.c_void_p]
        h = k.CreateFileW(root, 0x0001, 0x7, None, 3, 0x02000000, None)   # FILE_LIST_DIRECTORY, 모두 공유, OPEN_EXISTING, BACKUP_SEMANTICS
        if not h or h == wintypes.HANDLE(-1).value:
            return
        self._watch_handles.append(h)
        size = 256 * 1024
        buf = ctypes.create_string_buffer(size)
        got = wintypes.DWORD()
        flt = 0x1 | 0x2 | 0x8 | 0x10        # 파일 이름·폴더 이름·크기·고친 시각
        while True:
            ok = k.ReadDirectoryChangesW(h, buf, size, True, flt, ctypes.byref(got), None, None)
            if not ok:
                return
            n = got.value
            if n == 0:                       # 한꺼번에 너무 많이 바뀌어 일부를 놓침 → 자동으로 훑지 않고 화면에 알림
                with self._pend_lock:
                    if not self.missed:
                        self.missed = True
                        self._jour_new.append(MISSED)
                continue
            self._raw.put((root, ctypes.string_at(buf, n)))   # 푸는 일은 다른 스레드에서(바로 다시 기다려야 덜 놓침)

    def _unpack_loop(self):
        mine = os.path.dirname(self.path).lower() if self.path else None
        while True:
            root, raw = self._raw.get()
            try:
                for p in _changed_dirs(root, raw):
                    if p.lower() != mine:        # 우리 목록 파일 저장은 무시
                        self.touch(p)
            except Exception:
                pass

    # ------------------------------------------------------------ 저장
    def _save(self):
        if not self.path:
            return
        with self._apply_lock:
            with self._pend_lock:                # 저장하는 내용에 아직 없는 것 = 지금 기다리는 것 + 저장하는 동안 바뀌는 것
                old, self._jour = self._jour, set(self._pending)
            self._saved_at = time.time()
            try:
                tmp = self.path + ".tmp"
                with open(tmp, "wb") as f:
                    self.d.dump(f, self.lock)
                os.replace(tmp, self.path)
            except Exception:
                with self._pend_lock:
                    self._jour |= old
                return
            self._write_journal(whole=True)

    # ------------------------------------------------------------ 메모리 돌려주기
    def release(self):
        """파일 찾기를 안 볼 때: 찾은 결과·정렬 순서를 비움(다시 보면 화면이 새로 찾음)."""
        with self.lock:
            self._allc = None
            self._last = array.array("i")
            self._last_gen += 1

    def set_idle(self, on):
        """창이 트레이로 내려감/다시 뜸(다시 뜨면 파일 찾기 탭을 보고 있을 때만 화면이 start 를 부름)."""
        self.idle = bool(on)
        if on:
            self.leave()

    def close(self):
        """프로그램을 끝낼 때: 바뀐 폴더 기록만 마저 적음(다음에 켜면 이어서 반영)."""
        self._write_journal()

    # ------------------------------------------------------------ 찾기
    def status(self):
        with self.lock:
            d = self.d
            n = d.n - d.dead
            info = dict(self.scan_info) if self.state == "scanning" else {}
            return {"state": self.state, "count": n, "ver": self.ver, "updated": self.updated, "rescanning": self._rescanning,
                    "ep": self.epoch, "missed": self.missed,
                    "roots": list(self.roots or []), "scan": info}

    def search(self, q, cat="", root="", sort="mtime", desc=True, cap=200000):
        t0 = time.perf_counter()
        counts = dict.fromkeys(("all",) + CATS, 0)
        if self.state in ("loading", "parked"):  # 아직 읽는 중 → 화면은 지금 보이는 것을 그대로 두고 기다림
            return {"gen": -1, "ep": self.epoch, "total": 0, "counts": counts, "more": False, "ms": 0, "wait": True}
        branches = parse_query(q)
        if not branches:
            return self._search_all(cat, root, sort, desc, t0)
        more = False
        with self.lock:
            d = self.d
            ri = None
            if root:
                rl = os.path.normpath(root).lower()
                ri = next((i for i, t in enumerate(d.tops) if os.path.normpath(t).lower() == rl), -1)
            seen = set() if len(branches) > 1 else None
            dcache = {}
            flags, droot, parent = d.flags, d.droot, d.parent
            nhit = 0
            hits = array.array("i")
            tally = [0] * len(CATS)
            want = CAT_CODE.get(cat, -1)
            for terms in branches:
                for k, low in _cands(d, terms):
                    if not flags[k] & F_ALIVE or (seen is not None and k in seen):
                        continue
                    if ri is not None and droot[parent[k]] != ri:
                        continue
                    if low is None:
                        low = d.low(k)
                    if not _match(d, k, low, terms, dcache):
                        continue
                    if seen is not None:
                        seen.add(k)
                    c = flags[k] >> CAT_SHIFT
                    tally[c] += 1
                    if not cat or c == want:
                        hits.append(k)
                    nhit += 1
                    if nhit >= cap:
                        more = True
                        break
                if more:
                    break
            _tally(counts, tally)
            hits = _sort(d, hits, sort, desc)
            self._last = hits
            self._last_gen += 1
            gen, ep = self._last_gen, self.epoch
        return {"gen": gen, "ep": ep, "total": len(hits), "counts": counts, "more": more,
                "ms": round((time.perf_counter() - t0) * 1000, 1)}

    def _search_all(self, cat, root, sort, desc, t0):
        """아무것도 안 쳤을 때 = 전체 목록(Everything 처럼). 정렬은 저장해 두고 ALL_AGE 초 안에는 다시 씀."""
        d = self.d
        key = (id(d), sort, bool(desc))
        c = self._allc
        if c is None or c["key"] != key or (c["sig"] != (d.n, d.dead) and time.time() - c["at"] > ALL_AGE):
            flags = d.flags
            c = self._allc = None                # 새로 정렬하기 전에 옛것부터 비움
            sig = (d.n, d.dead)
            order = _sort(d, (k for k in range(sig[0]) if flags[k] & F_ALIVE), sort, desc)
            c = self._allc = {"key": key, "sig": sig, "at": time.time(), "order": order}
        order, flags = c["order"], d.flags
        if root:
            rl = os.path.normpath(root).lower()
            ri = next((i for i, t in enumerate(d.tops) if os.path.normpath(t).lower() == rl), -1)
            droot, parent = d.droot, d.parent
            order = array.array("i", (k for k in order if droot[parent[k]] == ri))
        counts = dict.fromkeys(("all",) + CATS, 0)
        tally = [0] * len(CATS)
        for k in order:
            tally[flags[k] >> CAT_SHIFT] += 1
        _tally(counts, tally)
        if cat:
            code = CAT_CODE.get(cat, -1)
            order = array.array("i", (k for k in order if flags[k] >> CAT_SHIFT == code))
        # Everything 처럼 맨 위에 드라이브(C: D: …) — 항목 번호는 음수(-1 = 첫 번째)
        if not cat or cat == "folder":
            tops = [-(i + 1) for i, t in enumerate(d.tops) if not root or os.path.normpath(t).lower() == os.path.normpath(root).lower()]
            order = array.array("i", tops) + order
            counts["all"] += len(tops)
            counts["folder"] += len(tops)
        with self.lock:
            if d is not self.d:              # 정렬하는 사이 목록이 통째로 바뀜 → 새 목록으로 다시
                return self._search_all(cat, root, sort, desc, t0)
            self._last = order
            self._last_gen += 1
            gen, ep = self._last_gen, self.epoch
        return {"gen": gen, "ep": ep, "total": len(order), "counts": counts, "more": False, "all": True,
                "ms": round((time.perf_counter() - t0) * 1000, 1)}

    def rows(self, gen, start, count):
        with self.lock:
            if gen != self._last_gen:
                return None
            d = self.d
            out = []
            dp = {}
            for k in self._last[max(0, start):max(0, start) + max(0, min(count, 500))]:
                if k < 0:                       # 드라이브(맨 위 폴더)
                    t = d.tops[-k - 1]
                    try:
                        mt = int(os.stat(t).st_mtime)
                    except OSError:
                        mt = 0
                    out.append({"k": k, "n": drive_label(t), "p": "", "fp": t, "d": True, "drv": True, "s": -1, "m": mt, "a": True})
                    continue
                isd = bool(d.flags[k] & F_DIR)
                di = d.parent[k]
                if di not in dp:
                    dp[di] = d.dir_path(di)
                out.append({"k": k, "n": d.name(k), "p": dp[di], "d": isd,
                            "s": -1 if isd else d.size_of(k), "m": d.mtime[k], "a": bool(d.flags[k] & F_ALIVE)})
            return out

    def item_path(self, k, ep=None):
        """항목 번호 → 전체 경로. ep(찾았을 때의 epoch)가 지금과 다르면 빈 값(엉뚱한 파일을 열거나 옮기지 않게)."""
        with self.lock:
            if ep is not None and ep != self.epoch:
                return ""
            d = self.d
            if -len(d.tops) <= k < 0:
                return d.tops[-k - 1]
            if 0 <= k < d.n:
                return d.path_of(k)
        return ""


def _changed_dirs(root, raw):
    """윈도우가 알려 준 변화 덩어리(FILE_NOTIFY_INFORMATION 들) → 바뀐 폴더들."""
    off, dirs = 0, set()
    while True:
        nxt, action, ln = (int.from_bytes(raw[off + i:off + i + 4], "little") for i in (0, 4, 8))
        rel = raw[off + 12:off + 12 + ln].decode("utf-16-le", ENC)
        if rel.split("\\", 1)[0].lower() not in SKIP_NAMES:
            full = os.path.join(root, rel)
            dirs.add(os.path.dirname(full))
            if action == 5:                  # 새 이름: 옮겨 온 폴더일 수 있음(지워진 것은 윗폴더를 읽으면 됨)
                dirs.add(full)
        if not nxt:
            return dirs
        off += nxt


def _compacted(d):
    """지운 항목의 빈자리를 없앤 새 목록(디스크를 읽지 않음)."""
    nd = _Data()
    for i, t in enumerate(d.tops):
        stack = [(d.topdi[i], nd.add_top(t))]
        while stack:
            di, ndi = stack.pop()
            for k in d.kids(di):
                if d.flags[k] & F_ALIVE:
                    isd = bool(d.flags[k] & F_DIR)
                    nd.add(d.name(k), ndi, isd, d.size_of(k), d.mtime[k])
                    if isd:
                        stack.append((d.dir_of(k), len(nd.ditem) - 1))
    return nd


def _tally(counts, tally):
    counts["all"] = sum(tally)
    for i, c in enumerate(CATS):
        counts[c] = tally[i]


def _sort(d, ks, sort, desc):
    """항목 번호들 → 정렬한 숫자 배열. 한꺼번에 정렬하면 이름 100만 개를 모두 꺼내 메모리가 크게 뛰므로
    순서가 정해진 작은 묶음(이름 첫 글자 · 크기 자릿수 · 날짜 · 폴더)으로 나눠 묶음마다 정렬해 이어 붙인다."""
    flags, lb, offs, size, mtime, parent = d.flags, d.lb, d.offs, d.size, d.mtime, d.parent
    groups = {}
    if sort == "name":                     # 폴더 먼저(탐색기처럼), 그다음 이름 첫 두 바이트
        def group(k):
            o = offs[k]
            return lb[o] << 8 | lb[o + 1] if lb[o] != 10 else 0
        dirs = {}
        for k in ks:
            g = dirs if flags[k] & F_DIR else groups
            b = group(k)
            a = g.get(b)
            if a is None:
                a = g[b] = array.array("i")
            a.append(k)
        out = array.array("i")
        for g in (dirs, groups):
            for b in sorted(g, reverse=desc):
                out.extend(sorted(g.pop(b), key=d.low, reverse=desc))
        return out
    if sort == "path":
        for k in ks:
            a = groups.get(parent[k])
            if a is None:
                a = groups[parent[k]] = array.array("i")
            a.append(k)
        order, key = sorted(groups, key=lambda di: d.dir_path(di).lower(), reverse=desc), d.low
    else:
        if sort == "size":                 # 폴더는 크기가 없음 → 0바이트 파일보다 앞
            def key(k):
                return -1 if flags[k] & F_DIR else d.size_of(k)
            for k in ks:
                b = -1 if flags[k] & F_DIR else size[k].bit_length()
                a = groups.get(b)
                if a is None:
                    a = groups[b] = array.array("i")
                a.append(k)
        else:
            key = mtime.__getitem__
            for k in ks:
                b = mtime[k] >> 16         # 약 18시간
                a = groups.get(b)
                if a is None:
                    a = groups[b] = array.array("i")
                a.append(k)
        order = sorted(groups, reverse=desc)
    out = array.array("i")
    for b in order:
        out.extend(sorted(groups.pop(b), key=key, reverse=desc))
    return out


def _cands(d, terms):
    """찾을 후보 (항목 번호, 소문자 이름 또는 None). 가장 긴 글자를 소문자 덩어리에서 bytes.find 로 찾음(C 속도).
    글자가 없으면 ext: 로(.hwp\n), 그것도 없으면 전부 하나씩."""
    lits = [t.b for t in terms if not t.neg and t.kind in ("name", "wild") and t.b]
    lb, offs, n = d.lb, d.offs, d.n
    find, rfind = lb.find, lb.rfind
    if lits:
        anchors = [max(lits, key=len)]
    else:
        ext = next((t for t in terms if t.kind == "ext" and not t.neg), None)
        if ext is None:
            for k in range(n):
                yield k, None
            return
        anchors = [b"." + x + b"\n" for x in ext.exts]
    for lit in anchors:
        pos = find(lit)
        while pos >= 0:
            s = rfind(b"\n", 0, pos) + 1
            e = find(b"\n", pos)
            if e < 0:
                break
            yield bisect.bisect_right(offs, s, 0, n) - 1, bytes(lb[s:e])
            pos = find(lit, e + 1)        # 같은 이름 안의 다음 일치는 건너뜀


def _match(d, k, low, terms, dcache):
    isd = d.flags[k] & F_DIR
    for t in terms:
        kd = t.kind
        if kd == "name":
            r = t.b in low
        elif kd == "wild":
            r = t.rx.match(low.decode("utf-8", ENC)) is not None
        elif kd == "ext":
            r = not isd and _ext_b(low) in t.exts
        elif kd == "folder":
            r = bool(isd)
        elif kd == "file":
            r = not isd
        elif kd == "size":
            r = not isd and t.lo <= d.size_of(k) <= t.hi
        elif kd == "dm":
            r = t.lo <= d.mtime[k] <= t.hi
        elif kd == "regex":
            r = t.rx.search(d.name(k)) is not None
        else:                                   # path
            di = d.parent[k]
            p = dcache.get(di)
            if p is None:
                p = dcache[di] = d.dir_path(di).lower()
            r = t.s in os.path.join(p, low.decode("utf-8", ENC))
        if r == t.neg:
            return False
    return True


class _Nop:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _list_dir(path):
    """폴더 하나 읽기 → [(이름, 폴더인지, 크기, 고친 시각, 폴더면 전체 경로)] (못 읽으면 None)."""
    try:
        it = os.scandir(path)
    except OSError:
        return None
    rows = []
    with it:
        for e in it:
            try:
                isd = _is_dir(e)
                full = os.path.join(path, e.name) if isd else None
                if isd and (_skip_dir(e.name, full) or _is_link(e)):
                    continue
                st = e.stat(follow_symlinks=False)
                rows.append((e.name, isd, 0 if isd else st.st_size, st.st_mtime, full))
            except OSError:
                continue
    return rows


def _is_dir(e):
    try:
        return e.is_dir(follow_symlinks=False)
    except OSError:
        return False


def _is_link(e):
    """바로가기 폴더(정션·심볼릭 링크)는 따라가지 않음(같은 파일이 두 번·끝없이 나오는 것 방지)."""
    try:
        if e.is_symlink():
            return True
        if IS_WIN:
            st = e.stat(follow_symlinks=False)
            if st.st_file_attributes & FILE_ATTRIBUTE_REPARSE_POINT:
                return getattr(st, "st_reparse_tag", LINK_TAGS[0]) in LINK_TAGS
    except OSError:
        return True
    return False


def _background_io(on):
    """윈도우: 뒤에서 다시 훑을 때는 디스크·CPU 를 낮은 우선순위로(다른 프로그램 방해 안 하게)."""
    if not IS_WIN:
        return
    try:
        import ctypes
        k = ctypes.windll.kernel32
        k.GetCurrentThread.restype = ctypes.c_void_p
        k.SetThreadPriority(ctypes.c_void_p(k.GetCurrentThread()), 0x00010000 if on else 0x00020000)
    except Exception:
        pass


# ---------------------------------------------------------------- 열기 · 폴더 열기
def open_path(p):
    if not p or not os.path.exists(p):
        return False
    try:
        if IS_WIN:
            os.startfile(p)          # noqa: S606 — 사용자가 고른 파일을 기본 프로그램으로
        elif IS_MAC:
            subprocess.Popen(["open", p])
        else:
            subprocess.Popen(["xdg-open", p])
        return True
    except Exception:
        return False


def reveal_path(p):
    """탐색기(파인더)에서 그 파일을 골라 둔 채로 폴더 열기."""
    if not p or not os.path.exists(p):
        return False
    try:
        if IS_WIN:
            subprocess.Popen('explorer /select,"%s"' % p)
        elif IS_MAC:
            subprocess.Popen(["open", "-R", p])
        else:
            subprocess.Popen(["xdg-open", os.path.dirname(p)])
        return True
    except Exception:
        return False
