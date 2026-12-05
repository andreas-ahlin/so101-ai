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
        sys.stdout = self._real_stdout
        if self.writer:
            self.writer.release()
            print(f"Saved recording: {self.path}")
