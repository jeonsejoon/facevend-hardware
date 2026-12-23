# facevend — 하드웨어 제어 모듈

얼굴 인식 스마트 자판기 **facevend** 의 **상품 배출(모터 제어)** 담당 모듈.
라즈베리파이에서 HTTP 서버로 동작하며, 키오스크 화면이 요청을 보내면 모터를 돌립니다.

**담당**: 2410 전세준
**연동 방법만 필요하다면** → [API.md](API.md)

> ### 🧑‍💻 소프트웨어 팀이라면 여기만 보시면 됩니다
>
> 1. **[client/facevend.js](client/facevend.js)** 를 프로젝트에 복사하세요. 그게 전부입니다.
> 2. **[client/example.html](client/example.html)** 에 동작하는 예제가 있습니다.
> 3. 자세한 응답 규격은 **[API.md](API.md)** 에 있습니다.
>
> ```js
> import { facevend } from "./facevend.js";
>
> await facevend.connect();               // 자판기 자동 탐색
> const r = await facevend.dispense(2);   // 2번 상품 배출
> if (r.ok)             표시("상품이 나왔습니다");
> else if (r.retryable) 표시(r.message);   // 결제 취소하지 말 것
> else                  표시(r.message);   // r.refund 면 환불
> ```
>
> 주소 탐색, `409`/`429` 재시도 규칙, 중복 클릭 차단이 모두 들어 있습니다.
> **아래 내용은 하드웨어를 만지는 사람을 위한 것입니다.**

---

## 1. 구조

    클라우드      웹 · 결제 · 회원 · 얼굴인식   (다른 팀원 담당)
       |
       v
    키오스크 화면 (브라우저)
       |  POST /dispense {"slot": 2}
       v
    라즈베리파이 — 하드웨어 서버   <- 이 저장소
       |
       v
    모터 4개

**책임 범위**: `POST /dispense` 를 받아 해당 슬롯의 모터를 정확히 돌리는 것.
**모르는 것**: 가격 · 회원 · 결제 · 화면 — 전부 다른 모듈 담당.

### 현재 상태

| 항목 | 상태 |
|---|---|
| HTTP 서버 + 보안 6겹 | 완료 |
| 슬롯 1~4 → 출력 매칭 | 검증 완료 (LED) |
| 자동 검증 15개 항목 | 전체 통과 |
| 서보 구동 | 외부 5V 전원 대기 |
| 연속회전 서보 + PCA9685 | 부품 대기 |

---

## 2. 빠른 시작

### 노트북 (하드웨어 없이)

모터 없이도 **실제와 완전히 동일한 API** 로 동작합니다.

    git clone https://github.com/jeonsejoon/facevend-hardware.git
    cd facevend-hardware
    python -m venv .venv
    source .venv/bin/activate        # 윈도우: .venv\Scripts\activate
    pip install -r requirements-dev.txt
    python hardware/server.py

시작 화면에 `배출 : MockDispenser` 가 나오면 정상입니다.

확인:

    curl -X POST "http://127.0.0.1:5001/dispense?slot=1"
    python3 tests/fake_kiosk.py      # 구매 흐름 체험
    python3 tests/verify.py          # 자동 검증

### 라즈베리파이

    python3 -m venv --system-site-packages .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    ./run.sh

`run.sh` 는 토큰이 들어 있어 저장소에 없습니다. 7장을 참고해 직접 만드세요.

---

## 3. 파일 설명

### hardware/ — 핵심 모듈

| 파일 | 역할 |
|---|---|
| `dispenser.py` | **모터 제어의 핵심.** 슬롯 번호를 받아 출력. 백엔드 5종 포함 |
| `io_panel.py` | 버튼 · 부저 · 상태 LED 제어 (선택) |
| `server.py` | **HTTP 서버.** 보안 · 속도제한 담당 |
| `__init__.py` | 파이썬 패키지 표시 (비어 있음) |

### 백엔드 5종 — 설정 한 줄로 전환

