import os

LEADER_PORT = os.getenv("LEADER_PORT", "/dev/cu.usbmodem5B901009391")
FOLLOWER_PORT = os.getenv("FOLLOWER_PORT", "/dev/cu.usbmodem5B901018501")
CAMERA_INDEX = int(os.getenv("CAMERA_INDEX", "0"))

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")

# VLM provider: Nebius Token Factory if NEBIUS_API_KEY is set, else Hugging Face router.
# Both are OpenAI-compatible; override with VLM_BASE_URL / VLM_MODEL / VLM_API_KEY.
if os.getenv("NEBIUS_API_KEY"):
    _base, _key = "https://api.tokenfactory.nebius.com/v1/", os.environ["NEBIUS_API_KEY"]
    _model = "google/gemma-3-27b-it"  # vision-capable, ~2s per reply on Nebius
else:
    _base, _key = "https://router.huggingface.co/v1", os.getenv("HF_TOKEN", "")
    _model = "Qwen/Qwen2.5-VL-72B-Instruct"
VLM_BASE_URL = os.getenv("VLM_BASE_URL", _base)
VLM_API_KEY = os.getenv("VLM_API_KEY", _key)
VLM_MODEL = os.getenv("VLM_MODEL", _model)

WHISPER_MODEL = os.getenv("WHISPER_MODEL", "small.en")  # runs locally on CPU

TTS_VOICE = os.getenv("TTS_VOICE", "Samantha")  # macOS voice; `say -v ?` lists them
WHISPER_LANG = os.getenv("WHISPER_LANG", "en")
