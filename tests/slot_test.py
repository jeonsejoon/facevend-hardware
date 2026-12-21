from gpiozero import LED
from time import sleep

# 나중에 서보가 들어갈 자리를 LED로 미리 연습
SLOTS = {1: LED(26), 2: LED(19)}

def dispense(slot):
    """나중에 서보 코드로 바뀔 함수"""
    if slot not in SLOTS:
        print(f"{slot}번 슬롯 없음")
        return False
    print(f"{slot}번 상품 배출 중...")
    SLOTS[slot].on()      # 나중엔 servo.angle = 120
    sleep(1)
    SLOTS[slot].off()     # 나중엔 servo.angle = 0
    print(f"{slot}번 배출 완료")
    return True

for s in [1, 2, 1, 2]:
    dispense(s)
    sleep(0.5)
