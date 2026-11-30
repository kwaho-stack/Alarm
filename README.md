# OVERDRIVE — 초과근무 알리미

일렉기타 이펙터(디스토션 페달) 컨셉의 윈도우 상주 프로그램입니다.
[for-officer(폼이)](https://github.com/kwaho-stack/for-officer)와 같은 구조(pywebview + 트레이 + 자동시작)와
같은 브랜드 보라(#8b6dff)·Pretendard 글꼴을 쓰고, 화면은 보라 아노다이징 케이스 위에
LCD·노브·배트 토글·풋스위치를 올린 형태입니다. 토글을 누르면 '똑딱' 소리가 납니다(하단 CLICK SFX 로 끄기).

## 동작

| 항목 | 내용 |
|------|------|
| 창 | 420×800 세로 창(메신저 크기). 크기 고정이라 **최대화 불가** |
| 닫기(X) | 종료되지 않고 **트레이로 내려감**. 트레이 아이콘 클릭 → 다시 열기, 우클릭 → 알람 테스트/종료 |
| 자동 실행 | 로그인 시 트레이로 자동 시작(`HKCU\…\Run`). 하단 **AUTO START** 로 끄고 켬(exe 에서만 등록) |
| 중복 실행 | 이미 켜져 있으면 새로 뜨지 않고 기존 창을 띄움 |

### CH 1 · 야근 알람

- **평일(월~금)**: 18~23시 중 **토글을 올린 시각**의 지정 분(기본 **05분**)에
  - 윈도우 알림 **'초과근무 기록 할 시간입니다!'**
  - `http://98.4.1.67:8001/sso/passni21/user/sso_redirect.jsp?app_id=nexin` 페이지 열기(기본 브라우저)
- **주말(토·일)**: 프로그램이 켜져 있으면 주말용으로 정해 둔 시각(0~23시 선택, 기본 18~23시 05분)에 똑같이 동작
- 상단 슬라이드 스위치로 **평일/주말 설정 전환**, 오늘 해당하는 쪽에 `TODAY` 표시
- **노브**: 드래그·휠·방향키로 분 조절, 아래 LCD 에 직접 입력도 가능
- **풋스위치**: 평일/주말 알람 전체 켜기·끄기(BYPASS)
- **TEST**: 지금 바로 알림 + 페이지 열기
- **URL**: 열 페이지 주소 변경
- PC 가 잠자기였다가 깨어나도 지정 시각 후 10분 안이면 한 번 울림. 같은 시각은 하루 한 번만

### CH 2 · 키 비활성화

for-officer 의 키 비활성화 기능을 그대로 옮겼습니다(`app/keylock.py`).
NumLock 항상 켜짐 / CapsLock·ScrollLock 항상 꺼짐 / Insert·F1 비활성화.

## 받기 (빌드 없이)

푸시하면 GitHub Actions 가 `Overdrive.exe` 를 빌드합니다.
저장소 **Actions → Build Windows EXE → 최근 실행 → Artifacts → `Overdrive-windows`** 에서 내려받아 실행하세요.
최초 실행 시 SmartScreen 경고가 뜨면 **추가 정보 → 실행**.

## 직접 실행/빌드 (Windows)

```powershell
py -m pip install -r requirements.txt
py app\main.py                                  # 개발 실행
py app\icon.py build\overdrive.ico              # exe 아이콘 생성(선택)
py -m PyInstaller --noconfirm overdrive.spec    # → dist\Overdrive.exe
```

`app/ui/index.html` 을 브라우저로 직접 열면 화면만 미리 볼 수 있습니다(알림·키 잠금은 동작 안 함).

## 구조

```
app/
├── main.py         # 창·트레이·자동시작·단일 인스턴스·JS API
├── scheduler.py    # 평일/주말 알람 시각 계산 + 백그라운드 스레드
├── keylock.py      # 특수키 잠금(for-officer 동일)
├── icon.py         # 페달 모양 아이콘(PIL로 그림, 트레이 + exe)
└── ui/             # index.html · style.css · app.js
tests/test_scheduler.py
overdrive.spec
.github/workflows/build-windows.yml
```

설정은 `%LOCALAPPDATA%\Overdrive\` 의 `config.json`(알람), `keylock.json`(키 잠금)에 저장됩니다.
