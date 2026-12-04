"""Speech: macOS `say` for TTS, push-to-talk mic + local Whisper (faster-whisper) for STT."""
import subprocess

import numpy as np
import sounddevice as sd
from faster_whisper import WhisperModel

from . import config

RATE = 16000
_model = None


def say(text, voice=None):
    cmd = ["say"] + (["-v", voice] if voice else []) + [text]
    subprocess.run(cmd, check=False)


def listen():
    """Press Enter to start, Enter to stop. Returns transcribed text."""
    input("[Enter] to start talking... ")
    chunks = []
    with sd.InputStream(samplerate=RATE, channels=1, dtype="int16",
                        callback=lambda d, *_: chunks.append(d.copy())):
        input("Listening... [Enter] to stop ")
    if not chunks:
        return ""
    audio = np.concatenate(chunks)
    global _model
    if _model is None:
        _model = WhisperModel(config.WHISPER_MODEL, device="cpu", compute_type="int8")
    segments, _ = _model.transcribe(audio.flatten().astype(np.float32) / 32768.0, language="en")
    return " ".join(s.text.strip() for s in segments).strip()
