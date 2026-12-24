#!/bin/bash
# 슬롯 1~4를 순서대로 배출한다.
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a
for s in 1 2 3 4; do
  echo "── 슬롯 $s ──"
  curl -s -X POST "http://127.0.0.1:5001/dispense?slot=$s" \
       -H "X-Dispense-Token: $FACEVEND_TOKEN"; echo
  sleep 2
done
echo "완료"
