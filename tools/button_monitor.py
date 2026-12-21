"""버튼 입력 실시간 감시 도구.

config/hardware.yaml 의 io.buttons 를 읽어서 모든 버튼 상태를 감시한다.
점퍼선을 GND와 각 GPIO에 대보면 어느 핀이 반응하는지 바로 보인다.

실행: python3 tools/button_monitor.py
종료: Ctrl+C
"""
from pathlib import Path
from time import sleep
import sys
import yaml
from gpiozero import Button

CONFIG = Path(__file__).resolve().parent.parent / "config" / "hardware.yaml"

cfg = yaml.safe_load(open(CONFIG, encoding="utf-8"))
io = cfg.get("io", {}) or {}
pins = {int(k): v for k, v in (io.get("buttons") or {}).items()}

if not pins:
    print("설정에 io.buttons 가 없습니다. config/hardware.yaml 을 확인하세요.")
    sys.exit(1)

btns = {s: Button(p, pull_up=True) for s, p in pins.items()}

print("=" * 45)
print(" 버튼 감시 중")
print("=" * 45)
for s, p in sorted(pins.items()):
    print(f"  버튼 {s}  →  GPIO{p}")
print("\n 점퍼선 한쪽을 GND에, 반대쪽을 각 GPIO 구멍에 대보세요.")
print(" 종료: Ctrl+C\n")

# 시작 상태 점검
stuck = [s for s, b in btns.items() if b.is_pressed]
if stuck:
    print(f" ⚠️ 버튼 {stuck} 이(가) 이미 눌린 상태입니다 (GND에 붙어 있음)")
    print("    해당 선을 떼고 다시 실행하세요.\n")

last = {s: None for s in pins}

try:
    while True:
        for s, b in btns.items():
            now = b.is_pressed
            if now != last[s]:
                if now:
                    print(f"  ▶ 버튼 {s}  (GPIO{pins[s]})  눌림")
                else:
                    print(f"  ○ 버튼 {s}  (GPIO{pins[s]})  뗌")
                last[s] = now
        sleep(0.05)
except KeyboardInterrupt:
    print("\n종료")
finally:
    for b in btns.values():
        b.close()
