import os


def _load_env():
    """Read .env so `python -m tutor.mirror` works without `make` exporting it (real env vars win)."""
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
    if not os.path.exists(path):
        return
    for line in open(path):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip("\"'"))


_load_env()

LEADER_PORT = os.getenv("LEADER_PORT", "/dev/cu.usbmodem5B901009391")
FOLLOWER_PORT = os.getenv("FOLLOWER_PORT", "/dev/cu.usbmodem5B901018501")
CAMERA_INDEX = int(os.getenv("CAMERA_INDEX", "0"))
# Follower hardware: "feetech" (Feetech USB servo board on FOLLOWER_PORT) or "atech" (Atech board, robot_arm module).
FOLLOWER_BACKEND = os.getenv("FOLLOWER_BACKEND", "feetech").lower()
AUDIO_BACKEND = os.getenv("AUDIO_BACKEND", "computer").lower()  # "atech": mic/speaker on the Atech board (ports 13-14 / 10-11)
BOARD_VOLUME = float(os.getenv("BOARD_VOLUME", "1.0"))  # board speaker hardware volume, 0..1
BOARD_GAIN = float(os.getenv("BOARD_GAIN", "2.5"))  # extra software gain with soft clipping (1 = none)
ATECH_PORT = os.getenv("ATECH_PORT", "")  # empty = first Atech board on USB (`atech ports` lists them)

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")

# VLM provider: Nebius Token Factory if NEBIUS_API_KEY is set, else Hugging Face router.
# Both are OpenAI-compatible; override with VLM_BASE_URL / VLM_MODEL / VLM_API_KEY.
if os.getenv("NEBIUS_API_KEY"):
    _base, _key = "https://api.tokenfactory.nebius.com/v1/", os.environ["NEBIUS_API_KEY"]
    _model = "MiniMaxAI/MiniMax-M3.1-Flash"  # vision, ~0.9s per reply (Gemma-3-27B: ~2s)
else:
    _base, _key = "https://router.huggingface.co/v1", os.getenv("HF_TOKEN", "")
    _model = "Qwen/Qwen2.5-VL-72B-Instruct"
VLM_BASE_URL = os.getenv("VLM_BASE_URL", _base)
VLM_API_KEY = os.getenv("VLM_API_KEY", _key)
VLM_MODEL = os.getenv("VLM_MODEL", _model)

WHISPER_MODEL = os.getenv("WHISPER_MODEL", "small.en")  # local CPU; "base.en" is ~3x faster but less accurate (needs a download)

TTS_VOICE = os.getenv("TTS_VOICE", "Samantha")  # macOS voice; `say -v ?` lists them
LANGS = tuple(os.getenv("LANGS", "en").split(","))  # spoken languages; LANGS=en,sv needs WHISPER_MODEL=small
SV_VOICE = os.getenv("SV_VOICE", "alma")  # Piper Swedish voice in models/: alma, lisa or nst
REPLY_RULE = {"en": "Always reply in English, even if the book is in another language.",
              "sv": "Always reply in Swedish (svenska), even if the book is in another language."}.get(
    LANGS[0] if len(LANGS) == 1 else "", "Reply in the language of the student's latest message (English or Swedish).")

_models = os.path.join(os.path.dirname(DATA_DIR), "models")
KOKORO_MODEL = os.path.join(_models, "kokoro-v1.0.onnx")
KOKORO_VOICES = os.path.join(_models, "voices-v1.0.bin")
KOKORO_VOICE = os.getenv("KOKORO_VOICE", "af_heart")  # e.g. af_bella, af_nicole, am_adam, bf_emma
KOKORO_SPEED = float(os.getenv("KOKORO_SPEED", "1.1"))
KOKORO_LANG = "en-gb" if KOKORO_VOICE.startswith("b") else "en-us"
