"""facevend 입력/표시 패널 (버튼, 부저, 상태 LED).

사용법:
    from hardware.io_panel import os
import create_io_panel

    io = create_io_panel()
    slot = io.wait_for_button(timeout=10)   # 버튼 기다리기
    io.on_button(함수)                       # 콜백 방식
    io.beep_ok() / io.beep_error()
    io.set_led(True/False)
    io.lock() / io.unlock()
    io.close()
"""
import os
from pathlib import Path
from queue import Queue, Empty
from time import sleep
import yaml

CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "hardware.yaml"


def load_config(path=CONFIG_PATH):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


class BaseIoPanel:
    """공통 뼈대."""

    def __init__(self, cfg):
        self.cfg = cfg
        io = cfg.get("io", {}) or {}
        self.buttons = {int(k): v for k, v in (io.get("buttons") or {}).items()}
        self.bounce = io.get("bounce_time", 0.05)
        self._locked = False
        self._callback = None
        self._queue = Queue()

    # --- 소프트웨어 팀이 쓸 함수들 ---

    def on_button(self, callback):
        """버튼이 눌리면 callback(슬롯번호)를 호출한다."""
        self._callback = callback

    def wait_for_button(self, timeout=None):
        """버튼이 눌릴 때까지 기다린다. 눌린 슬롯 번호, 시간초과면 None."""
        self._drain()
        try:
            return self._queue.get(timeout=timeout)
        except Empty:
            return None

    def lock(self):
        """버튼 입력 무시 (배출 중 등)."""
        self._locked = True

    def unlock(self):
        self._locked = False

    def beep_ok(self):
        pass

    def beep_error(self):
        pass

    def set_led(self, on: bool):
        pass

    def close(self):
        pass

    # --- 내부용 ---

    def _drain(self):
        try:
            while True:
                self._queue.get_nowait()
        except Empty:
            pass

    def _fire(self, slot):
        if self._locked:
            return
        self._queue.put(slot)
        if self._callback:
            self._callback(slot)


class GpioIoPanel(BaseIoPanel):
    """실제 하드웨어 (라즈베리파이)."""

    def __init__(self, cfg):
        super().__init__(cfg)
        from gpiozero import Button, LED, Buzzer

        io = cfg.get("io", {}) or {}
        self._buttons = {}
        for slot, pin in self.buttons.items():
            btn = Button(pin, pull_up=True, bounce_time=self.bounce)
            btn.when_pressed = (lambda s=slot: self._fire(s))
            self._buttons[slot] = btn

        self.buzzer = Buzzer(io["buzzer_pin"]) if io.get("buzzer_pin") else None
        self.led = LED(io["led_pin"]) if io.get("led_pin") else None

    def beep_ok(self):
        if not self.buzzer:
            return
        self.buzzer.on()
        sleep(0.12)
        self.buzzer.off()

    def beep_error(self):
        if not self.buzzer:
            return
        for _ in range(3):
            self.buzzer.on()
            sleep(0.08)
            self.buzzer.off()
            sleep(0.08)

    def set_led(self, on: bool):
        if not self.led:
            return
        self.led.on() if on else self.led.off()

    def close(self):
        for btn in self._buttons.values():
            btn.close()
        if self.buzzer:
            self.buzzer.close()
        if self.led:
            self.led.close()


class MockIoPanel(BaseIoPanel):
    """하드웨어 없는 노트북용 — 키보드로 버튼을 대신한다."""

    def wait_for_button(self, timeout=None):
        valid = set(self.buttons) or {1, 2, 3, 4}
        raw = input(f"[MOCK] 버튼 번호 {sorted(valid)} (엔터=취소) > ").strip()
        if raw.isdigit() and int(raw) in valid:
            slot = int(raw)
            if self._callback:
                self._callback(slot)
            return slot
        return None

    def beep_ok(self):
        print("[MOCK] 삐 — 성공음")

    def beep_error(self):
        print("[MOCK] 삐삐삐 — 오류음")

    def set_led(self, on: bool):
        print(f"[MOCK] 상태 LED {'켜짐' if on else '꺼짐'}")


def create_io_panel(config_path=CONFIG_PATH):
    """설정에 맞는 패널을 만든다.

    io.backend 가 있으면 그걸 따르고, 없으면 최상위 backend를 따른다.
    """
    cfg = load_config(config_path)
    io = cfg.get("io", {}) or {}
    name = os.environ.get("FACEVEND_IO") or io.get("backend") or ("mock" if cfg.get("backend") == "mock" else "gpio")

    if name == "mock":
        return MockIoPanel(cfg)
    try:
        return GpioIoPanel(cfg)
    except Exception as e:
        print(f"[경고] GPIO 패널 실패({e}) → mock으로 전환")
        return MockIoPanel(cfg)
