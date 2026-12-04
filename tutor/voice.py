"""Speech I/O: always-on mic with voice-activity detection, local Whisper STT, macOS `say` TTS."""
import collections
import queue
import re
import subprocess
import threading

import numpy as np
import sounddevice as sd
from faster_whisper import WhisperModel

from . import config

RATE = 16000
BLOCK = 480  # 30 ms
_model = None


def load_whisper():
    global _model
    if _model is None:
        _model = WhisperModel(config.WHISPER_MODEL, device="cpu", compute_type="int8")
    return _model


def transcribe(audio):
    """audio: float32 mono 16 kHz."""
    segments, _ = load_whisper().transcribe(
        audio, language=config.WHISPER_LANG, vad_filter=True, condition_on_previous_text=False)
    return " ".join(s.text.strip() for s in segments).strip()


def clean_for_speech(text):
    return re.sub(r"[*#`_>]+", "", text).strip()


class Listener:
    """Yields complete utterances (float32 audio) as the user speaks, hands-free."""

    START_BLOCKS = 3      # ~90 ms of loud audio starts an utterance
    END_SILENCE = 27      # ~0.8 s of quiet ends it
    MIN_BLOCKS = 13       # ignore blips shorter than ~0.4 s
    MAX_BLOCKS = 1000     # 30 s cap

    def __init__(self):
        self.q = queue.Queue()
        self.muted = threading.Event()
        self.level = 0.0
        self.floor = None
        self.stream = sd.InputStream(samplerate=RATE, channels=1, dtype="int16",
                                     blocksize=BLOCK, callback=self._cb)

    def _cb(self, data, *_):
        if not self.muted.is_set():
            self.q.put(data[:, 0].copy())

    def start(self):
        self.stream.start()

    def stop(self):
        self.stream.stop()
        self.stream.close()

    def mute(self):
        self.muted.set()

    def unmute(self):
        while not self.q.empty():  # drop anything captured while muted
            self.q.get_nowait()
        self.muted.clear()

    def next_utterance(self, stop_event):
        pre = collections.deque(maxlen=10)
        buf, loud, silence, speaking = [], 0, 0, False
        while not stop_event.is_set():
            try:
                block = self.q.get(timeout=0.2)
            except queue.Empty:
                continue
            rms = float(np.sqrt(np.mean(block.astype(np.float32) ** 2)))
            self.level = rms
            if self.floor is None:
                self.floor = rms
            if not speaking:
                self.floor = 0.97 * self.floor + 0.03 * rms
            thr = max(self.floor * 3, 250.0)
            if not speaking:
                pre.append(block)
                loud = loud + 1 if rms > thr else 0
                if loud >= self.START_BLOCKS:
                    speaking, buf, silence = True, list(pre), 0
            else:
                buf.append(block)
                silence = 0 if rms > thr else silence + 1
                if silence >= self.END_SILENCE or len(buf) >= self.MAX_BLOCKS:
                    if len(buf) - silence >= self.MIN_BLOCKS:
                        return np.concatenate(buf).astype(np.float32) / 32768.0
                    pre.clear()
                    speaking, buf, loud = False, [], 0
        return None


class Speaker:
    """Speaks sentences in order on a background thread while later ones are still being generated."""

    def __init__(self, voice=config.TTS_VOICE):
        self.voice = voice
        self.q = queue.Queue()
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while True:
            text = self.q.get()
            try:
                subprocess.run(["say", "-v", self.voice, text], check=False)
            finally:
                self.q.task_done()

    def say(self, text):
        text = clean_for_speech(text)
        if text:
            self.q.put(text)

    def say_stream(self, pieces):
        """Consume streamed text, speaking each finished sentence. Returns the full text."""
        buf, full = "", []
        for piece in pieces:
            full.append(piece)
            buf += piece
            while True:
                m = re.search(r"[.!?:]\s|\n", buf)
                if not m:
                    break
                self.say(buf[:m.end()])
                buf = buf[m.end():]
        self.say(buf)
        return "".join(full)

    def wait(self):
        self.q.join()
