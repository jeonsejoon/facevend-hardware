"""facevend 상품 배출 모듈.

사용법:
    from hardware.dispenser import os
import create_dispenser
    d = create_dispenser()
    d.dispense(1)      # 1번 상품 배출
    d.close()

백엔드는 config/hardware.yaml 의 backend 값으로 결정된다.
    led     : LED로 동작 확인 (부품 없을 때)
    servo   : GPIO 직접 서보 제어 (PCA9685 없이, 1~2개까지)
    pca9685 : PCA9685 + 서보 (최종 형태)
    mock    : 하드웨어 없이 (소프트웨어 팀용)
"""
import os
from pathlib import Path
from time import sleep
import yaml

CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "hardware.yaml"


def load_config(path=CONFIG_PATH):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


class BaseDispenser:
    """공통 뼈대. 실제 동작은 하위 클래스가 담당."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.slots = {int(k): v for k, v in cfg["slots"].items()}

    def dispense(self, slot: int) -> bool:
        """슬롯 번호의 상품 1개를 배출. 성공하면 True."""
        if slot not in self.slots:
            print(f"[경고] {slot}번 슬롯이 없습니다")
            return False
        return self._do_dispense(slot)

    def _do_dispense(self, slot):
        raise NotImplementedError

    def reset_all(self):
        pass

    def close(self):
        pass


class LedDispenser(BaseDispenser):
    """부품 도착 전: LED로 동작 확인."""

    def __init__(self, cfg):
        super().__init__(cfg)
        from gpiozero import LED
        self.devices = {
            s: LED(v["pin"]) for s, v in self.slots.items()
            if v.get("pin") is not None
        }

    def _do_dispense(self, slot):
        if slot not in self.devices:
            return False
        dev = self.devices[slot]
        dev.on()
        sleep(self.slots[slot]["hold"])
        dev.off()
        return True

    def close(self):
        for dev in self.devices.values():
            dev.off()
            dev.close()


class GpioServoDispenser(BaseDispenser):
    """GPIO로 서보 직접 제어 (PCA9685 없이). 서보 1~2개까지만."""

    def __init__(self, cfg):
        super().__init__(cfg)
        from gpiozero import AngularServo

        sv = cfg["servo"]
        self.devices = {}
        for s, v in self.slots.items():
            if v.get("pin") is None:
                continue
            self.devices[s] = AngularServo(
                v["pin"],
                min_angle=sv.get("min_angle", 0),
                max_angle=sv.get("max_angle", 180),
                min_pulse_width=sv["min_pulse"] / 1_000_000,
                max_pulse_width=sv["max_pulse"] / 1_000_000,
            )
        self.reset_all()

    def reset_all(self):
        for s, v in self.slots.items():
            if s in self.devices:
                self.devices[s].angle = v["rest"]
        sleep(0.5)
        for dev in self.devices.values():
            dev.detach()

    def _do_dispense(self, slot):
        if slot not in self.devices:
            print(f"[경고] {slot}번 슬롯에 서보가 없습니다")
            return False
        v = self.slots[slot]
        dev = self.devices[slot]
        dev.angle = v["push"]
        sleep(v["hold"])
        dev.angle = v["rest"]
        sleep(0.4)
        dev.detach()
        return True

    def close(self):
        self.reset_all()
        for dev in self.devices.values():
            dev.close()


class ServoDispenser(BaseDispenser):
    """부품 도착 후: PCA9685 + 서보모터 (최종 형태)."""

    def __init__(self, cfg):
        super().__init__(cfg)
        import board
        import busio
        from adafruit_pca9685 import PCA9685
        from adafruit_motor import servo

        sv = cfg["servo"]
        i2c = busio.I2C(board.SCL, board.SDA)
        self.pca = PCA9685(i2c)
        self.pca.frequency = sv["frequency"]
        self.devices = {
            s: servo.Servo(
                self.pca.channels[v["channel"]],
                actuation_range=sv.get("max_angle", 180),
                min_pulse=sv["min_pulse"],
                max_pulse=sv["max_pulse"],
            )
            for s, v in self.slots.items()
        }
        self.reset_all()

    def reset_all(self):
        for s, v in self.slots.items():
            self.devices[s].angle = v["rest"]
        sleep(0.5)

    def _do_dispense(self, slot):
        v = self.slots[slot]
        dev = self.devices[slot]
        dev.angle = v["push"]
        sleep(v["hold"])
        dev.angle = v["rest"]
        sleep(0.4)
        return True

    def close(self):
        self.reset_all()
        self.pca.deinit()

class CoilDispenser(BaseDispenser):
    """연속회전 서보 + 코일 스프링 (GPIO 직접, 1~2개까지)."""

    def __init__(self, cfg):
        super().__init__(cfg)
        from gpiozero import PWMOutputDevice

        c = cfg["coil"]
        self.stop_us = c["stop_us"]
        self.speed_us = c["speed_us"]
        self.max_run = c.get("max_run_time", 3.0)
        freq = c.get("frequency", 50)
        self.period_us = 1_000_000 / freq

        self.devices = {}
        for s, v in self.slots.items():
            if v.get("pin") is None:
                continue
            self.devices[s] = PWMOutputDevice(v["pin"], frequency=freq)
        self.reset_all()

    def _set_us(self, dev, us):
        dev.value = max(0.0, min(1.0, us / self.period_us))

    def reset_all(self):
        """모든 코일 정지."""
        for dev in self.devices.values():
            self._set_us(dev, self.stop_us)
        sleep(0.3)
        for dev in self.devices.values():
            dev.value = 0

    def _do_dispense(self, slot):
        if slot not in self.devices:
            print(f"[경고] {slot}번 슬롯에 모터가 없습니다")
            return False

        v = self.slots[slot]
        dev = self.devices[slot]
        run = min(v.get("run_time", 1.0), self.max_run)   # 안전 상한
        direction = 1 if v.get("direction", 1) >= 0 else -1

        try:
            self._set_us(dev, self.stop_us + direction * self.speed_us)
            sleep(run)
        finally:
            self._set_us(dev, self.stop_us)    # 반드시 정지
            sleep(0.2)
            dev.value = 0
        return True

    def close(self):
        self.reset_all()
        for dev in self.devices.values():
            dev.close()


class CoilPcaDispenser(BaseDispenser):
    """연속회전 서보 + PCA9685 (최종 형태, 4개)."""

    def __init__(self, cfg):
        super().__init__(cfg)
        import board
        import busio
        from adafruit_pca9685 import PCA9685
        from adafruit_motor import servo

        c = cfg["coil"]
        stop, speed = c["stop_us"], c["speed_us"]
        self.max_run = c.get("max_run_time", 3.0)

        i2c = busio.I2C(board.SCL, board.SDA)
        self.pca = PCA9685(i2c)
        self.pca.frequency = c.get("frequency", 50)

        # 중립이 stop_us가 되도록 min/max를 대칭으로 잡는다
        self.devices = {
            s: servo.ContinuousServo(
                self.pca.channels[v["channel"]],
                min_pulse=stop - speed,
                max_pulse=stop + speed,
            )
            for s, v in self.slots.items()
        }
        self.reset_all()

    def reset_all(self):
        for dev in self.devices.values():
            dev.throttle = 0.0        # 0 = 정지
        sleep(0.3)

    def _do_dispense(self, slot):
        v = self.slots[slot]
        dev = self.devices[slot]
        run = min(v.get("run_time", 1.0), self.max_run)

        try:
            dev.throttle = 1.0 if v.get("direction", 1) >= 0 else -1.0
            sleep(run)
        finally:
            dev.throttle = 0.0        # 반드시 정지
            sleep(0.2)
        return True

    def close(self):
        self.reset_all()
        self.pca.deinit()

class MockDispenser(BaseDispenser):
    """하드웨어 없는 노트북용 (소프트웨어 팀이 사용)."""

    def _do_dispense(self, slot):
        print(f"[MOCK] {slot}번 상품 배출")
        sleep(0.2)
        return True


BACKENDS = {
    "led": LedDispenser,
    "servo": GpioServoDispenser,
    "pca9685": ServoDispenser,
    "coil": CoilDispenser,
    "coil_pca": CoilPcaDispenser,
    "mock": MockDispenser,
}


def create_dispenser(config_path=CONFIG_PATH):
    """설정에 맞는 배출 장치를 만든다. 실패하면 mock으로 자동 전환."""
    cfg = load_config(config_path)
    name = os.environ.get("FACEVEND_BACKEND") or cfg.get("backend", "mock")
    cls = BACKENDS.get(name, MockDispenser)
    try:
        return cls(cfg)
    except Exception as e:
        print(f"[경고] '{name}' 백엔드 실패({e}) → mock으로 전환")
        return MockDispenser(cfg)
