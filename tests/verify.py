"""하드웨어 서버 검증 스크립트.

모든 API와 보안 장치를 자동으로 점검한다.

실행:
    python3 tests/verify.py
    python3 tests/verify.py http://192.168.1.8:5001
    FACEVEND_TOKEN=... python3 tests/verify.py
"""
import os
import sys
import threading
import time

import requests

BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:5001"
TOKEN = os.environ.get("FACEVEND_TOKEN", "")

H = {"Content-Type": "application/json"}
if TOKEN:
    H["X-Dispense-Token"] = TOKEN

_pass = _fail = _skip = 0
_interval = 1.2


def check(name, ok, detail=""):
    global _pass, _fail
    mark = "✅" if ok else "❌"
    if ok:
        _pass += 1
    else:
        _fail += 1
    print(f"  {mark} {name}" + (f"   — {detail}" if detail else ""))
    return ok


def skip(name, why):
    global _skip
    _skip += 1
    print(f"  ⏭️  {name}   — {why}")


def wait():
    time.sleep(_interval)


def post(path="/dispense", slot=1, headers=None, **kw):
    wait()
    return requests.post(f"{BASE}{path}?slot={slot}",
                         headers=H if headers is None else headers,
                         timeout=20, **kw)


print("=" * 58)
print(f" facevend 하드웨어 서버 검증   {BASE}")
print("=" * 58)

# ─── 1. 서버 연결 ──────────────────────────────────────
print("\n[1] 서버 연결")
try:
    r = requests.get(f"{BASE}/status", headers=H, timeout=5)
    st = r.json()
except requests.exceptions.RequestException as e:
    print(f"  ❌ 서버에 연결할 수 없습니다: {e}")
    print(f"\n  주소를 확인하세요: {BASE}")
    print("  서버 실행:  ./run.sh")
    sys.exit(1)

check("GET /status 응답", r.status_code == 200 and st.get("ok"))
print(f"       배출 백엔드 : {st.get('dispenser')}")
print(f"       인증        : {'켜짐' if st.get('auth') else '꺼짐'}")

rl = st.get("rate_limit") or {}
win, mx, blk = rl.get("window", 10), rl.get("max", 10), rl.get("block", 10)
cooldown = st.get("cooldown", 1.5)
_interval = max(win / max(mx, 1) + 0.3, cooldown + 0.3)
print(f"       속도제한    : {win:.0f}초에 {mx}회 → {blk:.0f}초 차단")
print(f"       요청 간격   : {_interval:.1f}초 (제한에 안 걸리게)")

if st.get("auth") and not TOKEN:
    print("\n  ⚠️  서버는 인증을 요구하는데 FACEVEND_TOKEN 이 없습니다.")
    print("      FACEVEND_TOKEN=... python3 tests/verify.py")
    sys.exit(1)

# ─── 2. 슬롯 정보 ──────────────────────────────────────
print("\n[2] 슬롯 정보")
wait()
r = requests.get(f"{BASE}/slots", headers=H, timeout=5)
if check("GET /slots 응답", r.status_code == 200):
    info = r.json()
    detail = info.get("slots", {})
    ready = info.get("ready", [])
    for n in sorted(detail, key=int):
        d = detail[n]
        where = f"GPIO{d['pin']}" if d.get("pin") is not None else f"ch{d.get('channel')}"
        print(f"       {n}번 → {where} {'✓' if d['ready'] else '✗ 미연결'}")
    check("사용 가능한 슬롯 존재", bool(ready), f"{ready}")
else:
    detail, ready = {}, []

not_ready = [int(n) for n, d in detail.items() if not d["ready"]]

# ─── 3. 인증 ───────────────────────────────────────────
print("\n[3] 인증")
if not TOKEN:
    skip("토큰 검증", "인증이 꺼져 있음")
else:
    r = post(headers={"Content-Type": "application/json",
                      "X-Dispense-Token": "wrong-token-12345"})
    check("잘못된 토큰 → 401", r.status_code == 401, f"받음 {r.status_code}")

    r = post(headers={"Content-Type": "application/json"})
    check("토큰 없음 → 401", r.status_code == 401, f"받음 {r.status_code}")

# ─── 4. Origin 검증 ────────────────────────────────────
print("\n[4] Origin 검증")
bad = dict(H); bad["Origin"] = "https://evil.example.com"
r = post(headers=bad)
check("허용되지 않은 Origin → 403", r.status_code == 403, f"받음 {r.status_code}")

