# facevend 하드웨어 API

키오스크 화면에서 상품 배출을 요청하는 방법입니다.
**이 문서만 보면 연동할 수 있습니다.**

---

## 주소

http://user10.local:5001

`user10.local` 은 라즈베리파이의 호스트명입니다. **IP가 바뀌어도 그대로 동작**합니다.
맥과 윈도우 10 이상에서 기본 지원됩니다.

> **키오스크 기기와 라즈베리파이가 같은 와이파이에 있어야 합니다.**

노트북에서 mock으로 테스트할 때는 `http://127.0.0.1:5001` 입니다.

---

## 인증

모든 요청에 토큰 헤더가 필요합니다.

X-Dispense-Token: <담당자에게 문의>

> 토큰은 저장소에 없습니다. 하드웨어 담당(2410)에게 따로 받으세요.
> mock 모드(노트북)에서는 토큰 없이도 동작합니다.

---

## POST /dispense

상품 배출.

**요청**
```json
{"slot": 2}
slot 은 1~4 정수. 쿼리 형태(?slot=2)도 받습니다.

응답

┌──────┬──────────────────────────────┬───────────────────────────┐
│ 코드 │             내용             │      화면에서 할 일       │
├──────┼──────────────────────────────┼───────────────────────────┤
│ 200  │ {"ok": true, "slot": 2}      │ "상품이 나왔습니다"       │
├──────┼──────────────────────────────┼───────────────────────────┤
│ 409  │ {"ok": false, "error": "배출 │ 재시도 금지. "잠시만      │
│      │  중입니다"}                  │ 기다려 주세요"            │
├──────┼──────────────────────────────┼───────────────────────────┤
│ 429  │ 요청이 너무 잦음             │ Retry-After 초만큼 기다린 │
│      │                              │  뒤 재시도                │
├──────┼──────────────────────────────┼───────────────────────────┤
│ 500  │ 배출 실패                    │ "직원 호출" + 환불 처리   │
├──────┼──────────────────────────────┼───────────────────────────┤
│ 401  │ 인증 실패                    │ 토큰 확인                 │
├──────┼──────────────────────────────┼───────────────────────────┤
│ 403  │ 허용되지 않은 주소           │ 담당자에게 주소 등록 요청 │
├──────┼──────────────────────────────┼───────────────────────────┤
│ 404  │ 없는 슬롯                    │ 슬롯 번호 버그            │
└──────┴──────────────────────────────┴───────────────────────────┘

429가 나오는 두 경우

1. 배출 쿨다운 — 직전 배출로부터 1.5초가 안 지남 (모터 보호)
2. 속도 제한 — 10초에 10회 초과. 넘기면 10초간 차단

429를 받고 즉시 재시도하면 차단이 더 길어집니다.

---

그 외

┌────────┬─────────┬───────────────┬───────────────────────────────┐
│ 메서드 │  경로   │     요청      │             설명              │
├────────┼─────────┼───────────────┼───────────────────────────────┤
│ GET    │ /status │ —             │ 서버 상태. 화면 띄울 때       │
│        │         │               │ 호출하면 "점검 중" 판단 가능  │
├────────┼─────────┼───────────────┼───────────────────────────────┤
│ POST   │ /beep   │ {"kind":"ok"} │ 부저 소리 ("ok" / "error")    │
├────────┼─────────┼───────────────┼───────────────────────────────┤
│ POST   │ /stop   │ —             │ 비상 정지. 모든 모터 즉시     │
│        │         │               │ 정지                          │
└────────┴─────────┴───────────────┴───────────────────────────────┘

/status 응답

{
  "ok": true,
  "dispenser": "GpioServoDispenser",
  "panel": "GpioIoPanel",
  "slots": [1, 2, 3, 4],
  "auth": true,
  "cooldown": 1.5,
  "rate_limit": {"window": 10, "max": 10, "block": 10}
}

dispenser 가 MockDispenser 면 모터 없이 흉내만 내는 상태입니다.

---

연동 코드

const HW    = "http://user10.local:5001";
const TOKEN = "<담당자에게 받은 토큰>";

async function dispense(slot) {
  try {
    const res = await fetch(`${HW}/dispense`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Dispense-Token": TOKEN,
      },
      body: JSON.stringify({ slot }),
    });
    const data = await res.json();

    if (res.status === 200 && data.ok) return { ok: true };
    if (res.status === 409) return { ok: false, busy: true };
    if (res.status === 429) {
      const wait = Number(res.headers.get("Retry-After") || 2);
      return { ok: false, wait, msg: `${wait}초 후 다시 시도해 주세요` };
    }
    return { ok: false, msg: data.error };

  } catch (e) {
    return { ok: false, msg: "자판기와 연결할 수 없습니다" };
  }
}

구매 전체 흐름

async function buy(slot, price) {
  // 1) 결제 먼저 — 클라우드
  const pay = await payWithCloud(slot, price);
  if (!pay.ok) return showMessage("결제 실패");

  // 2) 배출 — 라즈베리파이
  lockButtons();
  const out = await dispense(slot);
  unlockButtons();

  // 3) 결과 처리
  if (out.ok) {
    showMessage("상품이 나왔습니다");
  } else if (out.busy || out.wait) {
    showMessage(out.msg || "잠시만 기다려 주세요");
  } else {
    showMessage("배출 실패 — 직원을 호출해 주세요");
    await refund(pay.id);        // 환불 필수
  }
}

주소 자동 탐색 (권장)

const CANDIDATES = [
  "http://user10.local:5001",
  "http://192.168.1.8:5001",      // 백업 IP
];

let HW = null;

async function findHardware() {
  for (const url of CANDIDATES) {
    try {
      const ctl = new AbortController();
      const timer = setTimeout(() => ctl.abort(), 2000);
      const res = await fetch(`${url}/status`, {
        signal: ctl.signal,
        headers: { "X-Dispense-Token": TOKEN },
      });
      clearTimeout(timer);
      if (res.ok) { HW = url; return url; }
    } catch (e) { /* 다음 후보 */ }
  }
  return null;
}

---

반드시 지킬 것

1. 409 · 429 를 받으면 즉시 재시도하지 마세요

둘 다 "실패"가 아닙니다. 모터가 도는 중에 또 요청하면 상품이 2~3개 쏟아집니다.
터치스크린은 손가락이 두 번 눌리기 쉬우니, 요청 중에는 버튼을 비활성화하세요.

2. 결제 성공을 확인한 뒤에 배출을 요청하세요

하드웨어 서버는 결제 여부를 전혀 모릅니다. 요청이 오면 무조건 모터를 돌립니다.
순서가 바뀌면 돈을 안 내고 상품이 나갑니다.

3. 500을 받으면 반드시 환불하세요

결제는 됐는데 모터가 막혀 상품이 안 나간 상태입니다.

4. 배출에는 1~2초 걸립니다

await 로 응답을 기다리세요. 로딩 표시를 띄우면 좋습니다.

---

⚠️ 키오스크 페이지는 http 로 띄우세요

배포된 https://... 페이지에서 http://user10.local:5001 을 부르면 브라우저가 차단합니다.
HTTPS 페이지의 HTTP 호출은 금지되어 있고, CORS와 무관한 별개 문제라 서버 설정으로는 못 풉니다.

npm run dev        # → http://localhost:3000

자판기 화면은 배포본 말고 로컬로 띄워 주세요.

---

CORS — 주소 등록이 필요합니다

등록된 주소의 페이지만 호출할 수 있습니다. 그 외에는 403 입니다.

현재 등록된 주소
http://localhost:3000     React 개발 서버
http://localhost:5173     Vite 개발 서버
http://localhost:8000     테스트 페이지
http://127.0.0.1:3000
http://127.0.0.1:5173
http://127.0.0.1:5500     VS Code Live Server

다른 포트를 쓴다면 하드웨어 담당에게 알려주세요. 1분이면 추가됩니다.

---

하드웨어 없이 개발하기

git clone https://github.com/jeonsejoon/facevend-hardware.git
cd facevend-hardware
python -m venv .venv
source .venv/bin/activate        # 윈도우: .venv\Scripts\activate
pip install -r requirements-dev.txt
python hardware/server.py

기본 설정이 mock 이라 모터 없이 바로 돌아갑니다.
주소는 http://127.0.0.1:5001, 토큰 불필요.

curl -X POST "http://127.0.0.1:5001/dispense?slot=1"
# {"ok":true,"slot":1}

응답·상태 코드·속도 제한·쿨다운이 실제와 완전히 동일합니다.

전체 흐름 체험

python3 tests/fake_kiosk.py

잔액·가격·환불까지 포함된 구매 흐름을 CLI로 체험할 수 있습니다.

---

터미널에서 빠르게 테스트

맥 / 리눅스
curl http://user10.local:5001/status -H "X-Dispense-Token: <토큰>"

curl -X POST "http://user10.local:5001/dispense?slot=1" -H "X-Dispense-Token: <토큰>"

윈도우 — PowerShell 말고 cmd 를 쓰세요
curl.exe http://user10.local:5001/status -H "X-Dispense-Token: <토큰>"

curl.exe -X POST "http://user10.local:5001/dispense?slot=1" -H "X-Dispense-Token: <토큰>"

PowerShell은 따옴표 처리가 달라 JSON 본문이 깨집니다.
?slot=1 형태를 쓰면 어느 쉘에서든 안전합니다.

---

합의가 필요한 것 — 슬롯 ↔ 상품

┌──────┬──────┬──────┬───────────┐
│ 슬롯 │ 상품 │ 가격 │ 모터 채널 │
├──────┼──────┼──────┼───────────┤
│ 1    │ ?    │ ?    │ 0         │
├──────┼──────┼──────┼───────────┤
│ 2    │ ?    │ ?    │ 1         │
├──────┼──────┼──────┼───────────┤
│ 3    │ ?    │ ?    │ 2         │
├──────┼──────┼──────┼───────────┤
│ 4    │ ?    │ ?    │ 3         │
└──────┴──────┴──────┴───────────┘

화면의 상품과 모터 번호가 어긋나면 엉뚱한 상품이 나옵니다.
전시회에서 바로 들통나니 팀 전체가 확정해 주세요.
