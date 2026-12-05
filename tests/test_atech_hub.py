import base64
import threading

import numpy as np

from tutor import atech_hub
from tutor.atech_hub import AtechAudio, Hub, RemoteBoard, serve, to_pcm16


class FakeBoard:
    def __init__(self, full_times=0):
        self.calls, self.full = [], full_times

    def call(self, key, value="", timeout=2.0):
        if key == "speak_push" and self.full:
            self.full -= 1
            raise RuntimeError("rejected: full")
        self.calls.append((key, value))

    def query(self, key, value="", reply="", timeout=2.0):
        return [1, 2, 3]


def test_resample_to_16k_int16():
    out = to_pcm16(np.zeros(24000, np.float32), 24000)
    assert out.dtype == np.int16 and len(out) == 16000


def test_play_chunks_and_retries_when_ring_full(monkeypatch):
    monkeypatch.setattr(atech_hub.time, "sleep", lambda s: None)
    board = FakeBoard(full_times=2)
    AtechAudio(Hub(board=board)).play(np.zeros(2000, np.int16), 16000)
    pushes = [v for k, v in board.calls if k == "speak_push"]
    assert [len(base64.b64decode(p)) // 2 for p in pushes] == [960, 960, 80]


def test_remote_board_round_trip():
    import multiprocessing as mp
    a, b = mp.Pipe()
    board = FakeBoard()
    threading.Thread(target=serve, args=(a, Hub(board=board)), daemon=True).start()
    remote = RemoteBoard(b)
    remote.call("robot_arm_set_torque", True)
    assert board.calls == [("robot_arm_set_torque", True)]
    assert remote.query("robot_arm_read_all", reply="x") == [1, 2, 3]
