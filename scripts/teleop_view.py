"""Leader arm drives follower arm; wrist camera shown live. No LeRobot calibration needed.

Usage: make view   (press q in the video window or Ctrl-C to stop)
"""
import os
import threading
import time

import cv2
from scservo_sdk import COMM_SUCCESS, PacketHandler, PortHandler

LEADER = os.getenv("LEADER_PORT", "/dev/cu.usbmodem5B901009391")
FOLLOWER = os.getenv("FOLLOWER_PORT", "/dev/cu.usbmodem5B901018501")
CAMERA_INDEX = int(os.getenv("CAMERA_INDEX", "0"))
IDS = range(1, 7)

stop = threading.Event()


def open_port(dev):
    p = PortHandler(dev)
    assert p.openPort() and p.setBaudRate(1000000), dev
    return p


def arm_loop():
    lp, fp = open_port(LEADER), open_port(FOLLOWER)
    lh, fh = PacketHandler(0), PacketHandler(0)

    def read(h, p, i):
        v, r, _ = h.read2ByteTxRx(p, i, 56)
        return v if r == COMM_SUCCESS else None

    def write_goal(i, v):
        fh.write2ByteTxRx(fp, i, 42, max(0, min(4095, int(v))))

    for i in IDS:
        fh.write1ByteTxRx(fp, i, 33, 0)
        fh.write1ByteTxRx(fp, i, 41, 50)
        fh.write2ByteTxRx(fp, i, 46, 600)
        fh.write1ByteTxRx(fp, i, 40, 1)

    # Ramp to the leader's pose first to avoid a jump
    cur = {i: read(fh, fp, i) for i in IDS}
    tgt = {i: read(lh, lp, i) for i in IDS}
    for s in range(1, 41):
        for i in IDS:
            if cur[i] is not None and tgt[i] is not None:
                write_goal(i, cur[i] + (tgt[i] - cur[i]) * s / 40)
        time.sleep(0.05)

    print("Following leader.")
    try:
        while not stop.is_set():
            for i in IDS:
                v = read(lh, lp, i)
                if v is not None:
                    write_goal(i, v)
            time.sleep(0.01)
    finally:
        for i in IDS:
            fh.write1ByteTxRx(fp, i, 40, 0)
        print("Stopped, follower torque released.")


def main():
    cap = cv2.VideoCapture(CAMERA_INDEX)
    if not cap.isOpened():
        raise SystemExit(f"Cannot open camera {CAMERA_INDEX} (check CAMERA_INDEX / camera permission)")
    t = threading.Thread(target=arm_loop, daemon=True)
    t.start()
    try:
        # cv2.imshow must run on the main thread on macOS
        while t.is_alive():
            ok, frame = cap.read()
            if ok:
                cv2.imshow("wrist camera (q to quit)", frame)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        t.join(timeout=3)
        cap.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
