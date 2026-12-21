from gpiozero import AngularServo
from time import sleep

servo = AngularServo(18, min_angle=0, max_angle=180,
                     min_pulse_width=0.0005, max_pulse_width=0.0025)

servo.angle = 90
print("90도로 고정했습니다. 지금 혼을 꽂으세요.")
print("다 꽂았으면 Enter를 누르세요.")
input()                      # 혼을 꽂을 시간을 줌
servo.detach()
print("힘을 뺐습니다.")
