"""키오스크 역할을 흉내내는 테스트 도구.

실제 화면이 완성되기 전에 전체 구매 흐름을 검증한다.
하드웨어 서버가 켜져 있어야 동작한다.

실행:
    python3 tests/fake_kiosk.py
    python3 tests/fake_kiosk.py http://user10.local:5001
"""
import os
import sys

import requests

HW = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5001"
TOKEN = os.environ.get("FACEVEND_TOKEN", "")

HEADERS = {"Content-Type": "application/json"}
if TOKEN:
    HEADERS["X-Dispense-Token"] = TOKEN

PRODUCTS = {
    1: ("콜라", 1000),
    2: ("사이다", 1000),
    3: ("커피", 1200),
    4: ("물", 800),
}

balance = 5000


def check_server():
    try:
        r = requests.get(f"{HW}/status", headers=HEADERS, timeout=3)
        d = r.json()
        print(f"서버 연결됨 — {d['dispenser']}, 슬롯 {d['slots']}")
        if d.get("auth") and not TOKEN:
            print("경고: 서버가 인증을 요구합니다. FACEVEND_TOKEN 을 설정하세요.")
        print()
        return True
    except requests.exceptions.RequestException as e:
        print(f"서버에 연결할 수 없습니다: {e}")
        print(f"주소: {HW}")
        print("하드웨어 서버를 먼저 실행하세요:  ./run.sh\n")
        return False


def buy(slot):
    """실제 키오스크가 할 일을 그대로 흉내낸다."""
    global balance

    name, price = PRODUCTS[slot]

    # 1) 잔액 확인 (실제로는 백엔드가 DB에서 조회)
    if balance < price:
        print(f"  ✗ 잔액 부족 ({balance}원 < {price}원)")
        return

    # 2) 하드웨어에 배출 요청  ← 연결 지점
    try:
        r = requests.post(
            f"{HW}/dispense", json={"slot": slot}, headers=HEADERS, timeout=15
        )
    except requests.exceptions.RequestException as e:
        print(f"  ✗ 통신 실패: {e}")
        return

    data = r.json()

    # 3) 응답에 따라 처리
    if r.status_code == 200 and data.get("ok"):
        balance -= price
        print(f"  ✓ {name} 배출 완료 — 잔액 {balance}원")
    elif r.status_code == 409:
        print("  ⏳ 배출 중입니다. 잠시 후 다시 시도하세요. (결제 취소 안 함)")
    elif r.status_code == 429:
        wait = r.headers.get("Retry-After", "2")
        print(f"  ⏳ 요청이 너무 잦습니다. {wait}초 후 다시 시도하세요.")
    elif r.status_code == 401:
        print("  ✗ 인증 실패 — FACEVEND_TOKEN 확인")
    else:
        print(f"  ✗ 배출 실패: {data.get('error')} — 환불 처리 필요")


def main():
    if not check_server():
        return

    print("=" * 45)
    print(" 가짜 키오스크 (터치스크린 역할)")
    print("=" * 45)
    for s, (name, price) in PRODUCTS.items():
        print(f"  {s}. {name}  {price}원")
    print("\n  q. 종료\n")

    while True:
        try:
            raw = input(f"[잔액 {balance}원] 상품 번호 > ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if raw.lower() in ("q", "quit", "exit"):
            break
        if not raw.isdigit() or int(raw) not in PRODUCTS:
            print("  올바른 번호를 입력하세요")
            continue
        buy(int(raw))

    print("\n종료")


if __name__ == "__main__":
    main()
