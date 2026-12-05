# robot_arm: firmware for the Atech board that drives the follower arm

Atech SDK project (`pip install atech`, pinned in `requirements.txt`) for the **Atech 14-port board**.
The board is already flashed with it; you only need this folder to change or re-flash the firmware.

## Hardware (as built and tested 2026-12-05)

| Board port | Module | Notes |
|---|---|---|
| 3 | Robot Arm (SO-101 servo bus) | UART port. **Needs `swap_lines: true`**: with the default lines no servo answered |
| 2 | Power Jack | **12 V supply for the 12 V SO-101.** A 12 V supply on a 5 V arm damages the servos. Never more than 12 V |
| 8 | USB-C (fixed) | USB to the computer (`/dev/cu.usbmodem*`, Espressif "USB JTAG/serial debug unit") |

The Robot Arm module passes the jack's voltage straight to the servos, unregulated. USB-C alone does not
power the arm: a silent arm with nothing in the jack is expected.

## Commands

```bash
atech validate .
atech build .        # first build downloads the ESP32 compiler (~2.4 GB, once)
atech upload .       # close any browser tab using the board (Web Serial) first: it holds the port
atech check          # reboots the board: robot_arm should say "OK — responding"
atech send robot_arm_read                 # -> robot_arm_positions [p1..p6]
atech send robot_arm_set_torque false     # let the arm go limp
```

If `atech build` says "PlatformIO CLI not found", activate the venv that has `atech` first.

## `my_modules/` (local overrides, picked up via `modules_path`)

- `robot_arm/`: the bundled module (atech 1.0.0a16) unchanged, except `sim.yaml` is turned -90°
  so `atech view` draws the module pointing outward from port 3, like the real one.
- `power_jack/`: picture-only module so `atech view` draws the power jack on port 2. No firmware
  (empty class, no setup/loop/events/actions). The SDK itself does not place power modules.

If you upgrade `atech`, the copied `robot_arm` driver stays at the 1.0.0a16 version; delete
`my_modules/robot_arm` to use the new bundled one (and lose the rotated picture).

## Actions the firmware accepts (used by `tutor/atech_arm.py`)

`robot_arm_move_all {"positions":[p1..p6],"timeMs":ms}`, `robot_arm_move_joint {"id","position","timeMs"}`,
`robot_arm_read` (answers with event `robot_arm_positions`, -1 = joint did not answer),
`robot_arm_set_torque true|false`, `robot_arm_center_all ms`, `robot_arm_play_slot n`.
Positions are raw servo ticks 0–4095, the same scale as the Feetech SDK, so the LeRobot calibration
stored in the servos is untouched (the firmware only writes goal position and torque).
