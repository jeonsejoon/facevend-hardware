from gpiozero import AngularServo
from time import sleep

# SG90 기준: 펄스 폭 0.5ms ~ 2.5ms 에서 0~180도
servo = AngularServo(
    18,                           # GPIO18 (주황 선)
    min_angle=0, max_angle=180,
    min_pulse_width=0.0009,       # 0.5ms  ← 개체마다 조정 필요
    max_pulse_width=0.0022,       # 2.5ms
)

try:
    print("0도");   servo.angle = 0;   sleep(1.5)
    print("90도");  servo.angle = 90;  sleep(1.5)
    print("180도"); servo.angle = 180; sleep(1.5)
    print("0도 복귀"); servo.angle = 0; sleep(1.5)
finally:
    servo.detach()                # ⭐ 힘 빼기
    print("종료")
