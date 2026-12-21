"""연속회전 서보 제어 (360도)"""
from gpiozero import PWMOutputDevice
from time import sleep

pwm = PWMOutputDevice(18, frequency=50)

STOP = 1500          # 정지 (개체마다 1480~1520, 조정 필요)

def set_us(us):
    pwm.value = max(0.0, min(1.0, us / 20000))

def rotate(speed, seconds):
    """speed: -100(역방향 최고속) ~ 0(정지) ~ +100(정방향 최고속)"""
    us = STOP + int(speed * 4)      # 100 → ±400us
    set_us(us)
    sleep(seconds)

def stop():
    set_us(STOP)

try:
    print("정방향 느리게 3초");  rotate(30, 3)
    print("정지 1초");          stop(); sleep(1)
    print("정방향 빠르게 3초");  rotate(100, 3)
    print("정지 1초");          stop(); sleep(1)
    print("역방향 3초");        rotate(-60, 3)
    print("정지");              stop(); sleep(1)
finally:
    pwm.value = 0
    pwm.close()
    print("종료")


try:
    rotate(100, 0)       # 최고속으로 설정하고
    while True:          # 계속 유지
        sleep(1)
except KeyboardInterrupt:
    stop()
