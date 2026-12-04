"""You steer the follower arm with the leader; the AI tutor watches the paper and talks with you.

  export NEBIUS_API_KEY=...
  PYTHONPATH=. .venv/bin/python scripts/run_copilot.py [--no-arm]

Voice is hands-free: just talk, and pause when you're done. The tutor mutes its mic while it speaks. 'q' in the video window quits.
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
    speaker, listener = voice.Speaker(), voice.Listener()
    print("Loading speech model...")
    voice.load_whisper()
    listener.start()
    speaker.say("Hi! Show me what you're working on and just start talking.")
    speaker.wait()
    listener.unmute()
    print("Listening (just talk)...")
    try:
        while not stop.is_set():
            audio = listener.next_utterance(stop)
            if audio is None:
                break
            listener.mute()  # don't hear ourselves while thinking/speaking
            try:
                text = voice.transcribe(audio)
                print(f"You ({len(audio) / voice.RATE:.1f}s): {text!r}")
                if len(text) < 2:
                    continue
                t0 = time.time()
                first = True

                def timed(pieces):
                    nonlocal first
                    for p in pieces:
                        if first:
                            print(f"  (first words after {time.time() - t0:.1f}s)")
                            first = False
                        yield p

                reply = speaker.say_stream(timed(tutor.stream(text, cam.frame())))
                print("Tutor:", reply)
                speaker.wait()
            except Exception as e:  # keep the session alive on network/ASR hiccups
                print("Error:", e)
            finally:
                listener.unmute()
    finally:
        listener.stop()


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
