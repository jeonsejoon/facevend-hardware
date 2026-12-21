"""연속회전 서보 캘리브레이션.

1단계: stop_us 찾기  — 완전히 멈추는 펄스 폭
2단계: run_time 찾기 — 코일이 정확히 한 바퀴 도는 시간
"""
from gpiozero import PWMOutputDevice
from time import sleep

PIN = 18
FREQ = 50
PERIOD_US = 1_000_000 / FREQ

pwm = PWMOutputDevice(PIN, frequency=FREQ)

stop_us = 1500
speed_us = 300


def set_us(us):
    pwm.value = max(0.0, min(1.0, us / PERIOD_US))


def release():
    pwm.value = 0


def find_stop():
    """1단계: 완전히 멈추는 값 찾기"""
    global stop_us
    us = stop_us
    print(f"""
--- 1단계: 정지 펄스 찾기 ---
모터가 '완전히' 멈출 때까지 조절하세요.
아주 천천히 도는 것도 안 됩니다. 상품이 쏟아집니다.

  w/s : ±10us      e/d : ±1us
  o   : 신호 끊기
  f   : 이 값으로 확정
""")
    set_us(us)
    while True:
        cmd = input(f"[{us}us] > ").strip().lower()
        if cmd == "w":   us += 10
        elif cmd == "s": us -= 10
        elif cmd == "e": us += 1
        elif cmd == "d": us -= 1
        elif cmd == "o":
            release(); print("  신호 끊음"); continue
        elif cmd == "f":
            stop_us = us
            print(f"  ✅ stop_us = {us}")
            return
        else:
            print("  모르는 명령"); continue
        us = max(1300, min(1700, us))
        set_us(us)
        print(f"  → {us}us")


def find_runtime():
    """2단계: 한 바퀴 도는 시간 찾기"""
    print(f"""
--- 2단계: 1회전 시간 찾기 ---
코일(또는 혼)에 유성펜으로 표시를 하세요.
초를 입력하면 그만큼 돌고 멈춥니다.
표시가 정확히 제자리로 돌아오는 시간을 찾으세요.

  숫자 입력 : 그 시간(초)만큼 회전  (예: 1.2)
  r        : 반대 방향으로 전환
  q        : 종료
""")
    direction = 1
    while True:
        cmd = input(f"[방향 {direction:+d}] 초 > ").strip().lower()
        if cmd == "q":
            return
        if cmd == "r":
            direction *= -1
            print(f"  방향 {direction:+d}")
            continue
        try:
            sec = float(cmd)
        except ValueError:
            print("  숫자를 입력하세요")
            continue
        sec = min(sec, 5.0)                       # 안전 상한
        try:
            set_us(stop_us + direction * speed_us)
            sleep(sec)
        finally:
            set_us(stop_us)
            sleep(0.2)
            release()
        print(f"  {sec}초 회전 완료 — 표시가 제자리인가요?")


try:
    find_stop()
    find_runtime()
    print(f"""
=====================================
 config/hardware.yaml 에 넣을 값

 coil:
   stop_us: {stop_us}
   speed_us: {speed_us}
=====================================
""")
finally:
    set_us(stop_us)
    sleep(0.2)
    release()
    pwm.close()
    print("종료")
