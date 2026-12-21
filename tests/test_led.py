from gpiozero import LED
from time import sleep

led = LED(26)
print("LED 테스트 시작 (Ctrl+C로 종료)")

try:
    while True:
        led.on()
        print("켜짐")
        sleep(1)
        led.off()
        print("꺼짐")
        sleep(1)
except KeyboardInterrupt:
    led.off()
    print("\n종료합니다")
