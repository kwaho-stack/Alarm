#!/usr/bin/env python3
"""웹(핸드폰) 캘린더 배포 폴더 만들기: web/ + 데스크톱과 같은 글꼴·로고·공휴일 표 → web/dist/"""
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")
DIST = os.path.join(WEB, "dist")


def main():
    shutil.rmtree(DIST, ignore_errors=True)
    os.makedirs(DIST)
    for name in os.listdir(WEB):
        src = os.path.join(WEB, name)
        if os.path.isfile(src):
            shutil.copy2(src, DIST)
    shutil.copytree(os.path.join(ROOT, "app", "ui", "fonts"), os.path.join(DIST, "fonts"))
    shutil.copy2(os.path.join(ROOT, "app", "ui", "logo-mark.svg"), DIST)
    shutil.copy2(os.path.join(ROOT, "app", "kr_holidays.json"), DIST)
    print("web/dist 준비 완료")


if __name__ == "__main__":
    main()
