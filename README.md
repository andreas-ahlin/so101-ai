# so101-ai

> Agents/contributors: read [AGENTS.md](AGENTS.md) first (architecture, what was tested, lessons learned).

Control SO-101 arms with AI using [LeRobot](https://github.com/huggingface/lerobot) + Hugging Face models (SmolVLA, ACT, ...).

## Setup
```
cp .env.example .env     # ports prefilled from your teleop script; set HF_USER
.venv/bin/hf auth login  # needed to push datasets / pull models
make cameras             # pick CAMERA_INDEX
```
(venv already created with `lerobot[feetech,smolvla]`; recreate with Python 3.12 + `pip install -r requirements.txt`.)

## Workflow
1. `make calibrate-follower` / `make calibrate-leader` (LeRobot's calibration differs from your raw script; one-time)
2. `make teleop` – leader drives follower, camera streamed in Rerun
3. `make record TASK="..."` – record ~50 demos to `$HF_USER/so101_demo`
4. `make train` – fine-tune `lerobot/smolvla_base` (MPS on Mac; slow — use Colab/cloud GPU for serious runs)
5. `make run-policy` – model drives the arm from camera + state

Safety: keep a hand near the power supply; start policies with the arm in a clear workspace.


## AI tutor (live voice + camera + VLM, you steer the arm)

You move the leader arm; the follower mirrors it. The VLM sees the wrist camera, listens hands-free and answers out loud, streaming sentence by sentence.

```
# put NEBIUS_API_KEY in .env (git-ignored); never commit keys
make models     # list models on your endpoint (default: MiniMaxAI/MiniMax-M3.1-Flash)
make copilot    # arm mirroring + camera window + scripted study session (tutor/session.py); q in the window quits
```
Speech-to-text is local (faster-whisper; first run downloads ~480 MB), text-to-speech is Kokoro (local neural voice; change with `KOKORO_VOICE`, e.g. af_bella, am_adam, bf_emma), falling back to macOS `say` if the model files are missing. Download them once into `models/` (git-ignored):
```
mkdir -p models && cd models
curl -LO https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx
curl -LO https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin
```
`scripts/teach.py` and `tutor/pointing.py` hold an unused experiment for AI-driven pointing and high fives.

## Follower on an Atech board (optional)

The follower arm can run from an Atech 14-port board instead of the Feetech servo board; the leader is unchanged.
Details, wiring and power: [atech/robot_arm/README.md](atech/robot_arm/README.md).

### Setup checklist for a new Mac

1. **Code:** `git clone https://github.com/andreas-ahlin/so101-ai && cd so101-ai`, then
   `python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt` (includes `atech`).
   No Python 3.12? `brew install python@3.12` first.
2. **USB:** Atech board, leader servo board and wrist camera each in a port that carries data.
   Three USB ports, or a hub with enough *data* ports: Apple's USB-C Digital AV Multiport Adapter has only one,
   and its USB-C port is power only.
3. **Ports:** `.venv/bin/atech ports` (the Atech board, Espressif "USB JTAG/serial debug unit"),
   `make ports` (the leader's servo board), `make cameras` (`CAMERA_INDEX`).
4. **`.env`:** `cp .env.example .env`, then set `FOLLOWER_BACKEND=atech`, `ATECH_PORT`, `LEADER_PORT`,
   `CAMERA_INDEX`, `NEBIUS_API_KEY` and `KOKORO_VOICE=am_michael`. Never commit `.env`.
5. **Power:** clear the arm's reach, plug the **12 V** supply into the power jack on board port 2, then
   `.venv/bin/atech check` → `robot_arm: OK — responding`. The arm goes stiff but does not move.
6. **Mirroring first:** pose the leader roughly like the follower (the follower ramps to the leader's pose over 2 s), then
   `PYTHONPATH=. .venv/bin/python -m tutor.mirror`. Ctrl-C stops it and releases torque, so keep a hand near the arm.
7. **Then the full tutor:** `make copilot`. The first run downloads Whisper (~480 MB); the Kokoro voice files go in
   `models/` (see "AI tutor" above).

Only one program can hold the Atech board's USB port: close browser tabs using Web Serial and any `atech monitor` first.

