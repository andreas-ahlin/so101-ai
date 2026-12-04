"""Vision-language model client (OpenAI-compatible; default Hugging Face router + Qwen2.5-VL)."""
import base64
import json
import re

import cv2
from openai import OpenAI

from . import config

SYSTEM = """You are a friendly, concise AI tutor with a robot arm. You see the student's paper/book \
through a camera. The student talks to you; your reply is spoken aloud, so keep it to 1-3 short sentences.

Always answer with ONE JSON object and nothing else:
{"speech": "<what you say>",
 "point": {"x": <int>, "y": <int>} or null,
 "gesture": "high_five" or null}

- "point": pixel coordinates in the image you were given (origin top-left) of the exact spot on the \
paper to point at while you explain (a word, number, line of an equation, figure). null if not needed.
- "gesture": "high_five" ONLY when the student has just done something correct. Otherwise null.
- If the paper is not visible or the work is unreadable, say so and ask them to adjust it."""

MAX_W = 768

SYSTEM_TALK = """You are a friendly, concise AI tutor with a robot arm. The arm holds the camera you see through, and \
you control it. The student talks to you and your reply is spoken aloud: answer in 1-3 short sentences, \
plain text, no markdown or lists. Help them reason toward the answer rather than just giving it away, \
unless they ask for it.

If you cannot see the paper well enough (blurry, cut off, too far, bad angle, paper not in view), do NOT \
pretend to read it. Instead say something natural like "Let me take a better look" or "Hold on, I'll adjust \
the arm", and nothing more. Start such a reply with one extra first line in exactly this form (it is not \
spoken): ADJUST: <short hint, e.g. move closer / move left / tilt down / raise higher / paper not in view>
Then you will get a new view automatically and can continue. Never use the ADJUST line when the view is fine."""


def encode_image(frame):
    h, w = frame.shape[:2]
    scale = min(1.0, MAX_W / w)
    if scale < 1.0:
        frame = cv2.resize(frame, (int(w * scale), int(h * scale)))
    ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
    return "data:image/jpeg;base64," + base64.b64encode(buf).decode(), scale, frame.shape[1::-1]


def parse_reply(text):
    m = re.search(r"\{.*\}", text, re.S)
    try:
        d = json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        d = {}
    speech = d.get("speech") or (text.strip() if not m else "")
    pt = d.get("point")
    point = (float(pt["x"]), float(pt["y"])) if isinstance(pt, dict) and "x" in pt and "y" in pt else None
    gesture = d.get("gesture") if d.get("gesture") in ("high_five",) else None
    return {"speech": speech, "point": point, "gesture": gesture}


class Tutor:
    def __init__(self, system=SYSTEM):
        if not config.VLM_API_KEY:
            raise RuntimeError("Set NEBIUS_API_KEY (or HF_TOKEN / VLM_API_KEY) first")
        self.system = system
        self.client = OpenAI(base_url=config.VLM_BASE_URL, api_key=config.VLM_API_KEY)
        self.history = []  # text-only past turns; only the newest message carries an image

    def respond(self, student_text, frame):
        url, scale, _ = encode_image(frame)
        user = {"role": "user", "content": [
            {"type": "image_url", "image_url": {"url": url}},
            {"type": "text", "text": student_text},
        ]}
        msgs = [{"role": "system", "content": self.system}, *self.history, user]
        out = self.client.chat.completions.create(model=config.VLM_MODEL, messages=msgs, max_tokens=300)
        reply = parse_reply(out.choices[0].message.content)
        self.history += [{"role": "user", "content": student_text},
                         {"role": "assistant", "content": json.dumps(
                             {"speech": reply["speech"], "gesture": reply["gesture"]})}]
        self.history = self.history[-12:]
        if reply["point"]:  # back to original frame pixels
            reply["point"] = (reply["point"][0] / scale, reply["point"][1] / scale)
        return reply

    def stream(self, student_text, frame):
        """Yield the plain-text reply in small pieces as the model generates it."""
        url, _, _ = encode_image(frame)
        user = {"role": "user", "content": [
            {"type": "image_url", "image_url": {"url": url}},
            {"type": "text", "text": student_text},
        ]}
        msgs = [{"role": "system", "content": self.system}, *self.history, user]
        full = []
        try:
            for chunk in self.client.chat.completions.create(
                    model=config.VLM_MODEL, messages=msgs, max_tokens=300, stream=True):
                piece = chunk.choices[0].delta.content if chunk.choices else None
                if piece:
                    full.append(piece)
                    yield piece
        finally:
            self.history += [{"role": "user", "content": student_text},
                             {"role": "assistant", "content": "".join(full)}]
            self.history = self.history[-12:]


def strip_adjust(pieces, out):
    """Drop a leading 'ADJUST: <hint>' line from streamed text; the hint goes to out['hint'] (shown to the operator, not spoken)."""
    buf, decided = "", False

    def hint_of(line):
        out["hint"] = line.split(":", 1)[-1].strip() or "adjust the view"
        print(f">>> OPERATOR: move the arm - {out['hint']}")

    for p in pieces:
        if decided:
            yield p
            continue
        buf += p
        if "\n" in buf or (len(buf) >= 6 and not buf.upper().startswith("ADJUST")):
            decided = True
            if buf.upper().startswith("ADJUST"):
                line, _, buf = buf.partition("\n")
                hint_of(line)
            if buf:
                yield buf
    if not decided and buf:
        if buf.upper().startswith("ADJUST"):
            hint_of(buf)
        else:
            yield buf
