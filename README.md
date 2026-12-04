# so101-ai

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


## AI tutor (camera + VLM + voice + arm)

The arm acts as a tutor: the VLM looks at the paper through the wrist camera, talks to the student, points at things with the arm, and high-fives correct answers.

```
export NEBIUS_API_KEY=...            # never commit keys; or HF_TOKEN=hf_...
PYTHONPATH=. .venv/bin/python scripts/list_models.py      # pick a vision model, set VLM_MODEL if needed
PYTHONPATH=. .venv/bin/python scripts/run_tutor.py --no-arm   # voice + vision only, arm stays still
```

One-time teaching (you move the leader arm, the follower mirrors; Enter saves):
```
PYTHONPATH=. .venv/bin/python scripts/teach.py pose look        # camera sees the paper
PYTHONPATH=. .venv/bin/python scripts/teach.py pose rest
PYTHONPATH=. .venv/bin/python scripts/teach.py pointing         # click 4 paper corners, then hover the tip over each
PYTHONPATH=. .venv/bin/python scripts/teach.py motion high_five
PYTHONPATH=. .venv/bin/python scripts/run_tutor.py
```
Speech-to-text runs locally (faster-whisper); text-to-speech uses macOS `say`.
