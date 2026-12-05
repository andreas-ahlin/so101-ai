"""One process owns the Atech board's USB port; everything else talks through it.

The board carries the follower arm, the microphone (ports 13-14) and the speaker (ports 10-11), but only
one program can hold its serial port. So the main process holds the `Hub`; the arm-mirroring subprocess
(which must stay separate: the Feetech leader reads busy-wait and would starve our threads) reaches the
board through a pipe (`serve` here, `RemoteBoard` there) and drives it with the unchanged `AtechFollower`.
"""
import base64
import threading
import time

import numpy as np

from . import config

SAMPLE_RATE = 16000
CHUNK = 960  # samples per message: 60 ms, 2.6 kB of base64 (the board's line limit is 4096)


class Hub:
    """The board, shared by threads: one action at a time (acks are matched by key)."""

    def __init__(self, port=None, board=None):
        if board is None:
            from atech import Board
            board = Board.connect(port=port or None)
        self.board = board
        self.lock = threading.Lock()

    def _retry(self, fn):
        """A lost ack (the board drops output while the host stalls) is retried; a dead board is reset."""
        from atech.runtime.board import NoAcknowledgement
        with self.lock:
            for attempt in range(4):
                try:
                    return fn()
                except NoAcknowledgement:
                    if attempt == 2:
                        print("board not answering: resetting it")
                        self.board.transport.reset()
                        time.sleep(3)
                        self.on_reset()
                    elif attempt == 3:
                        raise

    def on_reset(self):
        """Restore streaming state after a board reset; set by AtechAudio."""

    def call(self, key, value="", timeout=1.0):
        return self._retry(lambda: self.board.call(key, value, timeout=timeout))

    def query(self, key, value="", reply="", timeout=1.0):
        return self._retry(lambda: self.board.query(key, value, reply=reply, timeout=timeout))

    def close(self):
        self.board.close()


class RemoteBoard:
    """Board-like (call/query) object for another process; forwards over a multiprocessing pipe."""

    def __init__(self, conn):
        self.conn = conn

    def _rpc(self, *msg):
        self.conn.send(msg)
        ok, result = self.conn.recv()
        if not ok:
            raise RuntimeError(result)
        return result

    def call(self, key, value="", timeout=2.0):
        return self._rpc("call", key, value)

    def query(self, key, value="", reply="", timeout=2.0):
        return self._rpc("query", key, value, reply)

    def close(self):
        self.conn.close()


def serve(conn, hub):
    """Run in a thread of the owning process: execute the other process's board calls."""
    while True:
        try:
            op, *args = conn.recv()
        except (EOFError, OSError):
            return
        try:
            result = hub.call(*args) if op == "call" else hub.query(args[0], args[1], reply=args[2])
            conn.send((True, result))
        except Exception as e:
            conn.send((False, f"{type(e).__name__}: {e}"))


def to_pcm16(audio, sr, gain=1.0):
    """float or int16 mono audio at `sr` -> int16 at 16 kHz."""
    a = np.asarray(audio)
    a = a.astype(np.float32) / 32768 if a.dtype == np.int16 else a.astype(np.float32)
    if sr != SAMPLE_RATE:
        from scipy.signal import resample_poly
        g = np.gcd(int(sr), SAMPLE_RATE)
        a = resample_poly(a, SAMPLE_RATE // g, int(sr) // g).astype(np.float32)
    if gain != 1.0:
        a = np.tanh(a * gain)  # louder without hard clipping
    return (np.clip(a, -1, 1) * 32767).astype(np.int16)


class AtechAudio:
    """Microphone in and speaker out through the board (firmware: atech/robot_arm/project.yaml)."""

    def __init__(self, hub):
        self.hub = hub
        hub.on_reset = self._restore
        self.listener = None
        self.running = threading.Event()
        self._busy_until = 0.0  # when the audio already queued on the board finishes
        self._pending = np.zeros(0, np.int16)

    # microphone
    def start_mic(self, listener):
        self.listener = listener
        self.running.set()
        threading.Thread(target=self._mic_loop, daemon=True).start()
        self.hub.call("mic_start")
        self.hub.call("speak_volume", str(config.BOARD_VOLUME))

    def stop_mic(self):
        self.running.clear()
        try:
            self.hub.call("mic_stop")
        except Exception:
            pass

    def _restore(self):
        if self.running.is_set():
            self.hub.board.call("mic_start")
        self.hub.board.call("speak_volume", str(config.BOARD_VOLUME))
        self._busy_until = 0.0

    def _mic_loop(self):
        from .voice import BLOCK
        while self.running.is_set():
            try:
                for ev in self.hub.board.events(keys=["mic_pcm"], poll_interval=0.2):
                    if not self.running.is_set():
                        return
                    self._pending = np.concatenate(
                        [self._pending, np.frombuffer(base64.b64decode(ev.value), dtype=np.int16)])
                    while len(self._pending) >= BLOCK:
                        self.listener.feed(self._pending[:BLOCK].copy())
                        self._pending = self._pending[BLOCK:]
            except Exception as e:
                print("mic stream error:", e)
                time.sleep(0.5)

    # speaker
    def play(self, audio, sr):
        pcm = to_pcm16(audio, sr, config.BOARD_GAIN)
        for i in range(0, len(pcm), CHUNK):
            chunk = pcm[i:i + CHUNK]
            b64 = base64.b64encode(chunk.tobytes()).decode()
            while True:  # the board's ring holds ~2 s; wait for room instead of dropping audio
                try:
                    self.hub.call("speak_push", b64)
                    break
                except Exception as e:
                    if "full" not in str(e):
                        raise
                    time.sleep(0.03)
            self._busy_until = max(time.time(), self._busy_until) + len(chunk) / SAMPLE_RATE
        time.sleep(max(0.0, self._busy_until - time.time()) + 0.1)  # return when it has been heard

    def stop_playback(self):
        self.hub.call("speak_stop")
        self._busy_until = 0.0


def use_board_audio():
    return config.AUDIO_BACKEND == "atech"