| 백엔드 | 동작 | 용도 |
|---|---|---|
| `mock` | 글자만 출력 | 노트북 개발 (저장소 기본값) |
| `led` | LED 깜빡임 | **현재** — 서보 전원 복구 전까지 |
| `servo` | 180도 왕복 (GPIO 직접) | SG90 등 |
| `coil` | 연속회전 (GPIO 직접) | 연속서보 1~2개 테스트 |
| `coil_pca` | 연속회전 (PCA9685) | **최종 형태** — 모터 4개 |

슬롯 → 핀 배정은 **모든 백엔드가 공유**합니다.
LED로 검증한 매칭이 서보에서도 그대로 적용되므로, **백엔드를 바꿔도 코드는 안 고칩니다.**

    from hardware.dispenser import create_dispenser

    d = create_dispenser()     # 설정을 읽어 알맞은 백엔드 선택
    ok = d.dispense(2)         # 2번 상품 배출. 성공하면 True
    d.close()                  # 정리 (반드시 호출)

하드웨어를 못 잡으면 에러로 죽지 않고 `mock` 으로 전환됩니다.
그래서 시작 화면의 `배출 :` 줄에서 실제 백엔드를 꼭 확인하세요.

### io_panel.py

    from hardware.io_panel import create_io_panel

    io = create_io_panel()
    slot = io.wait_for_button(timeout=10)
    io.beep_ok()
    io.set_led(True)
    io.close()

키오스크를 쓰게 되면서 물리 버튼은 선택 사항이 됐습니다.
안 쓰려면 설정에서 `io.buttons: {}` 로 비우면 됩니다.

### server.py — 요청 검사 순서

    1. 속도 제한   10초에 10회 초과        -> 429 (10초 차단)
    2. Origin      허용 목록에 없음        -> 403
    3. 토큰        X-Dispense-Token 불일치 -> 401
    4. 슬롯        1~4 외의 번호           -> 404
    5. 연결 확인   모터 미배정 슬롯        -> 503
    6. 동시 배출   이미 배출 중            -> 409
    7. 쿨다운      직전 배출 1.5초 미만    -> 429
       -> 모터 회전

### 엔드포인트

| 메서드 | 경로 | 설명 |
|---|---|---|
| GET | `/status` | 서버 상태 · 백엔드 · 보안 설정 |
| GET | `/slots` | 슬롯별 핀 · 채널 · 사용 가능 여부 |
| POST | `/dispense` | 상품 배출 |
| POST | `/beep` | 부저 |
| POST | `/stop` | 비상 정지 |

---

## 4. 설정 — config/hardware.yaml

| 항목 | 내용 |
|---|---|
| `backend` | 어떤 출력을 쓸지 |
| `slots` | 슬롯 4개의 핀 · 채널 · 각도 · 동작 시간 |
| `servo` | 180도 서보의 펄스 범위 |
| `coil` | 연속회전 서보의 정지점 · 속도 |
| `io` | 버튼 / 부저 / 상태 LED 핀 |
| `server` | 포트 · CORS 허용 주소 · 속도 제한 · 쿨다운 |

저장소 기본값은 `mock` 입니다. 누가 clone해도 노트북에서 바로 돌아가게 하려고요.
라즈베리파이에서는 **환경변수가 설정 파일보다 우선**합니다.

| 환경변수 | 역할 |
|---|---|
| `FACEVEND_BACKEND` | 배출 백엔드 (`led`, `servo`, `coil_pca`) |
| `FACEVEND_IO` | 패널 백엔드 (`gpio` / `mock`) |
| `FACEVEND_TOKEN` | API 인증 토큰. 비워두면 인증 끔 |

이 구조 덕분에 노트북과 파이에서 설정 파일 충돌이 생기지 않습니다.

---

## 5. 도구와 테스트

### tools/ — 진단 · 검증 도구

