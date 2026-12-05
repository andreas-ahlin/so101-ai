include .env
export
LR = .venv/bin
CAM = {front: {type: opencv, index_or_path: $(CAMERA_INDEX), width: $(CAMERA_WIDTH), height: $(CAMERA_HEIGHT), fps: $(CAMERA_FPS)}}
ROBOT = --robot.type=so101_follower --robot.port=$(FOLLOWER_PORT) --robot.id=my_follower --robot.cameras="$(CAM)"
TELEOP = --teleop.type=so101_leader --teleop.port=$(LEADER_PORT) --teleop.id=my_leader
TASK ?= Pick up the object and place it in the box
DATASET ?= so101_demo
POLICY ?= lerobot/smolvla_base
# Local checkpoint dir or HF repo
CKPT ?= outputs/$(DATASET)/checkpoints/last/pretrained_model

ports:      ; $(LR)/lerobot-find-port
cameras:    ; $(LR)/lerobot-find-cameras opencv
calibrate-follower: ; $(LR)/lerobot-calibrate --robot.type=so101_follower --robot.port=$(FOLLOWER_PORT) --robot.id=my_follower
calibrate-leader:   ; $(LR)/lerobot-calibrate --teleop.type=so101_leader --teleop.port=$(LEADER_PORT) --teleop.id=my_leader
teleop:     ; $(LR)/lerobot-teleoperate $(ROBOT) $(TELEOP) --display_data=true
record:     ; $(LR)/lerobot-record $(ROBOT) $(TELEOP) --dataset.repo_id=$(HF_USER)/$(DATASET) --dataset.single_task="$(TASK)" --dataset.num_episodes=20 --display_data=true
train:      ; $(LR)/lerobot-train --policy.path=$(POLICY) --dataset.repo_id=$(HF_USER)/$(DATASET) --policy.device=mps --batch_size=16 --steps=20000 --output_dir=outputs/$(DATASET) --job_name=$(DATASET) --policy.push_to_hub=false
run-policy: ; $(LR)/lerobot-record $(ROBOT) --dataset.repo_id=$(HF_USER)/eval_$(DATASET) --dataset.single_task="$(TASK)" --dataset.num_episodes=3 --policy.path=$(CKPT)

view:       ; $(LR)/python scripts/teleop_view.py
models:     ; PYTHONPATH=. $(LR)/python scripts/list_models.py
copilot:    ; PYTHONPATH=. $(LR)/python scripts/run_copilot.py
copilot-sv: ; LANGS=sv WHISPER_MODEL=KBLab/kb-whisper-small PYTHONPATH=. $(LR)/python scripts/run_copilot.py
