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

On a new Mac (three USB ports: Atech board, leader servo board, wrist camera; a hub only works if each needs a *data* port):
```
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt   # includes atech
cp .env.example .env          # then set FOLLOWER_BACKEND=atech, ATECH_PORT, LEADER_PORT, NEBIUS_API_KEY
.venv/bin/atech ports         # the Atech board (Espressif USB JTAG/serial)
make ports                    # the leader's servo board
make cameras                  # CAMERA_INDEX
.venv/bin/atech check         # robot_arm: OK — responding (needs the 12 V supply in the power jack)
PYTHONPATH=. .venv/bin/python -m tutor.mirror   # mirroring only; Ctrl-C releases torque
make copilot                  # the full tutor
```
Pose the leader roughly like the follower before starting: the follower ramps to the leader's pose over 2 s.

