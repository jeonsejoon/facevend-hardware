"""서보 펄스 폭 찾기 (안전 모드)

값을 바꿀 때마다 1초만 신호를 주고 자동으로 힘을 뺍니다.
한계를 넘어도 계속 힘주지 않아서 기어가 상하지 않습니다.
"""
from gpiozero import PWMOutputDevice
from time import sleep

PIN = 18
PERIOD_US = 20000          # 50Hz = 20ms
HOLD_SEC = 1.0             # 신호 유지 시간
MIN_LIMIT, MAX_LIMIT = 400, 2800

pwm = PWMOutputDevice(PIN, frequency=50)


def release():
    pwm.value = 0


def pulse(us, hold=HOLD_SEC):
    pwm.value = max(0.0, min(1.0, us / PERIOD_US))
    sleep(hold)
    release()                      # 자동으로 힘 빼기


us = 1500

print(f"""
==========================================
 서보 펄스 폭 찾기 (GPIO{PIN}) - 안전 모드
==========================================
  숫자 입력 : 그 값으로 바로 이동 (예: 1000)

  w : +50us      s : -50us
  e : +10us      d : -10us
  c : 1500us (가운데로)
  h : 현재 값을 3초간 유지 (떨림 관찰용)
  o : 힘 빼기
  q : 종료

※ 값을 바꾸면 1초만 신호를 주고 자동으로 힘을 뺍니다.
   '지지직'이 1초 후 멈추면 정상 동작입니다.
""")

pulse(us)

try:
    while True:
        cmd = input(f"[{us}us] > ").strip().lower()

        if cmd == "q":
            break
        elif cmd == "o":
            release()
            print("  힘 뺐습니다")
            continue
        elif cmd == "h":
            print("  3초간 유지합니다 (떨림을 관찰하세요)")
            pulse(us, 3.0)
            continue
        elif cmd == "w":
            us += 50
        elif cmd == "s":
            us -= 50
        elif cmd == "e":
            us += 10
        elif cmd == "d":
            us -= 10
        elif cmd == "c":
            us = 1500
        elif cmd.isdigit():
            us = int(cmd)
        else:
            print("  모르는 명령입니다")
            continue

        us = max(MIN_LIMIT, min(MAX_LIMIT, us))
        print(f"  → {us}us")
        pulse(us)

finally:
    release()
    pwm.close()
    print("종료")
