/**
 * facevend 하드웨어 클라이언트
 *
 * 키오스크 화면에서 이 파일만 가져다 쓰면 됩니다.
 * 주소 자동 탐색, 에러 분류, 중복 요청 차단이 전부 들어 있습니다.
 *
 * 사용법:
 *   import { facevend } from "./facevend.js";
 *
 *   await facevend.connect();              // 처음 한 번
 *   const r = await facevend.dispense(2);  // 2번 상품 배출
 *   if (r.ok) showMessage("상품이 나왔습니다");
 *   else      showMessage(r.message);
 *
 * 하드웨어 담당: 2410 전세준
 */

const DEFAULTS = {
  // 순서대로 시도합니다. 응답하는 첫 주소를 사용합니다.
  hosts: [
    "http://user10.local:5001",   // 호스트명 — IP가 바뀌어도 동작
    "http://192.168.1.8:5001",    // 교실 와이파이에서의 IP (백업)
    "http://127.0.0.1:5001",      // 노트북 mock 서버
  ],
  token: "",            // 담당자에게 DM으로 받은 토큰. mock 모드에서는 비워도 됨
  timeout: 20000,       // 배출 요청 제한 시간 (ms)
  probeTimeout: 2000,   // 주소 탐색 제한 시간 (ms)
};

class Facevend {
  constructor(options = {}) {
    this.config = { ...DEFAULTS, ...options };
    this.host = null;
    this.ready = [];       // 실제로 모터가 연결된 슬롯 번호
    this.slots = {};       // 슬롯별 상세
    this.backend = null;   // 서버가 쓰는 백엔드 이름
    this._busy = false;    // 중복 요청 차단
  }

  _headers() {
    const h = { "Content-Type": "application/json" };
    if (this.config.token) h["X-Dispense-Token"] = this.config.token;
    return h;
  }

