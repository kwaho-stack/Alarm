"""https 받기 — 파이썬 연결이 인증서 때문에 실패하면 윈도우 연결(WinHTTP)로 한 번 더.

파이썬(OpenSSL)은 윈도우 인증서 목록을 그대로 읽어 쓰는데, 목록에 만료된 옛 인증서가 남아 있거나
필요한 인증서가 아직 없으면 멀쩡한 서버도 '인증서 만료'로 거부한다(엣지·PowerShell 은 됨).
윈도우 연결은 유효한 인증서를 골라 쓰고 없는 것은 받아 오므로 그런 PC 에서도 된다.
인증서 검사는 두 방식 모두 그대로 한다 — 윈도우도 거부하면 실패.
"""

import ssl
import sys
import urllib.error
import urllib.request
from urllib.parse import urlsplit

IS_WIN = sys.platform.startswith("win")


def _context():
    return ssl.create_default_context()      # 윈도우 인증서 저장소 사용(기관 보안 장비 인증서 포함)


def _ssl_error(e):
    return isinstance(e, ssl.SSLError) or isinstance(getattr(e, "reason", None), ssl.SSLError)


def open_url(url, headers, timeout):
    """GET → with 로 쓰는 응답(read, headers, status). 실패는 urllib 과 같은 예외."""
    try:
        return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout, context=_context())
    except OSError as e:                     # URLError · SSLError · HTTPError 모두 OSError
        if not (IS_WIN and _ssl_error(e)):
            raise
        first = e
    try:
        return win_open(url, headers, timeout)
    except urllib.error.HTTPError:
        raise                                # 연결은 됐고 서버가 답한 번호(404 등)
    except Exception:  # noqa: BLE001
        raise first


# ---------------------------------------------------------------- 윈도우 연결(WinHTTP)
_dll = None


def _winhttp():
    global _dll
    if _dll is None:
        import ctypes
        from ctypes import wintypes as w
        d = ctypes.WinDLL("winhttp", use_last_error=True)
        H, D, P, S = ctypes.c_void_p, w.DWORD, ctypes.c_void_p, w.LPCWSTR
        for name, res, args in (
            ("WinHttpOpen", H, [S, D, S, S, D]),
            ("WinHttpSetTimeouts", w.BOOL, [H] + [ctypes.c_int] * 4),
            ("WinHttpSetOption", w.BOOL, [H, D, P, D]),
            ("WinHttpConnect", H, [H, S, w.WORD, D]),
            ("WinHttpOpenRequest", H, [H, S, S, S, S, P, D]),
            ("WinHttpSendRequest", w.BOOL, [H, S, D, P, D, D, ctypes.c_size_t]),
            ("WinHttpReceiveResponse", w.BOOL, [H, P]),
            ("WinHttpQueryHeaders", w.BOOL, [H, D, S, P, P, P]),
            ("WinHttpReadData", w.BOOL, [H, P, D, P]),
            ("WinHttpCloseHandle", w.BOOL, [H]),
        ):
            f = getattr(d, name)
            f.restype, f.argtypes = res, args
        _dll = d
    return _dll


class _WinResponse:
    def __init__(self, handles):
        self._handles = handles              # 세션 · 연결 · 요청(닫을 때는 거꾸로)
        self.status, self.headers = 0, {}

    def read(self, n=None):
        import ctypes
        out, left = [], n
        while left is None or left > 0:
            size = 65536 if left is None else min(left, 65536)
            buf, got = ctypes.create_string_buffer(size), ctypes.c_ulong(0)
            if not _winhttp().WinHttpReadData(self._handles[-1], buf, size, ctypes.byref(got)):
                raise _win_error()
            if not got.value:
                break
            out.append(buf.raw[:got.value])
            if left is not None:
                left -= got.value
        return b"".join(out)

    def close(self):
        while self._handles:
            _winhttp().WinHttpCloseHandle(self._handles.pop())

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def _win_error():
    import ctypes
    code = ctypes.get_last_error()
    if code == 12002:                        # 시간 초과
        return urllib.error.URLError(TimeoutError("winhttp 12002"))
    if code in (12037, 12038, 12044, 12045, 12057, 12157, 12169, 12170, 12175, 12179):
        return urllib.error.URLError(ssl.SSLError(f"winhttp {code}"))
    return urllib.error.URLError(OSError(f"winhttp {code}"))


def win_open(url, headers, timeout):
    """윈도우 연결로 GET. 윈도우 프록시 설정을 따르고, https → https 이동만 따라간다."""
    import ctypes
    u = urlsplit(url)
    if u.scheme != "https" or not u.hostname:
        raise ValueError("https 주소만 받을 수 있음")
    k, res = _winhttp(), _WinResponse([])

    def add(h):
        if not h:
            raise _win_error()
        res._handles.append(h)
        return h

    try:
        agent = next((v for n, v in headers.items() if n.lower() == "user-agent"), "OTAlarm")
        # 4 = 윈도우 프록시 설정 자동(8.1 이상), 0 = 예전 윈도우
        ses = add(k.WinHttpOpen(agent, 4, None, None, 0) or k.WinHttpOpen(agent, 0, None, None, 0))
        ms = max(1, int(timeout * 1000))
        k.WinHttpSetTimeouts(ses, ms, ms, ms, ms)
        for flags in (0x2800, 0x0800):       # TLS 1.2 + 1.3, 1.3 을 모르는 윈도우는 1.2 만
            v = ctypes.c_ulong(flags)
            if k.WinHttpSetOption(ses, 84, ctypes.byref(v), 4):
                break
        con = add(k.WinHttpConnect(ses, u.hostname, u.port or 443, 0))
        path = (u.path or "/") + ("?" + u.query if u.query else "")
        req = add(k.WinHttpOpenRequest(con, "GET", path, None, None, None, 0x00800000))   # https
        head = "".join(f"{n}: {v}\r\n" for n, v in headers.items() if n.lower() != "user-agent")
        if not k.WinHttpSendRequest(req, head or None, 0xFFFFFFFF if head else 0, None, 0, 0, 0):
            raise _win_error()
        if not k.WinHttpReceiveResponse(req, None):
            raise _win_error()

        def number(what):
            v, n = ctypes.c_ulong(0), ctypes.c_ulong(4)
            ok = k.WinHttpQueryHeaders(req, what | 0x20000000, None, ctypes.byref(v), ctypes.byref(n), None)
            return v.value if ok else None
        res.status = number(19) or 0
        size = number(5)
        if size is not None:
            res.headers["Content-Length"] = str(size)
        if not 200 <= res.status < 300:
            raise urllib.error.HTTPError(url, res.status, "winhttp", res.headers, None)
        return res
    except BaseException:
        res.close()
        raise
