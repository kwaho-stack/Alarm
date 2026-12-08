#!/usr/bin/env python3
"""
앱 아이콘(보라 그라데이션 둥근 사각형 — 안드로이드 앱 아이콘과 같은 모양)을 PIL 로 직접 그린다.
바이너리 에셋 없이 트레이 아이콘과 exe 아이콘(.ico)을 같은 그림으로 만든다.

    python app/icon.py build/otalarm.ico   # exe 빌드용 ico 생성
"""

import sys


def make_icon(size=256):
    from PIL import Image, ImageDraw

    S = 4 * size                      # 크게 그린 뒤 축소(안티에일리어싱)
    k = S / 128.0
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))

    # 배경: 대각선 그라데이션(#c9bcfb → #9b7cf2) 둥근 사각형
    grad = Image.new("RGBA", (S, S))
    gp = grad.load()
    c0, c1 = (201, 188, 251), (155, 124, 242)
    for y in range(S):
        for x in range(0, S, 4):
            t = (x + y) / (2 * S)
            col = tuple(round(c0[i] + (c1[i] - c0[i]) * t) for i in range(3)) + (255,)
            for dx in range(4):
                if x + dx < S:
                    gp[x + dx, y] = col
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle([4 * k, 4 * k, 124 * k, 124 * k], radius=30 * k, fill=255)
    img.paste(grad, (0, 0), mask)

    return img.resize((size, size), Image.LANCZOS)


def save_ico(path):
    img = make_icon(256)
    img.save(path, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "otalarm.ico"
    save_ico(out)
    print("saved", out)