  async _fetch(path, options = {}, timeout = this.config.timeout) {
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), timeout);
    try {
      return await fetch(path, {
        ...options,
        headers: this._headers(),
        signal: ctl.signal,
      });
    } finally {
      clearTimeout(timer);
    }
  }

  /**
   * 자판기를 찾아 연결합니다. 화면을 띄울 때 한 번 호출하세요.
   * @returns {Promise<{ok: boolean, host?: string, ready?: number[], message?: string}>}
   */
  async connect() {
    for (const host of this.config.hosts) {
      try {
        const res = await this._fetch(
          `${host}/slots`, {}, this.config.probeTimeout
        );
        if (!res.ok) continue;

        const data = await res.json();
        this.host = host;
        this.ready = data.ready || [];
        this.slots = data.slots || {};
        this.backend = data.backend || null;
        return { ok: true, host, ready: this.ready, backend: this.backend };
      } catch (e) {
        // 다음 후보로
      }
    }
    return {
      ok: false,
      message: "자판기와 연결할 수 없습니다. 같은 와이파이인지 확인해 주세요.",
    };
  }

  /** 해당 슬롯에 모터가 연결되어 있는지. 버튼 활성화 판단에 쓰세요. */
  isReady(slot) {
    return this.ready.includes(Number(slot));
  }

  /** 지금 배출 중인지. 로딩 표시에 쓰세요. */
  isBusy() {
    return this._busy;
  }

  /**
   * 상품을 배출합니다.
   *
   * ⚠️ 반드시 결제가 성공한 뒤에 호출하세요.
   *    하드웨어 서버는 결제 여부를 모릅니다.
   *
   * @param {number} slot 1~4
   * @returns {Promise<{ok: boolean, slot: number, status?: number,
   *                    retryable?: boolean, retryAfter?: number,
   *                    refund?: boolean, message: string}>}
   *
   *   ok        : 배출 성공 여부
   *   retryable : 잠시 뒤 다시 시도해도 되는 상황인지 (결제는 취소하지 말 것)
   *   retryAfter: 몇 초 뒤에 시도하면 되는지
   *   refund    : 환불이 필요한지 (결제는 됐는데 상품이 안 나간 경우)
   */
  async dispense(slot) {
    slot = Number(slot);

    if (!this.host) {
      const c = await this.connect();
      if (!c.ok) return { ok: false, slot, message: c.message, refund: true };
    }

    // 손가락이 두 번 닿아도 요청은 한 번만 나가게 합니다.
    if (this._busy) {
      return {
        ok: false, slot, retryable: true,
        message: "배출 중입니다. 잠시만 기다려 주세요.",
      };
    }
    this._busy = true;

    try {
      const res = await this._fetch(`${this.host}/dispense`, {
        method: "POST",
        body: JSON.stringify({ slot }),
      });

      let data = {};
      try { data = await res.json(); } catch (e) { /* 본문 없음 */ }

      const retryAfter = Number(res.headers.get("Retry-After") || 2);

      switch (res.status) {
        case 200:
          return { ok: true, slot, status: 200, message: "상품이 나왔습니다" };

        case 409:  // 이미 배출 중 — 실패가 아님
          return {
            ok: false, slot, status: 409, retryable: true,
            message: "배출 중입니다. 잠시만 기다려 주세요.",
          };

        case 429:  // 쿨다운 또는 속도 제한 — 실패가 아님
          return {
            ok: false, slot, status: 429, retryable: true, retryAfter,
            message: `${retryAfter}초 후에 다시 시도해 주세요.`,
          };

        case 401:
          return {
            ok: false, slot, status: 401, refund: true,
            message: "자판기 인증에 실패했습니다. 담당자에게 문의해 주세요.",
          };

        case 403:
          return {
            ok: false, slot, status: 403, refund: true,
            message: "허용되지 않은 접속입니다. 담당자에게 문의해 주세요.",
          };

        case 404:
          return {
            ok: false, slot, status: 404, refund: true,
            message: `${slot}번 슬롯이 없습니다.`,
          };

        case 503:
          return {
            ok: false, slot, status: 503, refund: true,
            message: "해당 상품은 현재 이용할 수 없습니다.",
          };

        default:
          return {
            ok: false, slot, status: res.status, refund: true,
            message: data.error || "배출에 실패했습니다. 직원을 호출해 주세요.",
          };
      }
    } catch (e) {
      // 네트워크 끊김 또는 시간 초과.
      // 모터가 돌았는지 알 수 없으므로 사람이 확인해야 합니다.
      this.host = null;  // 다음 호출 때 주소를 다시 찾습니다
      return {
        ok: false, slot, refund: true,
        message: "자판기와 통신이 끊겼습니다. 직원을 호출해 주세요.",
      };
    } finally {
      this._busy = false;
    }
  }

  /** 서버 상태. 화면 상단의 "점검 중" 표시 등에 쓰세요. */
  async status() {
    if (!this.host) {
      const c = await this.connect();
      if (!c.ok) return { ok: false, message: c.message };
    }
    try {
      const res = await this._fetch(`${this.host}/status`, {}, 5000);
      return await res.json();
    } catch (e) {
      return { ok: false, message: "상태를 확인할 수 없습니다." };
    }
  }

  /** 부저. kind 는 "ok" 또는 "error". */
  async beep(kind = "ok") {
    if (!this.host) return;
    try {
      await this._fetch(`${this.host}/beep`, {
        method: "POST",
        body: JSON.stringify({ kind }),
      }, 5000);
    } catch (e) { /* 소리는 실패해도 무시 */ }
  }

  /** 비상 정지. 모든 모터를 즉시 멈춥니다. */
  async stop() {
    if (!this.host) return { ok: false };
    try {
      const res = await this._fetch(`${this.host}/stop`, { method: "POST" }, 5000);
      return await res.json();
    } catch (e) {
      return { ok: false };
    }
  }
}

export const facevend = new Facevend();
export { Facevend };
export default facevend;
