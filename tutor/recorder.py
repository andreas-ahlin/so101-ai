"""Records the camera view with the terminal output drawn over it, to recordings/*.mp4."""
import collections
import sys
import textwrap
import threading
import time
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

FPS = 20
MAX_LINES = 9
AUDIO_RATE = 16000
ACTIVE = None  # the running Recorder, if any


def tap(samples, sr):
    """Called by the mic (user) and speaker (tutor) paths with audio as it happens."""
    if ACTIVE:
        ACTIVE.add_audio(samples, sr)


class _Tee:
    """Passes stdout through unchanged and keeps the latest lines for the overlay."""

    def __init__(self, real, lines):
        self.real, self.lines, self.buf = real, lines, ""

    def write(self, s):
        self.real.write(s)
        self.buf += s
        *done, self.buf = self.buf.split("\n")
        for line in done:
            if line.strip() and "objc[" not in line:
                self.lines.extend(textwrap.wrap(line.rstrip(), 70) or [""])
        return len(s)

    def flush(self):
        self.real.flush()

    def __getattr__(self, name):
        return getattr(self.real, name)


class Recorder:
    def __init__(self, folder="recordings"):
        Path(folder).mkdir(exist_ok=True)
        self.path = str(Path(folder) / f"rafiki-{datetime.now():%Y%m%d-%H%M%S}.mp4")
        self.lines = collections.deque(maxlen=MAX_LINES)
        self.lock = threading.Lock()
        self.writer, self.start, self.written = None, None, 0
        self._real_stdout = sys.stdout
        sys.stdout = _Tee(sys.stdout, self.lines)
        self.audio = np.zeros(AUDIO_RATE * 60, np.float32)  # mic + tutor mixed, on the video's clock
        self.t0 = time.time()
        global ACTIVE
        ACTIVE = self

    def add_audio(self, samples, sr):
        """Mix `samples` in at the current time (mic blocks end now; a spoken sentence starts now)."""
        a = np.asarray(samples)
        a = a.astype(np.float32) / 32768 if a.dtype == np.int16 else a.astype(np.float32)
        if sr != AUDIO_RATE:
            from scipy.signal import resample_poly
            g = np.gcd(int(sr), AUDIO_RATE)
            a = resample_poly(a, AUDIO_RATE // g, int(sr) // g).astype(np.float32)
        with self.lock:
            start = int((time.time() - self.t0) * AUDIO_RATE)
            if sr == AUDIO_RATE and len(a) <= 960:  # a mic block: it was captured just before now
                start -= len(a)
            start = max(0, start)
            if start + len(a) > len(self.audio):
                self.audio = np.concatenate([self.audio, np.zeros(max(len(a), len(self.audio)), np.float32)])
            self.audio[start:start + len(a)] += a

    def overlay(self, frame):
        """Draw the latest terminal lines on a translucent panel at the bottom of the frame."""
        h, w = frame.shape[:2]
        lines = list(self.lines)
        if not lines:
            return frame
        line_h = max(16, h // 30)
        scale = line_h / 30
        panel_h = line_h * len(lines) + 10
        panel = frame.copy()
        cv2.rectangle(panel, (0, h - panel_h), (w, h), (0, 0, 0), -1)
        frame = cv2.addWeighted(panel, 0.6, frame, 0.4, 0)
        for i, line in enumerate(lines):
            y = h - panel_h + 5 + (i + 1) * line_h - 4
            color = (120, 255, 120) if line.startswith("Tutor") else (255, 255, 255)
            cv2.putText(frame, line, (8, y), cv2.FONT_HERSHEY_SIMPLEX, scale, color, 1, cv2.LINE_AA)
        return frame

    def write(self, frame):
        """Call often; frames are written at a steady FPS (repeating the last one if called late)."""
        if self.writer is None:
            h, w = frame.shape[:2]
            self.writer = cv2.VideoWriter(self.path, cv2.VideoWriter_fourcc(*"mp4v"), FPS, (w, h))
            self.start = time.time()
        due = int((time.time() - self.start) * FPS) + 1
        while self.written < due:
            self.writer.write(frame)
            self.written += 1

    def close(self):
        global ACTIVE
        ACTIVE = None
        sys.stdout = self._real_stdout
        if self.writer:
            self.writer.release()
            try:
                self._mux_audio()
            except Exception as e:
                print("Could not add audio to the recording:", e)
            print(f"Saved recording: {self.path}")

    def _mux_audio(self):
        import av
        seconds = self.written / FPS
        pcm = np.clip(self.audio[:int(seconds * AUDIO_RATE)], -1, 1)
        pcm = (pcm * 32767).astype(np.int16)
        tmp = self.path + ".tmp.mp4"
        with av.open(self.path) as src, av.open(tmp, "w") as out:
            vin = src.streams.video[0]
            vout = out.add_stream_from_template(vin)
            ain = out.add_stream("aac", rate=AUDIO_RATE)
            ain.layout = "mono"
            for packet in src.demux(vin):
                if packet.dts is None:
                    continue
                packet.stream = vout
                out.mux(packet)
            frame = av.AudioFrame.from_ndarray(pcm.reshape(1, -1), format="s16", layout="mono")
            frame.sample_rate = AUDIO_RATE
            for packet in ain.encode(frame):
                out.mux(packet)
            for packet in ain.encode(None):
                out.mux(packet)
        Path(tmp).replace(self.path)
