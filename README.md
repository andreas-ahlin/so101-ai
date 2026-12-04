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
