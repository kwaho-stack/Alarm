# 곁두리 데스크 — 초과근무 기록 알람

초과근무 기록 시간을 알려 주는 윈도우 상주 프로그램입니다.
[for-officer(폼이)](https://github.com/kwaho-stack/for-officer)와 같은 구조(pywebview + 트레이 + 자동시작)와
같은 디자인(사이드바 · 홈 히어로 · 보라 #8b6dff · Pretendard)을 사용합니다.

## 화면

- **왼쪽 메뉴**: `초과근무 기록 알람`, `키 비활성화` 두 개뿐
- **초과근무 기록 알람**
  - 인사말 + 오늘 날짜 + 오늘은 **평일**입니다 / 오늘은 **휴일**입니다
  - 인사말은 처음엔 `안녕하세요 👋`, 트레이로 내렸다 다시 열면 5개 문구(안녕하세요 👋 · 반갑습니다 👋 · 기지개 한번 켜봐요 🧘‍♀️ · 무엇이든 시켜보세요 🦾 · 물 한 잔 마셔요 💧) 중 하나로 바뀌어 있음
  - 문구: *매 시각 자동으로 인사랑 페이지를 오픈합니다.* (평일 18시~다음 날 08시, 휴일 매 시각) + 켜기/끄기 토글
  - 세 번째 박스: 이번 달 초과근무 가능 시간 = (오늘~월말 남은 날 − 둘째·넷째 금요일) × 4시간
  - 자동으로 작동하면 카드 아래에 `18:05 작동 완료` 처럼 표시(그날 마지막 작동 시각)
  - **인사랑 열기** 버튼으로 바로 열기
  - 설정은 **작동 시간(분)** 하나(기본 05분, `− / +` 또는 직접 입력)
- **키 비활성화**: for-officer 그대로 (NumLock 항상 켜짐 / CapsLock·ScrollLock 항상 꺼짐 / Insert·F1 비활성화)

## 최초 1회 비밀번호

- 처음 실행할 때 한 번만 비밀번호를 묻습니다. 맞으면 이 PC 에서는 다시 묻지 않습니다(자동 실행 포함).
- 인증 전에는 알람·키 비활성화·트레이·자동 실행이 모두 꺼져 있습니다.
- 비밀번호 원문은 저장하지 않고 해시값만 코드(`app/auth.py`)에 있습니다.
- 인증 기록(`%LOCALAPPDATA%\OTAlarm\activation.json`)은 PC 고유값에 묶여 있어 다른 PC 로 복사하면 무효입니다.
- 다시 묻게 하려면 위 `activation.json` 을 지우면 됩니다.

## 동작

| 항목 | 내용 |
|------|------|
| 알람 | 윈도우 알림 **'초과근무 기록 할 시간입니다!'** + 초과근무 페이지 열기(기본 브라우저) |
| 휴일 판단 | 토·일 + 한국 공휴일(대체공휴일 포함). 노동절은 공무원 근무일이라 평일로 봄 |
| 창 | 기본 1076×720. 네 가장자리·모서리로 크기 조절(가로 **960까지**, 세로 720 이상), 최대화/복구 버튼·맨 윗줄 더블클릭 최대화, Win+←/→ 화면 절반 붙이기. 테두리·그림자는 Windows 표준(활성 창 강조색). 박스는 610px 고정, 세로줄~오른쪽 끝 가운데 정렬 |
| 업데이트 | 왼쪽 아래 톱니바퀴 → 설정. 빌드 성공 시 GitHub 릴리스(`v1.0.<빌드번호>`)에 exe 가 올라가고, 프로그램이 새 버전을 확인·내려받아(SHA-256 확인) 같은 자리에서 바꾼 뒤 다시 실행 |
| 닫기(X) | 종료되지 않고 **트레이로 내려감**. 트레이 아이콘 → 열기 / 알람 테스트 / 종료 |
| 자동 실행 | Windows 로그인 시 트레이로 자동 시작 |
| 놓친 알람 | PC 가 잠자기였다가 깨어나도 지정 시각 후 10분 안이면 한 번 울림 |

## 받기 (빌드 없이)

푸시하면 GitHub Actions 가 `OTAlarm.exe` 를 빌드합니다.
저장소 **Actions → Build Windows EXE → 최근 실행 → Artifacts → `OTAlarm-windows`** 에서 내려받아 실행하세요.
최초 실행 시 SmartScreen 경고가 뜨면 **추가 정보 → 실행**.

## 직접 실행/빌드 (Windows)

```powershell
py -m pip install -r requirements.txt
py app\main.py                                 # 개발 실행
py app\icon.py build\otalarm.ico               # exe 아이콘 생성(선택)
# 창 크기 조절 도우미(없으면 크기 고정 창으로 동작)
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /target:library /out:app\framehelper.dll /r:System.Windows.Forms.dll /r:System.Drawing.dll app\framehelper.cs
py -m PyInstaller --noconfirm otalarm.spec     # → dist\OTAlarm.exe
```

## 구조

```
app/
├── main.py         # 창·트레이·자동시작·단일 인스턴스·JS API
├── scheduler.py    # 평일/휴일 판단 + 알람 시각 계산 + 백그라운드 스레드
├── updater.py      # 프로그램 안 업데이트(GitHub 릴리스 확인·내려받기·교체·재시작)
├── keylock.py      # 특수키 잠금(for-officer 동일 기능, 화면과 분리된 별도 프로세스에서 동작)
├── framehelper.cs  # 창 도우미(C#): 제목줄 없는 창의 크기 조절·최대화·창 끌기·최소화 애니메이션
├── icon.py         # 알람시계 아이콘(트레이 + exe)
└── ui/             # index.html · style.css · app.js · logo-mark.svg
tests/test_scheduler.py
otalarm.spec
.github/workflows/build-windows.yml
```

설정은 `%LOCALAPPDATA%\OTAlarm\` 에 저장됩니다(`config.json` 작동 시간(분), `keylock.json` 키 잠금).
창이 2초 넘게 '응답 없음'이 되면 그 순간 상태가 같은 폴더의 `hang.log`(파이썬)·`hang-native.log`(창 스레드, .NET)에 남습니다(원인 확인용).
글꼴(Pretendard·Wanted Sans·고운바탕, OFL)은 `app/ui/fonts/` 에 들어 있어 인터넷 없이 표시됩니다.
