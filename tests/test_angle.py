from gpiozero import AngularServo
from time import sleep

servo = AngularServo(18, min_angle=0, max_angle=180,
                     min_pulse_width=0.0006,
                     max_pulse_width=0.0024)

try:
    for a in [90, 0, 90, 180, 90]:
        print(f"{a}도")
        servo.angle = a
        sleep(2)
finally:
    servo.detach()
    print("종료")
