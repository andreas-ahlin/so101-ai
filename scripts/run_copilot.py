"""You steer the follower arm with the leader; the AI tutor runs a scripted study session.

  make copilot            # or: PYTHONPATH=. .venv/bin/python scripts/run_copilot.py [--no-arm]

The tutor stays quiet until greeted, then follows tutor/session.py.
In the video window: 'q' quits, 'n' skips the current camera search (operator override).
"""
import sys
import threading
import time

import cv2

from tutor import voice
from tutor.arm import Bus, Follower
from tutor.camera import Camera
from tutor.config import LEADER_PORT
from tutor.session import Session
from tutor.vlm import SYSTEM_TALK, Tutor

stop = threading.Event()
skip = threading.Event()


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


class VoiceIO:
    """Mic muted while the tutor speaks or thinks, so it never hears itself."""

    def __init__(self):
        self.speaker, self.listener = voice.Speaker(), voice.Listener()

    def start(self):
        print("Loading speech model...")
        voice.load_whisper()
        self.listener.start()
        self.listener.unmute()

    def say(self, text):
        self.listener.mute()
        print("Tutor:", text)
        self.speaker.say(text)
        self.speaker.wait()
        self.listener.unmute()

    def say_stream(self, pieces):
        self.listener.mute()
        reply = self.speaker.say_stream(pieces)
        print("Tutor:", reply.strip())
        self.speaker.wait()
        self.listener.unmute()
        return reply

    def hear(self):
        while not stop.is_set():
            audio = self.listener.next_utterance(stop)
            if audio is None:
                return None
            self.listener.mute()
            text = voice.transcribe(audio)
            self.listener.unmute()
            print(f"You: {text!r}")
            if len(text) >= 2:
                return text
        return None


def session_loop(cam, tutor):
    io = VoiceIO()
    io.start()
    print("Quiet. Say hello to start the session.")
    try:
        Session(cam, tutor, io, stop, skip=skip).run()
        print("Session finished. Staying quiet.")
        stop.wait()
    except Exception as e:
        print("Session error:", e)
    finally:
        io.listener.stop()


def main():
    cam, tutor = Camera(), Tutor(system=SYSTEM_TALK)
    threads = [threading.Thread(target=session_loop, args=(cam, tutor), daemon=True)]
    if "--no-arm" not in sys.argv:
        threads.append(threading.Thread(target=arm_loop, daemon=True))
    for t in threads:
        t.start()
    try:
        while True:  # cv2.imshow must stay on the main thread on macOS
            cv2.imshow("camera (q quit, n skip search)", cam.frame())
            key = cv2.waitKey(30) & 0xFF
            if key == ord("q"):
                break
            if key == ord("n"):
                skip.set()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        time.sleep(0.5)
        cam.close()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
