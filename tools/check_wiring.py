"""배선 자가 진단.

설정 파일에 적힌 핀이 실제로 연결됐는지 하나씩 확인한다.
사진으로 보는 것보다 확실하다.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from time import sleep
import yaml
from gpiozero import Button, LED, Buzzer
from signal import pause

CONFIG = Path(__file__).resolve().parent.parent / "config" / "hardware.yaml"
cfg = yaml.safe_load(open(CONFIG, encoding="utf-8"))
io = cfg.get("io", {}) or {}
buttons = {int(k): v for k, v in (io.get("buttons") or {}).items()}

print("=" * 45)
print(" 설정된 핀")
print("=" * 45)
for slot, pin in sorted(buttons.items()):
    print(f"  버튼 {slot}  : GPIO{pin}")
print(f"  부저    : GPIO{io.get('buzzer_pin')}")
print(f"  상태LED : GPIO{io.get('led_pin')}")

devs = {}
for slot, pin in buttons.items():
    devs[slot] = Button(pin, pull_up=True, bounce_time=0.1)

# --- 1단계: 가만히 있을 때 상태 ---
print("\n" + "=" * 45)
print(" 1단계: 현재 상태 (아무것도 안 건드린 상태)")
print("=" * 45)
sleep(0.3)
problem = False
for slot, b in sorted(devs.items()):
    if b.is_pressed:
        print(f"  버튼 {slot} (GPIO{buttons[slot]}) : ⚠️ 눌림 상태 — GND에 붙어 있음!")
        problem = True
    else:
        print(f"  버튼 {slot} (GPIO{buttons[slot]}) : ✅ 정상 (안 눌림)")

if problem:
    print("\n  ⚠️ '눌림'으로 나온 핀은 선이 GND에 계속 닿아 있습니다.")
    print("     해당 점퍼선을 GND에서 떼고 다시 실행하세요.")

# --- 2단계: LED / 부저 ---
print("\n" + "=" * 45)
print(" 2단계: LED / 부저")
print("=" * 45)

if io.get("led_pin"):
    led = LED(io["led_pin"])
    print(f"  LED(GPIO{io['led_pin']}) 3번 깜빡입니다. 보이나요?")
    for _ in range(3):
        led.on(); sleep(0.4); led.off(); sleep(0.4)
    led.close()

if io.get("buzzer_pin"):
    try:
        bz = Buzzer(io["buzzer_pin"])
        print(f"  부저(GPIO{io['buzzer_pin']}) 2번 울립니다. 들리나요?")
        for _ in range(2):
            bz.on(); sleep(0.15); bz.off(); sleep(0.2)
        bz.close()
    except Exception as e:
        print(f"  부저 건너뜀 ({e})")

# --- 3단계: 버튼 하나씩 ---
print("\n" + "=" * 45)
print(" 3단계: 버튼 확인")
print("=" * 45)
print(" 점퍼선을 GND에 하나씩 대보세요.")
print(" 어떤 핀이 반응하는지 바로 표시됩니다.")
print(" 종료: Ctrl+C\n")

for slot, b in devs.items():
    b.when_pressed = (lambda s=slot, p=buttons[s]: print(f"  ▶ 버튼 {s}  (GPIO{p})  눌림"))

try:
    pause()
except KeyboardInterrupt:
    print("\n종료")
finally:
    for b in devs.values():
        b.close()
