"""You steer the follower arm with the leader; the AI tutor watches the paper and talks with you.

  export NEBIUS_API_KEY=...
  PYTHONPATH=. .venv/bin/python scripts/run_copilot.py [--no-arm]

Voice: press Enter in the terminal to start talking, Enter again to send. 'q' in the video window quits.
"""
import sys
import threading
import time

import cv2

from tutor import voice
from tutor.arm import Bus, Follower
from tutor.camera import Camera
from tutor.config import LEADER_PORT
from tutor.vlm import SYSTEM_TALK, Tutor

stop = threading.Event()


def arm_loop():
    leader, follower = Bus(LEADER_PORT), Follower()
    follower.enable()
    start = leader.read_all()
    if None not in start:
        follower.move_to(start, duration=2)  # ramp to the leader pose, no jump
    print("Arm following leader.")
    try:
        while not stop.is_set():
            j = leader.read_all()
            if None not in j:
                follower.write_all(j)
            time.sleep(0.01)
    finally:
        follower.torque(False)
        print("Follower torque released.")


def talk_loop(cam, tutor):
    voice.say("Hi! Show me what you're working on and ask me anything.")
    while not stop.is_set():
        try:
            text = voice.listen()
            if not text:
                continue
            print("You:", text)
            reply = tutor.respond(text, cam.frame())["speech"]
            print("Tutor:", reply)
            voice.say(reply)
        except Exception as e:  # keep the session alive on network/ASR hiccups
            print("Error:", e)


def main():
    cam, tutor = Camera(), Tutor(system=SYSTEM_TALK)
    threads = [threading.Thread(target=talk_loop, args=(cam, tutor), daemon=True)]
    if "--no-arm" not in sys.argv:
        threads.append(threading.Thread(target=arm_loop, daemon=True))
    for t in threads:
        t.start()
    try:
        while True:  # cv2.imshow must stay on the main thread on macOS
            cv2.imshow("camera (q to quit)", cam.frame())
            if cv2.waitKey(30) & 0xFF == ord("q"):
                break
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        time.sleep(0.5)
        cam.close()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
