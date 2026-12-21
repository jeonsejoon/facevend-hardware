# facevend 하드웨어 모듈

## 소프트웨어 팀이 쓸 것은 이게 전부입니다

```python
from hardware.dispenser import create_dispenser

d = create_dispenser()
ok = d.dispense(1)    # 1~4번 상품 배출, 성공하면 True
d.close()             # 프로그램 끝낼 때 반드시 호출
