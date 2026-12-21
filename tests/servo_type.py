from gpiozero import PWMOutputDevice 
from time import sleep

pwm = PWMOutputDevice(18, frequency=50)

def set_us(us):
    pwm.value = max(0.0, min(1.0, us / 20000))

try:
    print("준비: 혼(하얀 날개)에 유성펜으로 표시를 하세요.")
    print("회전을 눈으로 확인하기 위해서입니다.")
    input("준비됐으면 Enter >>> ")

    print("\n2000us 신호를 10초간 줍니다. 혼을 계속 보세요.\n")
    set_us(2000)

    for i in range(10, 0, -1):
        print(f"  {i}초...")
        sleep(1)

finally:
    pwm.value = 0
    pwm.close()
    print("\n종료")
