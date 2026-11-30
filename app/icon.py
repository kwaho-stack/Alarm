#!/usr/bin/env python3
"""
앱 아이콘(이펙터 페달 모양)을 PIL 로 직접 그린다 — 바이너리 에셋 없이
트레이 아이콘과 exe 아이콘(.ico)을 같은 그림으로 만든다.

    python app/icon.py build/overdrive.ico   # exe 빌드용 ico 생성
"""

import sys


def make_icon(size=256, lit=True):
    from PIL import Image, ImageDraw

    s = size / 256.0
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    def box(x0, y0, x1, y1):
        return [round(x0 * s), round(y0 * s), round(x1 * s), round(y1 * s)]

    # 몸체(보라 아노다이징) + 아래 그림자
    d.rounded_rectangle(box(34, 16, 222, 246), radius=round(30 * s), fill=(42, 26, 92, 255))
    d.rounded_rectangle(box(30, 10, 226, 238), radius=round(30 * s), fill=(120, 87, 245, 255))
    d.rounded_rectangle(box(42, 22, 214, 226), radius=round(22 * s), fill=(139, 109, 255, 255))

    # 노브 두 개
    for cx in (88, 168):
        d.ellipse(box(cx - 24, 46, cx + 24, 94), fill=(24, 22, 32, 255))
        d.ellipse(box(cx - 18, 52, cx + 18, 88), fill=(48, 45, 60, 255))
        d.line(box(cx, 70, cx, 52), fill=(245, 242, 255, 255), width=max(1, round(5 * s)))

    # LED
    led = (255, 64, 64, 255) if lit else (90, 30, 40, 255)
    if lit:
        d.ellipse(box(112, 106, 144, 138), fill=(255, 90, 90, 90))
    d.ellipse(box(118, 112, 138, 132), fill=led)

    # 풋스위치(크롬)
    d.ellipse(box(84, 148, 172, 236 - 6), fill=(70, 70, 82, 255))
    d.ellipse(box(92, 154, 164, 222), fill=(205, 208, 218, 255))
    d.ellipse(box(104, 166, 152, 210), fill=(238, 240, 246, 255))
    return img


def save_ico(path):
    img = make_icon(256)
    img.save(path, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "overdrive.ico"
    save_ico(out)
    print("saved", out)
