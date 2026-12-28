#!/usr/bin/env python3
"""
서버에 올릴 코드를 '서명'하는 개발자용 도구 (표준 라이브러리만)
================================================================

실행파일(exe)에는 '공개 열쇠'만 들어가고, 실제 코드는 서버에 둔다.
exe 는 서버에서 받은 코드의 서명이 '내 비밀 열쇠로 만든 것'일 때만 실행한다
(app/remote.py 가 확인). 그래서 누가 서버 파일을 바꿔치기해도 서명이 안 맞으면 실행되지 않는다.

RSA(PKCS#1 v1.5 · SHA-256). 비밀 열쇠(d)는 네 컴퓨터에만 두고 저장소에 올리지 마라.

사용
  python tools/codesign.py genkey > signing_key.json      # 열쇠 한 쌍 만들기(비밀 d 포함) · 공개 n 은 따로 출력
  python tools/codesign.py sign app/backup.py signing_key.json > backup.json   # 서버(Storage)에 올릴 파일
  python tools/codesign.py verify app/backup.py backup.json 0x<n>              # 확인(개발용)
"""

import base64
import hashlib
import json
import secrets
import sys

_DER_SHA256 = bytes.fromhex("3031300d060960864801650304020105000420")   # SHA-256 DigestInfo 앞부분


def _is_prime(n, rounds=24):
    if n < 2:
        return False
    for p in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37):
        if n % p == 0:
            return n == p
    d, r = n - 1, 0
    while d % 2 == 0:
        d //= 2
        r += 1
    for _ in range(rounds):
        a = 2 + secrets.randbelow(n - 3)
        x = pow(a, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(r - 1):
            x = x * x % n
            if x == n - 1:
                break
        else:
            return False
    return True


def _prime(bits):
    while True:
        n = secrets.randbits(bits) | (1 << (bits - 1)) | 1
        if _is_prime(n):
            return n


def genkey(bits=2048):
    """RSA 열쇠 한 쌍. {'n','e','d'} — n·e 는 공개, d 는 비밀."""
    e = 65537
    while True:
        p, q = _prime(bits // 2), _prime(bits - bits // 2)
        if p == q:
            continue
        phi = (p - 1) * (q - 1)
        if phi % e == 0:
            continue
        return {"n": p * q, "e": e, "d": pow(e, -1, phi)}


def _em(data, k):
    t = _DER_SHA256 + hashlib.sha256(data).digest()
    return b"\x00\x01" + b"\xff" * (k - 3 - len(t)) + b"\x00" + t


def sign(key, data):
    n, d = key["n"], key["d"]
    k = (n.bit_length() + 7) // 8
    return pow(int.from_bytes(_em(data, k), "big"), d, n).to_bytes(k, "big")


def verify(n, e, data, sig):
    k = (n.bit_length() + 7) // 8
    if len(sig) != k:
        return False
    try:
        return pow(int.from_bytes(sig, "big"), e, n).to_bytes(k, "big") == _em(data, k)
    except Exception:
        return False


def _bundle(path, key):
    with open(path, "rb") as f:
        raw = f.read()
    return {"code": raw.decode("utf-8"), "sig": base64.b64encode(sign(key, raw)).decode("ascii")}


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "genkey":
        key = genkey(int(argv[2]) if len(argv) > 2 else 2048)
        sys.stderr.write("공개 n (app/remote.py 의 PUBKEY_N 에 넣기):\n0x%x\n" % key["n"])
        print(json.dumps(key))
    elif cmd == "sign" and len(argv) >= 4:
        key = json.load(open(argv[3], encoding="utf-8"))
        print(json.dumps(_bundle(argv[2], key), ensure_ascii=False))
    elif cmd == "verify" and len(argv) >= 5:
        b = json.load(open(argv[3], encoding="utf-8"))
        n = int(argv[4], 0)
        ok = verify(n, 65537, b["code"].encode("utf-8"), base64.b64decode(b["sig"]))
        print("서명 확인:", "OK" if ok else "틀림")
        sys.exit(0 if ok else 1)
    else:
        print(__doc__)
        sys.exit(2)


if __name__ == "__main__":
    main(sys.argv)
