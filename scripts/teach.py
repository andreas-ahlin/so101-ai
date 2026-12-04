"""Teach the arm: poses, motions (e.g. high five) and pointing calibration.

  python scripts/teach.py pose look        # where the camera sees the paper
  python scripts/teach.py pose rest        # parked pose
  python scripts/teach.py motion high_five # record a gesture (default 4 s)
  python scripts/teach.py pointing         # calibrate pointing at the paper
  python scripts/teach.py play NAME        # replay a saved pose or motion

You move the LEADER arm; the follower mirrors it. Press Enter to save.
"""
import sys
import threading
import time

import cv2

from tutor import motions
from tutor.arm import Bus, Follower
from tutor.camera import Camera
from tutor.config import LEADER_PORT
from tutor.pointing import CORNERS


def mirror_until_enter(leader, follower, prompt):
    stop = threading.Event()

    def loop():
        while not stop.is_set():
            j = leader.read_all()
            if None not in j:
                follower.write_all(j)
            time.sleep(0.01)

    follower.enable()
    t = threading.Thread(target=loop, daemon=True)
    t.start()
    input(prompt + " [Enter] ")
    stop.set()
    t.join()
    return leader.read_all()


def click_corners(frame):
    pts = []
    win = "click paper corners: " + ", ".join(CORNERS) + " (any key when done)"

    def on_mouse(event, x, y, *_):
        if event == cv2.EVENT_LBUTTONDOWN and len(pts) < 4:
            pts.append([x, y])

    cv2.namedWindow(win)
    cv2.setMouseCallback(win, on_mouse)
    while True:
        img = frame.copy()
        for k, p in enumerate(pts):
            cv2.circle(img, tuple(p), 8, (0, 255, 0), -1)
            cv2.putText(img, CORNERS[k], (p[0] + 10, p[1]), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        cv2.imshow(win, img)
        if cv2.waitKey(30) != -1 and len(pts) == 4:
            break
    cv2.destroyAllWindows()
    cv2.waitKey(1)
    return pts


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    leader, follower = Bus(LEADER_PORT), Follower()
    try:
        if cmd == "pose":
            name = sys.argv[2]
            j = mirror_until_enter(leader, follower, f"Move the arm to the '{name}' pose, then")
            motions.save(name, {"joints": j})
            print("saved", name, j)
        elif cmd == "motion":
            name = sys.argv[2]
            secs = float(sys.argv[3]) if len(sys.argv) > 3 else 4
            mirror_until_enter(leader, follower, f"Get ready at the start position, then")
            for n in (3, 2, 1):
                print(n)
                time.sleep(1)
            traj = motions.record_trajectory(leader, follower, secs, on_start=lambda: print("GO!"))
            motions.save(name, {"trajectory": traj})
            print("saved", name, len(traj), "samples")
        elif cmd == "pointing":
            follower.enable()
            follower.move_to(motions.load("look")["joints"], duration=2)
            time.sleep(0.5)
            cam = Camera()
            frame = cam.frame()
            cam.close()
            image_corners = click_corners(frame)
            corner_joints = []
            for name in CORNERS:
                corner_joints.append(mirror_until_enter(
                    leader, follower, f"Hover the gripper tip just above the paper's {name} corner, then"))
            motions.save("pointing", {"image_corners": image_corners, "corner_joints": corner_joints})
            print("saved pointing calibration")
        elif cmd == "play":
            d = motions.load(sys.argv[2])
            follower.enable()
            if "joints" in d:
                follower.move_to(d["joints"], duration=2)
            else:
                follower.play(d["trajectory"])
        else:
            print(__doc__)
    finally:
        follower.torque(False)
        print("Follower torque released.")


if __name__ == "__main__":
    main()
