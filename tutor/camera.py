import threading
import time

import cv2

from . import config


class Camera:
    """Reads in a background thread so .frame() is always the latest image."""

    def __init__(self, index=config.CAMERA_INDEX):
        self.cap = cv2.VideoCapture(index)
        if not self.cap.isOpened():
            raise RuntimeError(f"Cannot open camera {index}")
        self._frame = None
        self._stop = False
        threading.Thread(target=self._loop, daemon=True).start()
        while self._frame is None:
            time.sleep(0.05)

    def _loop(self):
        while not self._stop:
            ok, f = self.cap.read()
            if ok:
                self._frame = f

    def frame(self):
        return self._frame.copy()

    def close(self):
        self._stop = True
        time.sleep(0.1)
        self.cap.release()
