"""facevend 하드웨어 서비스.

키오스크(브라우저)가 HTTP로 상품 배출을 요청한다.

보안·보호 장치
  1. 토큰 인증        — FACEVEND_TOKEN 환경변수
  2. Origin 허용 목록 — 서버에서 직접 검증 (CORS 무시하는 클라이언트 대비)
  3. 요청 속도 제한   — IP당 일정 시간 내 횟수 제한
  4. 배출 쿨다운      — 모터 과열·기어 손상 방지
  5. 동시 배출 차단   — 겹치면 상품이 쏟아짐

실행: python3 hardware/server.py   (또는 ./run.sh)
"""
import csv
import datetime
import hmac
import os
import sys
import threading
import time
from collections import defaultdict, deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from flask import Flask, jsonify, request
from flask_cors import CORS

from hardware.dispenser import create_dispenser, load_config
from hardware.io_panel import create_io_panel

cfg = load_config()
srv = cfg.get("server", {}) or {}

HOST = srv.get("host", "127.0.0.1")
PORT = int(srv.get("port", 5001))
ORIGINS = srv.get("allowed_origins") or []
ALLOWED = set(ORIGINS)

# 배출 사이 최소 간격 (모터 보호)
COOLDOWN = float(srv.get("dispense_cooldown", 1.5))

# 요청 속도 제한
_rl = srv.get("rate_limit") or {}
RL_WINDOW = float(_rl.get("window", 10))
RL_MAX = int(_rl.get("max_requests", 30))
RL_BLOCK = float(_rl.get("block_seconds", 10))

# 토큰은 환경변수로 받는다 (설정 파일에 적으면 깃에 올라가므로)
TOKEN = os.environ.get("FACEVEND_TOKEN", "")

app = Flask(__name__)
app.json.ensure_ascii = False          # 한글을 그대로 출력

CORS(
    app,
    resources={r"/*": {"origins": ORIGINS}},
    allow_headers=["Content-Type", "X-Dispense-Token"],
    methods=["GET", "POST", "OPTIONS"],
)

dispenser = create_dispenser()
io = create_io_panel()

_IS_PCA = "Pca" in dispenser.__class__.__name__
_IS_MOCK = dispenser.__class__.__name__.startswith("Mock")


def _slot_detail():
    """슬롯별 배정 정보. 어느 슬롯이 실제로 쓸 수 있는지 알려준다."""
    out = {}
    for n in sorted(dispenser.slots):
        conf = dispenser.slots[n] or {}
        pin = conf.get("pin")
        channel = conf.get("channel")
        if _IS_MOCK:
            ready = True
        elif _IS_PCA:
            ready = channel is not None
        else:
            ready = pin is not None
        out[str(n)] = {"pin": pin, "channel": channel, "ready": ready}
    return out


def _ready_list():
    return [int(k) for k, v in _slot_detail().items() if v["ready"]]

# 배출은 한 번에 하나씩만
_lock = threading.Lock()
_last_dispense = 0.0

# 속도 제한 상태
_hits = defaultdict(deque)             # IP -> 요청 시각 목록
_blocked = {}                          # IP -> 차단 해제 시각
_rl_lock = threading.Lock()


def _too_many(seconds):
    """429 응답을 만든다."""
    sec = max(1, int(seconds) + 1)
    resp = jsonify(ok=False, error=f"요청이 너무 많습니다. {sec}초 후 다시 시도하세요")
    resp.status_code = 429
    resp.headers["Retry-After"] = str(sec)
    return resp


@app.before_request
def _rate_limit():
    """IP별 요청 속도를 제한한다."""
    if request.method == "OPTIONS":
        return None                    # 사전 확인 요청은 세지 않음

    ip = request.remote_addr or "unknown"
    now = time.monotonic()

    with _rl_lock:
        # 차단 중인가
        until = _blocked.get(ip, 0.0)
        if now < until:
            return _too_many(until - now)
        if until:
            del _blocked[ip]

        # 오래된 기록 정리
        q = _hits[ip]
        while q and now - q[0] > RL_WINDOW:
            q.popleft()
        q.append(now)

        # 한도 초과 → 차단
        if len(q) > RL_MAX:
            _blocked[ip] = now + RL_BLOCK
            q.clear()
            print(f"[차단] {ip} — {RL_WINDOW:.0f}초 동안 {RL_MAX}회 초과 "
                  f"→ {RL_BLOCK:.0f}초 차단")
            return _too_many(RL_BLOCK)

        # 메모리 정리 (오래 쓴 IP 기록 제거)
        if len(_hits) > 200:
            for k in [k for k, v in _hits.items() if not v or now - v[-1] > 300]:
                del _hits[k]

    return None