good = dict(H); good["Origin"] = "http://localhost:8000"
wait()
r = requests.get(f"{BASE}/status", headers=good, timeout=5)
check("허용된 Origin → CORS 헤더 존재",
      r.headers.get("Access-Control-Allow-Origin") == "http://localhost:8000",
      r.headers.get("Access-Control-Allow-Origin") or "헤더 없음")

# ─── 5. 슬롯 검증 ──────────────────────────────────────
print("\n[5] 슬롯 검증")
r = post(slot=99)
check("없는 슬롯(99) → 404", r.status_code == 404, f"받음 {r.status_code}")

r = post(slot="글자")
check("숫자가 아닌 슬롯 → 400", r.status_code == 400, f"받음 {r.status_code}")

if not_ready:
    r = post(slot=not_ready[0])
    check(f"미연결 슬롯({not_ready[0]}) → 503",
          r.status_code == 503, f"받음 {r.status_code}")
else:
    skip("미연결 슬롯 검증", "모든 슬롯이 연결됨")

# ─── 6. 정상 배출 ──────────────────────────────────────
print("\n[6] 정상 배출")
if not ready:
    skip("배출 테스트", "사용 가능한 슬롯이 없음")
else:
    target = ready[0]
    r = post(slot=target)
    check(f"{target}번 배출 → 200",
          r.status_code == 200 and r.json().get("ok"),
          f"받음 {r.status_code} {r.text[:60]}")

# ─── 7. 동시 배출 차단 ─────────────────────────────────
print("\n[7] 동시 배출 차단")
if not ready:
    skip("동시 배출 테스트", "사용 가능한 슬롯이 없음")
else:
    target = ready[0]
    time.sleep(cooldown + 0.5)
    codes = []
    lock = threading.Lock()

    def fire():
        try:
            rr = requests.post(f"{BASE}/dispense?slot={target}",
                               headers=H, timeout=20)
            with lock:
                codes.append(rr.status_code)
        except requests.exceptions.RequestException:
            with lock:
                codes.append(0)

    ts = [threading.Thread(target=fire) for _ in range(2)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()

    check("동시 2건 → 하나는 409", 409 in codes, f"받음 {sorted(codes)}")

# ─── 8. 쿨다운 ─────────────────────────────────────────
print("\n[8] 배출 쿨다운")
if not ready:
    skip("쿨다운 테스트", "사용 가능한 슬롯이 없음")
else:
    target = ready[0]
    time.sleep(cooldown + 0.5)
    requests.post(f"{BASE}/dispense?slot={target}", headers=H, timeout=20)
    r = requests.post(f"{BASE}/dispense?slot={target}", headers=H, timeout=20)
    ok = r.status_code == 429
    check("쿨다운 중 재요청 → 429", ok, f"받음 {r.status_code}")
    if ok:
        check("Retry-After 헤더 존재", "Retry-After" in r.headers,
              r.headers.get("Retry-After", "없음"))

# ─── 9. 속도 제한 (마지막) ─────────────────────────────
print("\n[9] 속도 제한")
print(f"       {win:.0f}초에 {mx}회를 넘기면 차단되어야 합니다...")
time.sleep(win + 1)
got_429 = False
for i in range(mx + 3):
    try:
        rr = requests.get(f"{BASE}/status", headers=H, timeout=5)
        if rr.status_code == 429:
            got_429 = True
            check(f"{i + 1}번째 요청에서 차단 → 429", True,
                  f"Retry-After: {rr.headers.get('Retry-After', '없음')}")
            break
    except requests.exceptions.RequestException:
        break
if not got_429:
    check(f"{mx}회 초과 시 차단", False, f"{mx + 3}회를 보냈는데 차단 안 됨")

print(f"\n       차단 해제 대기 {blk:.0f}초...")
time.sleep(blk + 1)
try:
    r = requests.get(f"{BASE}/status", headers=H, timeout=5)
    check("차단 해제 후 정상 복귀", r.status_code == 200, f"받음 {r.status_code}")
except requests.exceptions.RequestException as e:
    check("차단 해제 후 정상 복귀", False, str(e))

# ─── 결과 ──────────────────────────────────────────────
print("\n" + "=" * 58)
print(f" 통과 {_pass}   실패 {_fail}   건너뜀 {_skip}")
print("=" * 58)
sys.exit(0 if _fail == 0 else 1)
