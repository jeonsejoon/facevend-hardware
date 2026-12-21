"""슬롯 → 출력 매칭 확인.

LED나 서보가 1개뿐이어도 선만 옮겨 꽂으며 전부 확인할 수 있다.

실행:
    FACEVEND_BACKEND=led   python3 tools/slot_check.py
    FACEVEND_BACKEND=servo python3 tools/slot_check.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hardware.dispenser import create_dispenser

d = create_dispenser()
print(f"백엔드: {d.__class__.__name__}\n")

if d.__class__.__name__.startswith("Mock"):
    print("경고: mock 모드입니다. 실제 출력은 동작하지 않습니다.")
    print("      FACEVEND_BACKEND=led 또는 servo 로 실행하세요.\n")

slots = sorted(d.slots)
pins = {s: d.slots[s].get("pin") for s in slots}

print("슬롯 ↔ 핀 배정")
for s in slots:
    pin = pins[s]
    print(f"  {s}번 → {'GPIO' + str(pin) if pin is not None else '없음'}")
print()

try:
    while True:
        raw = input(f"슬롯 번호 {slots} (a=전체, q=종료) > ").strip().lower()

        if raw in ("q", "quit", "exit"):
            break

        if raw == "a":
            for s in slots:
                print(f"  {s}번 (GPIO{pins[s]}) 동작...")
                print(f"    결과: {d.dispense(s)}")
            print()
            continue

        if not raw.isdigit() or int(raw) not in slots:
            print("  올바른 번호를 입력하세요\n")
            continue

        s = int(raw)
        print(f"  {s}번 (GPIO{pins[s]}) 동작...")
        print(f"    결과: {d.dispense(s)}\n")

except (EOFError, KeyboardInterrupt):
    print()
finally:
    d.close()
    print("정리 완료")