@app.before_request
def _block_bad_origin():
    """허용되지 않은 출처는 서버가 직접 거절한다.

    CORS는 브라우저만 지키는 규칙이라 서버에서도 확인해야 안전하다.
    Origin 헤더가 없으면(curl, 내부 스크립트) 통과시킨다.
    """
    origin = request.headers.get("Origin")
    if origin and origin not in ALLOWED:
        return jsonify(ok=False, error="허용되지 않은 출처입니다"), 403
    return None


def _token_ok():
    """토큰을 설정했다면 검사한다. 비워뒀으면 통과."""
    if not TOKEN:
        return True
    sent = request.headers.get("X-Dispense-Token", "")
    # HTTP 헤더는 ASCII만 허용되므로, 비ASCII가 와도 예외 없이 거절되도록
    # 문자열이 아닌 바이트로 비교한다.
    try:
        return hmac.compare_digest(sent.encode("utf-8", "replace"),
                                   TOKEN.encode("utf-8"))
    except Exception:
        return False


@app.get("/status")
def status():
    """서버가 살아 있는지, 어떤 백엔드인지 확인."""
    return jsonify(
        ok=True,
        dispenser=dispenser.__class__.__name__,
        panel=io.__class__.__name__,
        slots=sorted(dispenser.slots),
        auth=bool(TOKEN),
        cooldown=COOLDOWN,
        rate_limit={"window": RL_WINDOW, "max": RL_MAX, "block": RL_BLOCK},
    )


@app.post("/dispense")
def dispense():
    """상품 배출.  요청: {"slot": 2}  또는  ?slot=2"""
    global _last_dispense

    if not _token_ok():
        return jsonify(ok=False, error="인증 실패"), 401

    # JSON 본문 / 폼 / 쿼리스트링 중 어느 것으로 와도 받는다
    data = request.get_json(silent=True, force=True)
    raw = data.get("slot") if isinstance(data, dict) else None
    if raw is None:
        raw = request.form.get("slot") or request.args.get("slot")

    try:
        slot = int(raw)
    except (TypeError, ValueError):
        return jsonify(
            ok=False,
            error='slot(정수)이 필요합니다. {"slot": 1} 또는 ?slot=1',
        ), 400

    if slot not in dispenser.slots:
        return jsonify(ok=False, error=f"{slot}번 슬롯이 없습니다"), 404
    if not _slot_detail()[str(slot)]["ready"]:
        return jsonify(ok=False, slot=slot,
                       error=f"{slot}번 슬롯에 모터가 연결되지 않았습니다"), 503

    # 이미 배출 중이면 거절
    if not _lock.acquire(blocking=False):
        return jsonify(ok=False, error="배출 중입니다"), 409

    try:
        # 배출 쿨다운 — 모터 보호
        gap = time.monotonic() - _last_dispense
        if gap < COOLDOWN:
            wait = round(COOLDOWN - gap, 1)
            resp = jsonify(ok=False, error=f"{wait}초 후에 가능합니다")
            resp.status_code = 429
            resp.headers["Retry-After"] = "2"
            return resp

        io.set_led(True)
        ok = dispenser.dispense(slot)
        io.beep_ok() if ok else io.beep_error()
        return jsonify(ok=ok, slot=slot), (200 if ok else 500)

    except Exception as e:
        io.beep_error()
        return jsonify(ok=False, slot=slot, error=str(e)), 500

    finally:
        io.set_led(False)
        _last_dispense = time.monotonic()
        _lock.release()


@app.get("/slots")
def slots():
    """슬롯 상세. 키오스크가 버튼을 만들 때 쓴다."""
    return jsonify(ok=True, backend=dispenser.__class__.__name__,
                   slots=_slot_detail(), ready=_ready_list())


