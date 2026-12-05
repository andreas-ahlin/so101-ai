"""Follower SO-101 driven by an Atech board (robot_arm module) instead of a Feetech USB servo board.

Same interface and units as `arm.Follower` (raw ticks 0..4095, ids 1-6), so `mirror.py` can use either.
The Atech firmware talks to the servos; we talk to the board over USB with the `atech` SDK
(JSON lines, every action confirmed). It only writes goal position and torque, so the servo
calibration stays as it is.

Board firmware: the `robot_arm` project (robot_arm module, instance `robot_arm`), flashed with `atech upload`.
Select with FOLLOWER_BACKEND=atech; ATECH_PORT picks the board (default: first Atech board on USB).
"""
import time

ACTION = "robot_arm"  # instance name in the board's project.yaml


class AtechFollower:
    def __init__(self, port=None, board=None):
        if board is None:
            from atech import Board  # imported here so the Feetech path never needs the atech package
            board = Board.connect(port=port or None)
        self.board = board
        self._last = None

    def read_all(self):
        """Present positions of joints 1-6; None for a joint that did not answer."""
        try:
            pos = self.board.query(f"{ACTION}_read", reply=f"{ACTION}_positions")
        except Exception:
            return [None] * 6
        return [p if isinstance(p, int) and p >= 0 else None for p in pos]

    def _move(self, joints, time_ms=0):
        joints = [max(0, min(4095, int(round(v)))) for v in joints]
        self.board.call(f"{ACTION}_move_all", {"positions": joints, "timeMs": int(time_ms)})
        self._last = joints

    def write_all(self, joints):
        if None in joints:  # the Atech move is all six joints at once; fill gaps with the last goal
            if self._last is None:
                return
            joints = [l if v is None else v for v, l in zip(joints, self._last)]
        if [int(round(v)) for v in joints] == self._last:
            return  # nothing changed: save the round trip
        self._move(joints)

    def torque(self, on):
        self.board.call(f"{ACTION}_set_torque", bool(on))

    def enable(self):
        # Hold the current pose before torque goes on so nothing jumps (the firmware also enables it at boot).
        cur = self.read_all()
        if None not in cur:
            self._move(cur)
        self.torque(True)

    def move_to(self, target, duration=None):
        """Move to `target` (6 ticks); the servos interpolate over `duration` seconds."""
        duration = max(duration or 0, 0.3)
        self._move(target, time_ms=duration * 1000)
        time.sleep(duration)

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

    def close(self):
        self.board.close()