| 파일 | 용도 | 언제 쓰나 |
|---|---|---|
| `slot_check.py` | 슬롯 → 출력 매칭 확인 (번호 입력) | 핀 배정을 바꿨을 때 |
| `led_demo.py` | 시각 확인. 터미널 패널과 출력 동기화 | 매칭을 눈으로 증명할 때 |
| `find_pulse.py` | 서보 펄스 폭 한계 측정 | 새 서보를 샀을 때 |
| `calibrate_coil.py` | 연속회전 서보 정지점 · 1회전 시간 | 연속서보 도착 후 |
| `check_wiring.py` | 배선 종합 진단 | 배선을 바꿨을 때 |
| `button_monitor.py` | 버튼 입력 실시간 감시 | 어느 핀이 반응하는지 확인 |

실행:

    FACEVEND_BACKEND=led python3 tools/slot_check.py
    FACEVEND_BACKEND=led python3 tools/led_demo.py
    python3 tools/find_pulse.py
    python3 tools/calibrate_coil.py
    python3 tools/check_wiring.py
    python3 tools/button_monitor.py

`find_pulse.py` 가 1초 후 자동으로 힘을 빼는 이유: 한계를 넘는 펄스로 서보가
계속 밀리면 기어가 갈려 나갑니다.

### tests/

| 파일 | 용도 |
|---|---|
| `verify.py` | **자동 검증.** API와 보안 15개 항목 일괄 점검 |
| `test_page.html` | 브라우저에서 배출 테스트. 버튼 4개 + 로그 |
| `fake_kiosk.py` | 키오스크 역할 흉내. 잔액 · 가격 · 환불 포함 |
| `test_dispenser.py` | 배출 모듈 단위 테스트 |
| `test_led.py`, `slot_test.py` | LED 기초 동작 |
| `test_servo.py`, `test_angle.py` | 서보 각도 테스트 |
| `servo_360.py`, `servo_center.py`, `servo_type.py` | 서보 종류 판별 (탐색 과정) |

---

## 6. 검증

### 자동 검증

    ./run.sh                                        # 창 1
    FACEVEND_TOKEN="<토큰>" python3 tests/verify.py  # 창 2

점검 항목 15개:

| 분류 | 항목 |
|---|---|
| 연결 | `/status` 응답 |
| 슬롯 | `/slots` 응답, 사용 가능 슬롯 존재 |
| 인증 | 잘못된 토큰 → 401, 토큰 없음 → 401 |
| Origin | 미허용 → 403, 허용 → CORS 헤더 |
| 슬롯 검증 | 없는 슬롯 → 404, 비정수 → 400, 미연결 → 503 |
| 배출 | 정상 → 200 |
| 동시성 | 동시 2건 → 하나는 409 |
| 쿨다운 | 재요청 → 429 + `Retry-After` |
| 속도 제한 | 초과 → 429, 해제 후 복귀 |

**최근 결과 (2026-12-22): 통과 15 · 실패 0 · 건너뜀 1**

1~2분 걸립니다. 속도 제한을 일부러 건드렸다가 해제를 기다리기 때문입니다.

다른 기기에서 실행:

    python3 tests/verify.py http://user10.local:5001

### 시각 검증

    FACEVEND_BACKEND=led python3 tools/led_demo.py

터미널에 슬롯 패널이 그려지고, 켜진 칸과 실제 출력이 동기화됩니다.
화면의 채워진 칸과 실제 LED가 일치하면 매칭 검증 완료입니다.

### 브라우저 검증

    cd tests && python3 -m http.server 8000
    DISPLAY=:0 chromium http://localhost:8000/test_page.html

---

## 7. 실행 스크립트

`run.sh` 는 토큰이 들어 있어 저장소에 포함되지 않습니다. 파이에서 직접 만드세요.
내용은 다음과 같습니다.

- `cd "$(dirname "$0")"` 로 저장소 폴더로 이동
- 이전 서버를 `pkill -f "hardware/server.py"` 로 정리 (GPIO busy 방지)
- `./run.sh stop` 이면 종료만 하고 끝
- `source .venv/bin/activate`
- `FACEVEND_BACKEND`, `FACEVEND_IO`, `FACEVEND_TOKEN` 을 export
- `exec python3 hardware/server.py`

