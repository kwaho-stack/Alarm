#!/usr/bin/env python3
"""
한국 공휴일 표(app/kr_holidays.json) 생성 — 빌드 때 한 번 실행.

exe 에 holidays 라이브러리(전 세계 데이터 13MB)를 통째로 넣지 않고,
필요한 한국 공휴일만 미리 계산해 작은 JSON 으로 동봉한다.

    pip install holidays
    python tools/gen_holidays.py            # 올해-1 ~ 올해+10
"""

import datetime as dt
import json
import sys
from pathlib import Path

import holidays

OUT = Path(__file__).resolve().parent.parent / "app" / "kr_holidays.json"


def main():
    this = dt.date.today().year
    years = list(range(this - 1, this + 11))
    kr = holidays.KR(years=years, language="ko")
    data = {d.isoformat(): name for d, name in sorted(kr.items())}
    payload = {"generated": dt.date.today().isoformat(), "years": [years[0], years[-1]], "holidays": data}
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"{OUT}: {len(data)} days, {years[0]}-{years[-1]}", file=sys.stderr)


if __name__ == "__main__":
    main()
