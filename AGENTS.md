# AGENTS.md – project notes for AI agents and contributors

Hackathon project (Fixathon): an **AI study tutor** built around two SO-101 robot arms
(leader + follower, Feetech STS3215 servos) and a wrist camera. The **human steers the follower with the
leader arm**; a vision-language model (VLM) sees the camera, listens, speaks and runs a scripted tutoring
session, *acting as if it steers the arm itself*. The AI never moves the arm.

## Run it
```
make copilot      # English (default): arm mirroring + camera window + voice tutor
make copilot-sv   # Swedish experiment (KB-Whisper + Piper), see "Languages"
make view         # arm mirroring + camera only (no AI)
make models       # list models available on the Nebius endpoint
PYTHONPATH=. .venv/bin/python -m pytest -q tests
```
Window keys: `q` quit, `n` skip the current camera search (operator override). Ctrl-C also quits and releases torque.
Setup: Python 3.12 venv, `pip install -r requirements.txt`, `.env` (git-ignored, see `.env.example`) with ports,
`CAMERA_INDEX` and `NEBIUS_API_KEY`. Kokoro model files go in `models/` (git-ignored, see README).
**Never commit `.env`, keys or `models/`.** Only one process can open the camera at a time.

## Architecture (all under `tutor/`, entry point `scripts/run_copilot.py`)
- `run_copilot.py`: main process = camera window loop + `session_loop` thread (voice, VLM) + **subprocess**
  `python -m tutor.mirror` (arm mirroring). `VoiceIO` mutes the mic while the tutor speaks/thinks.
- `mirror.py`/`arm.py`: leader→follower mirroring via `scservo_sdk` (ticks 0–4095, 1 Mbaud). Ramps to the leader pose
  on start; releases follower torque on SIGINT/SIGTERM.
- `atech_arm.py`: `AtechFollower`, same interface as `arm.Follower`, for a follower driven by an **Atech board**
  (`FOLLOWER_BACKEND=atech`, see "Atech follower" below). `mirror.make_follower()` picks the backend.
- `session.py`: scripted session state machine (see below). IO is injectable → unit-testable (`tests/test_tutor.py`).
- `vlm.py`: `Tutor` (OpenAI-compatible client; `stream`, `respond`, `sees` yes/no check), system prompts, hidden marker
  parsing (`strip_adjust`: first line `ADJUST` / `SOLVED` is stripped, never spoken or printed).
- `voice.py`: `Listener` (energy VAD, hands-free), `transcribe` (faster-whisper), `Speaker` (Kokoro ONNX, optional Piper for
  Swedish, fallback macOS `say`; synth and playback on separate threads, sentence-by-sentence streaming).
- `config.py`: env-driven config. `camera.py`: threaded camera. `pointing.py`, `motions.py`, `scripts/teach.py`: an
  **unused** earlier experiment (AI-driven pointing/high five). `lerobot` targets in the Makefile (record/train/run-policy)
  are from the original scaffold and not used by the tutor.

## Atech follower (branch `atech-follower`, 2026-12-05)
The follower SO-101 can be driven by an Atech 14-port board (ESP32-S3) instead of the Feetech USB servo board.
The leader stays on its Feetech board (`LEADER_PORT`). Firmware project: `atech/robot_arm/` (read its README).
Setting up a new Mac: follow the checklist in README.md, "Follower on an Atech board".
- Wiring: Robot Arm module on board **port 3** (`swap_lines: true` is required: default lines got no servo answer),
  Power Jack on **port 2** with a **12 V** supply for the 12 V arm (unregulated straight to the servos; 5 V arm = 5 V supply).
- `.env`: `FOLLOWER_BACKEND=atech`, `ATECH_PORT=/dev/cu.usbmodem…` (`atech ports`; empty = first Atech board).
  `FOLLOWER_PORT` is then unused. `LEADER_PORT` differs per Mac: find it with `make ports`.
