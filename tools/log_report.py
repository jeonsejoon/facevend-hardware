"""배출 로그 요약 — 발표·보고서용.

실행:
    python3 tools/log_report.py
    python3 tools/log_report.py --slots 1,2,3,4
"""
import argparse
import csv
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG_FILE = ROOT / "logs" / "dispense.csv"

ap = argparse.ArgumentParser()
ap.add_argument("--file", default=str(LOG_FILE), help="로그 파일 경로")
args = ap.parse_args()

path = Path(args.file)
if not path.exists():
    print(f"로그 파일이 없습니다: {path}")
    print("배출을 한 번이라도 하면 생성됩니다.")
    sys.exit(0)

with path.open(encoding="utf-8-sig", newline="") as f:
    rows = list(csv.DictReader(f))

if not rows:
    print("로그가 비어 있습니다.")
    sys.exit(0)

total = len(rows)
by_slot = Counter(r.get("슬롯") or "?" for r in rows)
by_code = Counter(r.get("상태코드") or "?" for r in rows)
by_ip = Counter(r.get("요청IP") or "?" for r in rows)
success = by_code.get("200", 0)

CODE_MEANING = {
    "200": "성공",
    "400": "잘못된 요청",
    "401": "인증 실패",
    "403": "허용되지 않은 출처",
    "404": "없는 슬롯",
    "409": "동시 배출 차단",
    "429": "속도 제한 / 쿨다운",
    "500": "배출 실패",
    "503": "모터 미연결",
}

print("=" * 54)
print(" facevend 배출 로그 요약")
print("=" * 54)
print(f"  파일      : {path}")
print(f"  기간      : {rows[0].get('시각')}  ~  {rows[-1].get('시각')}")
print(f"  전체 요청 : {total}건")
print(f"  성공      : {success}건  ({success / total * 100:.1f}%)")
print(f"  실패      : {total - success}건")

print("\n[슬롯별 요청]")
for slot, n in sorted(by_slot.items(), key=lambda x: str(x[0])):
    bar = "█" * min(40, n)
    print(f"  {slot:>3}번  {n:>4}건  {bar}")

print("\n[응답 코드별]")
for code, n in sorted(by_code.items(), key=lambda x: -x[1]):
    mean = CODE_MEANING.get(code, "")
    mark = "✅" if code == "200" else "⚠️ "
    print(f"  {mark} {code}  {n:>4}건   {mean}")

print("\n[요청 출처]")
for ip, n in sorted(by_ip.items(), key=lambda x: -x[1])[:5]:
    print(f"  {ip:<18} {n:>4}건")

blocked = sum(n for c, n in by_code.items() if c in ("401", "403", "429"))
if blocked:
    print(f"\n[보안] 차단된 요청 {blocked}건")
    for c in ("401", "403", "429"):
        if by_code.get(c):
            print(f"  {c} {CODE_MEANING[c]:<18} {by_code[c]}건")

print("\n[최근 10건]")
print(f"  {'시각':<21}{'슬롯':>5}{'코드':>7}  결과")
for r in rows[-10:]:
    code = r.get("상태코드", "")
    mark = "✅" if code == "200" else "❌"
    print(f"  {r.get('시각', ''):<21}{r.get('슬롯', ''):>5}{code:>7}  {mark} {r.get('결과', '')}")

print("=" * 54)