@app.post("/beep")
def beep():
    """소리만 내기.  요청: {"kind": "ok"} 또는 {"kind": "error"}"""
    data = request.get_json(silent=True, force=True)
    kind = data.get("kind", "ok") if isinstance(data, dict) else "ok"
    io.beep_error() if kind == "error" else io.beep_ok()
    return jsonify(ok=True, kind=kind)


@app.post("/stop")
def stop():
    """비상 정지 — 모든 모터 즉시 정지."""
    dispenser.reset_all()
    return jsonify(ok=True)



# ── 배출 로그 ────────────────────────────────────────────────
LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
LOG_FILE = LOG_DIR / "dispense.csv"
_log_lock = threading.Lock()
_LOG_HEADER = ["시각", "슬롯", "결과", "상태코드", "요청IP", "백엔드"]


def _log_dispense(slot, status, backend):
    """배출 요청을 CSV 한 줄로 남긴다. 실패해도 서비스는 계속된다."""
    try:
        with _log_lock:
            LOG_DIR.mkdir(exist_ok=True)
            new = not LOG_FILE.exists()
            with LOG_FILE.open("a", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f)
                if new:
                    w.writerow(_LOG_HEADER)
                w.writerow([
                    datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    slot if slot is not None else "",
                    "성공" if status == 200 else "실패",
                    status,
                    request.remote_addr or "",
                    backend,
                ])
    except Exception as e:
        print(f"[로그 실패] {e}")


@app.after_request
def _record_dispense(resp):
    if request.method == "POST" and request.path == "/dispense":
        raw = request.args.get("slot")
        if raw is None:
            body = request.get_json(silent=True)
            if isinstance(body, dict):
                raw = body.get("slot")
        if raw is None:
            raw = request.form.get("slot")
        _log_dispense(raw, resp.status_code, dispenser.__class__.__name__)
    return resp


@app.get("/stats")
def stats():
    """배출 통계. 발표·보고서용 집계."""
    if not LOG_FILE.exists():
        return jsonify(ok=True, total=0, success=0, fail=0,
                       by_slot={}, by_status={}, recent=[])

    rows = []
    try:
        with _log_lock, LOG_FILE.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
    except Exception as e:
        return jsonify(ok=False, error=f"로그를 읽을 수 없습니다: {e}"), 500

    by_slot, by_status = {}, {}
    success = 0
    for r in rows:
        slot = r.get("슬롯") or "?"
        code = r.get("상태코드") or "?"
        by_slot[slot] = by_slot.get(slot, 0) + 1
        by_status[code] = by_status.get(code, 0) + 1
        if code == "200":
            success += 1

    return jsonify(ok=True, total=len(rows), success=success,
                   fail=len(rows) - success, by_slot=by_slot,
                   by_status=by_status, recent=rows[-10:])


if __name__ == "__main__":
    print("=" * 52)
    print(" facevend 하드웨어 서버")
    print("=" * 52)
    print(f"  배출     : {dispenser.__class__.__name__}")
    print(f"  패널     : {io.__class__.__name__}")
    print("  슬롯     :")
    for _n, _d in _slot_detail().items():
        _where = (f"PCA ch{_d['channel']}" if _IS_PCA
                  else (f"GPIO{_d['pin']}" if _d["pin"] is not None else "미배정"))
        print(f"             {_n}번 → {_where} {'✓' if _d['ready'] else '✗ 모터 없음'}")
    print(f"  인증     : {'켜짐' if TOKEN else '꺼짐 (FACEVEND_TOKEN 미설정)'}")
    print(f"  쿨다운   : 배출 간 {COOLDOWN}초")
    print(f"  속도제한 : {RL_WINDOW:.0f}초에 {RL_MAX}회 초과 시 {RL_BLOCK:.0f}초 차단")
    print(f"  허용     : {ORIGINS or '없음 — 웹페이지에서 호출 불가!'}")
    print(f"\n  http://{HOST}:{PORT}   (Ctrl+C 종료)\n")
    try:
        app.run(host=HOST, port=PORT, threaded=True)
    finally:
        io.close()
        dispenser.close()
        print("정리 완료")
