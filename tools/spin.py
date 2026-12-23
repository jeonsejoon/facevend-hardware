"""슬롯 하나를 계속 돌린다. 멈출 때까지.

사용법:
    python3 tools/spin.py              1번 슬롯, 기본 속도
    python3 tools/spin.py 2            2번 슬롯
    python3 tools/spin.py 1 --speed 150    천천히
    python3 tools/spin.py 1 --dir -1       반대 방향

조작:
    Enter  : 한 바퀴 지날 때마다 누르면 회전 시간을 재 준다
    q      : 정지
    Ctrl+C : 정지
"""
import argparse
import sys
import time
from pathlib import Path

import yaml
from gpiozero import PWMOutputDevice

ROOT = Path(__file__).resolve().parent.parent
CONF = ROOT / "config" / "hardware.yaml"

ap = argparse.ArgumentParser()
ap.add_argument("slot", nargs="?", type=int, default=1, help="슬롯 번호 (기본 1)")
ap.add_argument("--speed", type=int, default=None, help="정지값에서 얼마나 벗어날지(us)")
ap.add_argument("--dir", type=int, default=None, choices=[1, -1], help="회전 방향")
ap.add_argument("--stop-us", type=int, default=None, help="정지 펄스(us)")
args = ap.parse_args()

# ── 설정 읽기 ────────────────────────────────────────────────
cfg = yaml.safe_load(CONF.read_text(encoding="utf-8"))
slots = cfg.get("slots", {})
coil = cfg.get("coil", {})

if args.slot not in slots:
    print(f"✗ {args.slot}번 슬롯이 설정에 없습니다. 있는 슬롯: {sorted(slots)}")
    sys.exit(1)

sconf = slots[args.slot] or {}
pin = sconf.get("pin")
if pin is None:
    print(f"✗ {args.slot}번 슬롯에 pin 이 지정돼 있지 않습니다.")
    sys.exit(1)

stop_us = args.stop_us if args.stop_us is not None else coil.get("stop_us", 1500)
speed_us = args.speed if args.speed is not None else coil.get("speed_us", 300)
direction = args.dir if args.dir is not None else sconf.get("direction", 1)
freq = coil.get("frequency", 50)
period_us = 1_000_000 / freq

run_us = stop_us + direction * speed_us

print(f"""
=================================================
 슬롯 {args.slot}  →  GPIO{pin}
 정지 펄스 {stop_us}us  /  회전 펄스 {run_us}us
 방향 {direction:+d}  /  주파수 {freq}Hz
=================================================

 코일이나 서보 날개에 유성펜으로 표시를 하세요.
 표시가 제자리로 올 때마다 Enter 를 누르면
 한 바퀴에 몇 초 걸리는지 알려줍니다.

   Enter : 한 바퀴 통과
   q     : 정지
=================================================
""")

pwm = PWMOutputDevice(pin, frequency=freq)


def set_us(us):
    pwm.value = max(0.0, min(1.0, us / period_us))


laps = []
started = time.monotonic()
last = started

try:
    set_us(run_us)
    print("회전 시작\n")
    while True:
        cmd = input("  [Enter=한바퀴 / q=정지] ").strip().lower()
        now = time.monotonic()

        if cmd == "q":
            break

        lap = now - last
        last = now
        laps.append(lap)
        avg = sum(laps) / len(laps)
        print(f"  {len(laps)}바퀴째 — 이번 {lap:.2f}초 / 평균 {avg:.2f}초")

except KeyboardInterrupt:
    print()

finally:
    set_us(stop_us)
    time.sleep(0.3)
    pwm.value = 0
    pwm.close()
    total = time.monotonic() - started
    print(f"\n정지. 총 {total:.1f}초 돌았습니다.")

if laps:
    avg = sum(laps) / len(laps)
    print(f"""
=================================================
 한 바퀴 = 약 {avg:.2f}초   ({len(laps)}바퀴 평균)

 config/hardware.yaml 의 {args.slot}번 슬롯에:

   {args.slot}: {{pin: {pin}, ..., direction: {direction}, run_time: {avg:.2f}}}

 ⚠️ 상품을 넣으면 무거워져서 느려집니다.
    반드시 상품을 채운 상태에서 다시 재세요.
=================================================
""")
else:
    print("\n한 바퀴 기록이 없습니다. Enter 를 눌러 바퀴를 세어 보세요.")
