"""슬롯 → 출력 매칭 시각 확인.

터미널에 어느 슬롯이 동작 중인지 크게 표시하면서 실제 출력을 내보낸다.
화면과 LED를 나란히 보며 매칭을 눈으로 확인할 수 있다.

실행:
    FACEVEND_BACKEND=led python3 tools/led_demo.py
    FACEVEND_BACKEND=led python3 tools/led_demo.py --repeat 5
"""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hardware.dispenser import create_dispenser

ap = argparse.ArgumentParser()
ap.add_argument("--repeat", type=int, default=3, help="슬롯당 반복 횟수")
ap.add_argument("--gap", type=float, default=1.0, help="슬롯 사이 간격(초)")
args = ap.parse_args()

d = create_dispenser()
slots = sorted(d.slots)
pins = {s: (d.slots[s] or {}).get("pin") for s in slots}

CLEAR = "\033[2J\033[H"


def panel(active=None, note=""):
    """슬롯 패널을 그린다."""
    print(CLEAR, end="")
    print("=" * 52)
    print(" 슬롯 → 출력 매칭 확인")
    print("=" * 52)
    print()

    top = mid = bot = lab = arw = ""
    for s in slots:
        on = (s == active)
        top += "  ┌───────┐"
        mid += f"  │   {s}   │"
        bot += ("  │ ░░░░░ │" if not on else "  │ █████ │")
        pin = pins[s]
        lab += f"   {('GPIO' + str(pin)) if pin is not None else '미배정':^8}"
        arw += ("     ▲▲▲  " if on else "          ")

    print(top)
    print(mid)
    print(bot)
    print("  └───────┘" * len(slots))
    print(lab)
    print(arw)
    print()
    if active:
        print(f"  ▶ 지금 {active}번 슬롯 동작 중 — GPIO{pins[active]} 의 LED를 보세요")
    else:
        print(f"  {note}")
    print()


try:
    panel(note=f"백엔드: {d.__class__.__name__}   슬롯당 {args.repeat}회 반복")
    if d.__class__.__name__.startswith("Mock"):
        print("  ⚠️ mock 모드입니다. FACEVEND_BACKEND=led 로 실행하세요.\n")
    print("  Enter 를 누르면 1번부터 순서대로 동작합니다. (Ctrl+C 종료)")
    input()

    round_no = 0
    while True:
        round_no += 1
        for s in slots:
            if pins[s] is None:
                continue
            panel(active=s)
            print(f"  ({round_no}회차)")
            for i in range(args.repeat):
                d.dispense(s)
                time.sleep(0.25)
            time.sleep(args.gap)

        panel(note=f"{round_no}회차 완료 — Enter 로 다시, Ctrl+C 로 종료")
        input()

except (EOFError, KeyboardInterrupt):
    print("\n")
finally:
    d.close()
    print("정리 완료")
