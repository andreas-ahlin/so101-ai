"""List models on the configured VLM endpoint (to pick VLM_MODEL). Vision models usually have 'VL' in the name."""
from openai import OpenAI

from tutor import config

for m in sorted(OpenAI(base_url=config.VLM_BASE_URL, api_key=config.VLM_API_KEY).models.list(), key=lambda m: m.id):
    print(m.id)