- How it talks: `atech` SDK over USB serial, one confirmed JSON action per move (`robot_arm_move_all`, all 6 joints).
  Raw ticks, same as Feetech, so no calibration change; firmware only writes goal position + torque.
  `move_to` lets the servos interpolate (`timeMs`) instead of stepping. Unchanged poses are not re-sent.
- Measured on hardware: move round trip **~3 ms (~340/s)**, read ~4 ms. Fast enough for mirroring; no streaming change needed.
- Only one program can hold the board's port: close browser tabs using Web Serial and any `atech monitor` first.
- `scripts/teleop_view.py` (`make view`) still has its own Feetech-only follower code; use `make copilot` or
  `python -m tutor.mirror` for the Atech follower.
- Tested: `atech check` OK, small base moves (±80 ticks) land within ~6 ticks, unit tests `tests/test_atech_arm.py`.
  **Not yet tested: leader→follower mirroring with the Atech follower** (the first Mac's only hub had one data port).

## The session script (`tutor/session.py`)
Quiet until a greeting (hi/hello/hey/hej…) → operator raises camera until the VLM sees a face (2 hits in last 3 checks)
→ "How are you doing today?" → "What do you want to study today?" → if the answer mentions a book (or "yes" after we ask
"Do you have a textbook with you?") → search for an open book (1 hit) → wait 3 s → "Great, I have read your theory, where do
you want to begin?" → search for paper (2 of last 3) → "Please write the question down on your paper." → tutoring loop
(`SYSTEM_TUTOR`, hidden `SOLVED` marker ends it) → search for face → "Good job, high five!" → quiet.
Searches time out after 90 s and carry on so the demo never stalls. The tutor "re-looks" rarely: hidden `ADJUST` marker (or
phrase regex fallback) → silently waits 6 s (the operator moves the arm) → re-asks with the new frame (max 2 retries).
Persona rules from the user: don't tell the operator when to move; only rarely say something like "I'm taking a closer look";
act as if you steer the arm yourself.

## Models and providers
- VLM: Nebius Token Factory (`https://api.tokenfactory.nebius.com/v1/`, key in `NEBIUS_API_KEY`).
  Default `MiniMaxAI/MiniMax-M3.1-Flash` (~0.8–1.1 s, reads the textbook). Tested with a real camera frame:
  `google/gemma-3-27b-it` works (~2 s, previous default), `meta-models/muse-spark-open` works (~1.1 s);
  Kimi-K3, Qwen3.8-27B, GLM-5.3-Flash, Nemotron-3.5-Super-VL, Inkling-2-Small returned empty text; Nemotron-3.5-Lightning has no
  image input; Qwen2.5-VL isn't hosted. MiniMax does hidden reasoning, so **yes/no checks need `max_tokens≥40`** (5 returns empty).
  Nebius occasionally returns 502 "engine unavailable"; client uses `timeout=15, max_retries=1` and the search loop retries.
- STT: local faster-whisper, `small.en` (int8, 8 threads, beam 1) ≈ 1 s per sentence, accurate on numbers.
  `base.en` is faster but its download stalled on flaky Wi-Fi; HF downloads are slow unauthenticated.
- TTS: Kokoro ONNX (`models/kokoro-v1.0.onnx`, `voices-v1.0.bin`), voice `am_michael` chosen by the user (set in `.env` as
  `KOKORO_VOICE`; others auditioned: af_heart, af_bella, af_nicole, af_sarah, bf_emma, am_adam, bm_george). ~0.4 s per short sentence.
  British `b*` voices auto-select `en-gb`.

## Languages
Default is English only. Swedish (`LANGS=sv`, `make copilot-sv`) uses `KBLab/kb-whisper-small` (forced Swedish, ~0.8 s, accurate) +
Piper voices (`models/sv_SE-{alma,lisa,nst}-medium.onnx` from `rhasspy/piper-voices`, default `alma`, `SV_VOICE`) and Swedish phrases
in `session.PHRASES`. Mixed mode (`LANGS=en,sv`, multilingual `small`) was bad: auto language detection mishears short clips
("Hej" → "Hey"); it now decodes both languages and keeps the more probable, but is slower. User chose English as the focus.

## Hard-won lessons (read before debugging)
1. **GIL starvation**: `scservo_sdk` opens serial with `timeout=0` and busy-waits in Python, which stalled every other thread
   (TTS/STT/network took ~2 min). Arm mirroring MUST stay in its own process (`tutor/mirror.py`).
2. Whisper `small.en` first download stalled on bad Wi-Fi; check the cache (`~/.cache/huggingface/hub`).
3. Harmless macOS warning on start: duplicate AVF classes in cv2 vs av dylibs.
4. Don't name scratch scripts after packages (`h2.py`, `mlx.py` shadow `h2`/`mlx` and break imports).
5. Camera indices on the dev Mac: 0 = USB wrist camera, 1 = iPhone, 2 = FaceTime. A bad USB adapter made the camera vanish once.
6. VLM sometimes says "let me take a closer look" without the marker; `LOOK_PHRASE` regex handles it.
7. Paper detection flickered yes/no; fixed with a clearer question and "2 of last 3" confirmation. Only tested on synthetic/one
   scene; tune `PAPER_Q` with real views if it still fails.

## Tested so far
- Atech follower: board, servos and small moves verified on hardware; mirroring with the leader not yet (see above).
- Unit tests (5, incl. a full simulated session) pass. Arm mirroring + camera view verified on hardware by the user ("worked perfectly").
- Voice pipeline verified through "How are you doing today?" → textbook → book/paper search on real hardware; the full ending
  (tutoring → SOLVED → face → high five) has NOT been verified on hardware.
- STT/TTS latency measured on generated speech (numbers above), not with the live mic in a noisy room.

## Ideas / open work
- Was benchmarking `mlx-whisper` (`mlx-community/whisper-large-v3-turbo`, Metal GPU) as a faster and more accurate STT; not finished
  or integrated (`pip install mlx-whisper` is not in requirements).
- Lower VAD end-silence (currently ~0.6 s), overlap STT with VLM prep, cloud TTS (ElevenLabs/OpenAI) if the voice must sound more natural.
- Tune the SOLVED detection and search thresholds on real sessions; consider a different VLM if handwriting is misread.
- Credits/keys were provided by the hackathon organisers; revoke the Nebius key after the event.

## Board audio (mic + speaker on the Atech board)

- Firmware `atech/robot_arm/project.yaml`: microphone on ports 13/14, speaker on ports 10/11, plus custom code.
  Mic: actions `mic_start`/`mic_stop`, event `mic_pcm` (base64 int16, 16 kHz, 960 samples = 60 ms).
  Speaker: `speak_push` (base64 PCM, <=3200 bytes, rejects with "full" when its 2 s ring is full), `speak_stop`,
  `speak_volume`; a FreeRTOS task drains the ring so arm commands are never blocked.
- Enable with `AUDIO_BACKEND=atech` in `.env` (default `computer`). Reflash after firmware changes:
  `cd atech/robot_arm && atech build . && atech upload .` (12 V connected, close Web Serial tabs / `atech monitor`).
- Only one process can hold the board's USB port. `tutor/atech_hub.py`: the main process owns the `Hub`; the arm
  subprocess (`tutor.mirror.run_remote`, spawn context) uses a `RemoteBoard` over a pipe. `AtechAudio` bridges mic
  events into `Listener.feed()` and resamples/chunks TTS into `speak_push`.
- Status: firmware compiles and Python is unit-tested with a fake board; NOT yet verified on hardware.

## Screen recording

`run_copilot.py` records by default: `tutor/recorder.py` tees stdout and draws the latest terminal lines
over the camera view (tutor lines in green), saved as `recordings/rafiki-<timestamp>.mp4` (git-ignored, 20 fps,
with audio: user mic + tutor speech, mixed on the video clock via `recorder.tap()` in `Listener.feed` / `Speaker._play`, muxed with PyAV at exit). Disable with `--no-record`.