만든 뒤:

    chmod +x run.sh
    echo "run.sh" >> .gitignore

사용:

    ./run.sh          # 시작 (이전 서버 자동 종료)
    ./run.sh stop     # 종료만

`./run.sh` 가 이전 서버를 먼저 정리하므로 `GPIO busy` 나
`Address already in use` 가 생기지 않습니다.

---

## 8. 배선

### 현재 — LED 4개로 슬롯 매칭 검증 완료

| 슬롯 | 핀 | 비고 |
|---|---|---|
| 1 | `GPIO17` | 검증 완료 |
| 2 | `GPIO27` | 검증 완료 |
| 3 | `GPIO22` | 검증 완료 |
| 4 | `GPIO4` | 부팅 시 희미하게 켜짐 (내부 풀업) |

LED 연결: `GPIO` → 저항 220옴 → LED 긴다리, LED 짧은다리 → `GND`

| 그 외 | 연결 |
|---|---|
| 상태 LED | `GPIO26` → 저항 220옴 → `GND` |
| 부저 | `GPIO16` (선택) |
| 버튼 1~4 | `GPIO5`, `GPIO6`, `GPIO13`, `GPIO19` (내부 풀업, 저항 불필요) |

**파이의 `5V0` 핀은 사용 불가입니다.** 2026-12-21 사고로 2칸 모두 손상.
부록을 참고하세요.

### 서보 연결 (외부 전원 도착 후)

    외부 5V 3A (+) --> (+) 레일 --> 서보 빨강
    외부 5V 3A (-) --> (-) 레일 --> 서보 갈색
                    +-> 파이 GND          <- 반드시 연결!

    파이 GPIO17/27/22/4 --> 서보 주황 (신호)

### 최종 (모터 4개 + PCA9685)

    5V 3A SMPS (+) --> PCA9685 V+      (모터 전원)
    5V 3A SMPS (-) --> PCA9685 GND
                    +-> 파이 GND        <- 반드시 연결!

    파이 3V3        --> PCA9685 VCC     (로직 전원)
    파이 GPIO2 SDA  --> PCA9685 SDA
    파이 GPIO3 SCL  --> PCA9685 SCL

모터 4개를 파이의 5V 핀에서 뽑으면 안 됩니다. 1A 이상을 쓰므로
전압이 떨어져 파이가 재부팅됩니다.

외부 전원의 GND는 파이 GND와 반드시 연결해야 합니다.
안 묶으면 신호의 기준점이 달라 동작하지 않습니다.

### 전류 참고

| 항목 | 값 |
|---|---|
| GPIO 핀 1개 한계 | 16mA |
| GPIO 전체 합 한계 | 50mA |
| LED | 10mA |
| 서보 1개 (동작 중) | 100~250mA |
| 서보 1개 (걸렸을 때) | 최대 700mA |

### 배선 기본 규칙

1. 전기는 고리다 — 나갔으면 돌아와야 한다. 모든 부품에 `GND` 가 필요하다.
2. `GPIO` 만 제어 가능. `3V3` · `5V0` · `GND` 는 항상 고정.
3. 브레드보드 가로 5칸은 연결, 중앙 홈을 넘으면 끊김. 레일은 가로로 전부 연결.
4. LED는 저항 필수, 서보 · 버튼은 불필요.
5. `5V` 를 `GPIO` 에 넣지 말 것 — 핀이 영구 손상된다.
6. **배선은 반드시 전원을 뽑고 한다.**

---

## 9. 캘리브레이션 기록

| 서보 | 측정일 | 측정 결과 | 설정값 |
|---|---|---|---|
| TowerPro SG90 #1 | 2026-12-21 | 590~2400us = 0~180도 | `min_pulse: 600`, `max_pulse: 2400` |

운영 각도는 `rest: 5` / `push: 175` — 양 끝에서 5도 여유를 둡니다.
끝까지 보내면 물리적 한계에 부딪혀 "우웅" 소리가 나고 기어가 상합니다.

