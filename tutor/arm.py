import time

from scservo_sdk import COMM_SUCCESS, PacketHandler, PortHandler

from . import config

IDS = range(1, 7)
POS_REG, GOAL_REG = 56, 42
MAX_TICKS_PER_SEC = 700  # speed cap for scripted moves (4096 ticks = 360 deg)


def _open(dev):
    p = PortHandler(dev)
    if not (p.openPort() and p.setBaudRate(1000000)):
        raise RuntimeError(f"Cannot open {dev}")
    return p


class Bus:
    """One SO-101 arm (6 Feetech STS3215 servos, ids 1-6) in raw ticks 0..4095."""

    def __init__(self, port):
        self.port = _open(port)
        self.h = PacketHandler(0)

    def read(self, i):
        v, r, _ = self.h.read2ByteTxRx(self.port, i, POS_REG)
        return v if r == COMM_SUCCESS else None

    def read_all(self):
        return [self.read(i) for i in IDS]

    def write_goal(self, i, v):
        self.h.write2ByteTxRx(self.port, i, GOAL_REG, max(0, min(4095, int(v))))

    def write_all(self, joints):
        for i, v in zip(IDS, joints):
            if v is not None:
                self.write_goal(i, v)

    def torque(self, on):
        for i in IDS:
            self.h.write1ByteTxRx(self.port, i, 40, 1 if on else 0)


class Follower(Bus):
    def __init__(self, port=config.FOLLOWER_PORT):
        super().__init__(port)

    def enable(self):
        for i in IDS:
            self.h.write1ByteTxRx(self.port, i, 33, 0)
            self.h.write1ByteTxRx(self.port, i, 41, 50)
            self.h.write2ByteTxRx(self.port, i, 46, 600)
        # Hold the current pose before enabling torque so nothing jumps
        self.write_all(self.read_all())
        self.torque(True)

    def move_to(self, target, duration=None):
        """Smoothly interpolate from the current pose to `target` (list of 6 ticks)."""
        cur = self.read_all()
        cur = [c if c is not None else t for c, t in zip(cur, target)]
        max_delta = max(abs(t - c) for c, t in zip(cur, target))
        duration = max(duration or 0, max_delta / MAX_TICKS_PER_SEC, 0.3)
        t0 = time.time()
        while True:
            s = min(1.0, (time.time() - t0) / duration)
            s = s * s * (3 - 2 * s)  # smoothstep
            self.write_all([c + (t - c) * s for c, t in zip(cur, target)])
            if s >= 1.0:
                break
            time.sleep(0.02)

    def play(self, trajectory, speed=1.0):
        """trajectory: list of [t_seconds, j1..j6]."""
        if not trajectory:
            return
        self.move_to(trajectory[0][1:])
        t0 = time.time()
        for k in range(1, len(trajectory)):
            t_k = trajectory[k][0] / speed
            while time.time() - t0 < t_k:
                time.sleep(0.005)
            self.write_all(trajectory[k][1:])
