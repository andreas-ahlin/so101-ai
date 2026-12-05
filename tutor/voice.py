"""Speech I/O: always-on mic with voice-activity detection, local Whisper STT, Kokoro or macOS `say` TTS."""
import collections
import os
import queue
import re
import subprocess
import threading

import numpy as np
import sounddevice as sd
from faster_whisper import WhisperModel

from . import config, recorder

RATE = 16000
BLOCK = 480  # 30 ms
_model = None


def load_whisper():
    global _model
    if _model is None:
        _model = WhisperModel(config.WHISPER_MODEL, device="cpu", compute_type="int8", cpu_threads=8)
    return _model


lang = config.LANGS[0]  # language of the latest utterance; replies and spoken phrases follow it


def transcribe(audio):
    """audio: float32 mono 16 kHz. Picks English or Swedish and sets the module-level `lang`.

    Whisper's auto-detection is unreliable on short clips ("Hej" -> English), so unless it is
    confident we decode in both languages and keep the more probable transcript."""
    global lang
    model = load_whisper()
    kw = dict(vad_filter=True, condition_on_previous_text=False)
    if len(config.LANGS) == 1:
        segs, _ = model.transcribe(audio, language=config.LANGS[0], beam_size=1, **kw)
        lang = config.LANGS[0]
        return " ".join(s.text.strip() for s in segs).strip()
    segments, info = model.transcribe(audio, **kw)
    if info.language in config.LANGS and info.language_probability > 0.9:
        text, best = " ".join(s.text.strip() for s in segments).strip(), info.language
    else:
        scored = []
        for code in config.LANGS:
            segs = list(model.transcribe(audio, language=code, **kw)[0])
            if segs:
                conf = sum(s.avg_logprob for s in segs) / len(segs)
                scored.append((conf, code, " ".join(s.text.strip() for s in segs).strip()))
        if not scored:
            return ""
        _, best, text = max(scored)
    if text:
        lang = best
    return text


def clean_for_speech(text):
    return re.sub(r"[*#`_>]+", "", text).strip()


class Listener:
    """Yields complete utterances (float32 audio) as the user speaks, hands-free."""

    START_BLOCKS = 3      # ~90 ms of loud audio starts an utterance
    END_SILENCE = 20      # ~0.6 s of quiet ends it
    MIN_BLOCKS = 13       # ignore blips shorter than ~0.4 s
    MAX_BLOCKS = 1000     # 30 s cap

    def __init__(self, board_audio=None):
        """board_audio: an AtechAudio to take the mic from the Atech board instead of this computer."""
        self.q = queue.Queue()
        self.muted = threading.Event()
        self.level = 0.0
        self.floor = None
        self.board_audio = board_audio
        self.stream = None if board_audio else sd.InputStream(
            samplerate=RATE, channels=1, dtype="int16", blocksize=BLOCK, callback=self._cb)

    def _cb(self, data, *_):
        self.feed(data[:, 0].copy())

    def feed(self, block):
        """One BLOCK of int16 mono 16 kHz audio."""
        if not self.muted.is_set():
            recorder.tap(block, RATE)
            self.q.put(block)

    def start(self):
        if self.board_audio:
            self.board_audio.start_mic(self)
        else:
            self.stream.start()

    def stop(self):
        if self.board_audio:
            self.board_audio.stop_mic()
        else:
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
    """Speaks sentences in order. Kokoro (local neural TTS) when its model files exist, else macOS `say`.
    Synthesis and playback run on separate threads so the next sentence is ready as one finishes."""

    def __init__(self, board_audio=None):
        self.board_audio = board_audio  # play through the Atech board's speaker instead of this computer's
        self.kokoro = None
        if os.path.exists(config.KOKORO_MODEL) and os.path.exists(config.KOKORO_VOICES):
            from kokoro_onnx import Kokoro
            self.kokoro = Kokoro(config.KOKORO_MODEL, config.KOKORO_VOICES)
            self.kokoro.create("Hello.", voice=config.KOKORO_VOICE, lang=config.KOKORO_LANG)  # warm up
        self.piper = None
        sv = os.path.join(os.path.dirname(config.KOKORO_MODEL), f"sv_SE-{config.SV_VOICE}-medium.onnx")
        if "sv" in config.LANGS and os.path.exists(sv):
            from piper import PiperVoice
            self.piper = PiperVoice.load(sv)
        self.q = queue.Queue()      # text -> synth
        self.play_q = queue.Queue()  # audio -> speakers
        threading.Thread(target=self._synth, daemon=True).start()
        threading.Thread(target=self._play, daemon=True).start()

    def _synth(self):
        while True:
            text = self.q.get()
            try:
                if lang == "sv" and self.piper:
                    audio = np.concatenate([c.audio_float_array for c in self.piper.synthesize(text)])
                    self.play_q.put((audio, self.piper.config.sample_rate))
                elif lang == "sv":
                    subprocess.run(["say", "-v", config.SV_VOICE, text], check=False)
                elif self.kokoro:
                    audio, sr = self.kokoro.create(text, voice=config.KOKORO_VOICE,
                                                   speed=config.KOKORO_SPEED, lang=config.KOKORO_LANG)
                    self.play_q.put((audio, sr))
                else:
                    subprocess.run(["say", "-v", config.TTS_VOICE, text], check=False)
            except Exception as e:
                print("TTS error:", e)
            finally:
                self.q.task_done()

    def _play(self):
        while True:
            audio, sr = self.play_q.get()
            try:
                recorder.tap(audio, sr)
                if self.board_audio:
                    self.board_audio.play(audio, sr)
                else:
                    sd.play(audio, sr)
                    sd.wait()
            finally:
                self.play_q.task_done()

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
        self.play_q.join()
