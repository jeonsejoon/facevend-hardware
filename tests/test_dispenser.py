import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hardware.dispenser import create_dispenser
from time import sleep

d = create_dispenser()
print(f"사용 중인 백엔드: {d.__class__.__name__}\n")

try:
    for slot in [1, 2, 9]:        # 9번은 없는 슬롯 → 경고 확인용
        print(f"{slot}번 배출 요청")
        print(f"  결과: {d.dispense(slot)}\n")
        sleep(0.5)
finally:
    d.close()
    print("정리 완료")