서보는 개체마다 편차가 있습니다. 새 서보를 쓰면 `find_pulse.py` 로 다시 측정하고
이 표를 갱신하세요.

---

## 10. 부품 교체 절차 (연속회전 서보 도착 후)

    pip install adafruit-circuitpython-pca9685 adafruit-circuitpython-motor
    i2cdetect -y 1                      # PCA9685가 0x40 에 보여야 함
    python3 tools/calibrate_coil.py     # 정지점과 1회전 시간 측정

설정에서 2군데만 수정합니다.

- `backend: coil_pca` (또는 `run.sh` 의 `FACEVEND_BACKEND`)
- `coil.stop_us` 를 측정값으로 교체

`slots` 의 `channel` 은 이미 0~3으로 배정돼 있습니다.
`dispenser.py`, `io_panel.py`, `server.py` 는 한 글자도 안 고칩니다.

**주의**: 연속회전 서보는 위치를 모릅니다. 180도 서보와 달리
"몇 바퀴 돌았는지" 피드백이 없어 `run_time` 으로 추정할 뿐입니다.
상품 무게에 따라 0개 또는 2개가 나올 수 있습니다.
정확도가 필요하면 TCRT5000 적외선 센서(약 2,000원)를 배출구에 달아
상품이 지나가면 즉시 멈추도록 하는 것이 확실합니다.

---

## 11. 문제 해결

| 증상 | 원인 | 해결 |
|---|---|---|
| `GPIO busy` | 이전 서버가 GPIO를 잡고 있음 | `./run.sh stop` |
| `Address already in use` | 포트 5001 사용 중 | `./run.sh stop` |
| 시작 화면에 `MockDispenser` | 하드웨어를 못 잡아 mock 전환 | 이전 서버 종료 후 재시작 |
| 출력이 안 됨 | 백엔드가 mock 이거나 핀이 다름 | 시작 화면의 `배출 :` 과 슬롯표 확인 |
| 서보가 끝에서 "우웅" | `push` 각도가 한계를 넘음 | `push` 를 165~170으로 낮춤 |
| `PWMSoftwareFallback` 경고 | 소프트웨어 PWM 사용 중 | 무해. PCA9685를 쓰면 사라짐 |
| 부팅 시 LED 희미하게 켜짐 | `GPIO0~8` 은 내부 풀업 | 정상. `config.txt` 에 `gpio=4,17,22,27=op,dl` |
| 응답 401 | 토큰 불일치 | `FACEVEND_TOKEN` 과 요청 헤더 확인 |
| 응답 403 | 주소가 허용 목록에 없음 | `server.allowed_origins` 에 추가 |
| 응답 429 | 속도 제한 또는 쿨다운 | `Retry-After` 초만큼 대기 |
| 응답 503 | 그 슬롯에 모터가 배정되지 않음 | `config` 의 `slots` 확인 |
| `slot(정수)이 필요합니다` | JSON 본문이 깨짐 | `cmd` 사용, 또는 `?slot=1` 형태 |
| `UnicodeEncodeError: latin-1` | HTTP 헤더에 한글 | 헤더는 ASCII만. 본문은 UTF-8 가능 |
| 브라우저 Mixed Content 차단 | HTTPS 페이지에서 HTTP 호출 | 키오스크를 `http://localhost:...` 로 |
| WSL에서 `.local` 안 됨 | WSL은 mDNS 미지원 | IP 사용 또는 `libnss-mdns` 설치 |
| 노트북에서 연결 안 됨 | 다른 와이파이 / 기기 간 통신 차단 | 같은 와이파이 확인, 안 되면 핫스팟 |
| 한글이 `\ubc88` 로 보임 | JSON 표준 표기 | 정상. 브라우저는 제대로 읽음 |

---

## 12. 보안

| 계층 | 내용 |
|---|---|
| 토큰 인증 | `X-Dispense-Token` 헤더. 코드가 아닌 환경변수로 관리 |
| Origin 검증 | 허용 목록을 서버에서 직접 확인 |
| 속도 제한 | IP당 10초에 10회. 초과 시 10초 차단 |
| 배출 쿨다운 | 1.5초. DoS 방지 겸 모터 과열 방지 |
| 동시 배출 차단 | 중복 요청으로 상품이 여러 개 나가는 것 방지 |
| 미연결 슬롯 거절 | 503 |

CORS는 브라우저가 자발적으로 지키는 규약입니다. `curl` 같은 클라이언트는
무시하므로, 서버에서도 Origin을 직접 검증하도록 이중으로 구현했습니다.

### 알려진 한계

키오스크 앞에서 브라우저 개발자도구(F12)를 열면 결제를 건너뛰고
배출을 호출할 수 있습니다. 토큰을 써도 브라우저 안에 있으면 보이므로
근본적으로 막기 어렵습니다.

완화 방법: 크롬 `--kiosk` 모드로 F12 · 주소창 차단, 물리 키보드 미연결,
배출 로그 기록.

### 비밀값 관리 규칙

- 토큰 · 키는 절대 코드에 적지 않습니다. 환경변수만 사용합니다.
- `run.sh`, `.env` 는 `.gitignore` 에 등록되어 있습니다.
- 커밋 전 `git status` 로 올라갈 파일을 확인하세요.

---

## 13. 남은 작업

- [ ] **5V 3A 외부 전원 구입 및 배선** — 서보 복구의 유일한 차단 요소
- [ ] 브레드보드 교체 (사고로 손상)
- [ ] 연속회전 서보 + PCA9685 연결 및 캘리브레이션
- [ ] 부팅 시 자동 실행 (systemd)
- [ ] 크롬 키오스크 모드 설정
- [ ] 학교 와이파이 현장 연결 테스트
- [ ] 슬롯 ↔ 상품 매칭 확정 (팀 합의 필요)

---

## 팀

| 학번 | 이름 | 역할 |
|---|---|---|
| 2310 | 이찬진 | 총괄 · 백엔드/DB |
| 2309 | 이진서 | 프론트엔드 (키오스크 UI) |
| 2105 | 김성주 | 얼굴 인식 |
| 2407 | 유휘영 | 하드웨어 설계 · 제작 |
| 2203 | 김재경 | 클라우드 · 결제 |
| **2410** | **전세준** | **보안 점검 · 발표자료 · 하드웨어 제어** |

## 관련 문서

| 문서 | 대상 |
|---|---|
| [API.md](API.md) | 소프트웨어 팀 — 연동 방법 |
| 이 문서 | 코드를 고칠 사람 |

---

## 부록 — 사고 기록 (2026-12-21)

### 발생

서보 3개를 연결하던 중, **전원이 켜진 상태에서 배선**하다 합선 발생.
연기 발생 후 즉시 차단. 화재는 없었음.

### 피해

| 부품 | 상태 |
|---|---|
| 서보 1개 | 소손 (폐기) |
| 파이 `5V0` 2칸 | 모두 사용 불가 |
| 브레드보드 상단 | 접점 용융 — 교체 필요 |
| `GND`, `GPIO` | 이상 없음 |
| 라즈베리 파이 본체 | 정상 (USB-C 입력 퓨즈가 보호) |

### 원인

전원 인가 상태에서 핀을 꽂다 `5V` ↔ `GND` 단락.
서보 극성 반대 연결 가능성도 있음.

### 조치

1. 슬롯 핀을 왼쪽 줄로 이전 (`GPIO17`, `27`, `22`, `4`)
2. 모터 전원은 외부 5V SMPS로 분리 — 파이 `5V0` 미사용
3. 검증을 LED 백엔드로 대체 (`FACEVEND_BACKEND=led`) → 매칭 검증 완료

### 교훈

- 배선은 반드시 전원을 뽑고 한다
- 서보 4개는 애초에 파이 전원으로 불가 — 전원 분리가 올바른 설계였다
- 멀티미터로 켜기 전 단락 확인 (+ 와 - 도통 테스트)
- 부품은 하나씩 늘려가며 검증한다
- 백엔드 추상화 덕분에 모터 없이도 개발을 계속할 수 있었다
