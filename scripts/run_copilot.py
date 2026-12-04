"""You steer the follower arm with the leader; the AI tutor watches the paper and talks with you.

  export NEBIUS_API_KEY=...
  PYTHONPATH=. .venv/bin/python scripts/run_copilot.py [--no-arm]

Voice is hands-free: just talk, and pause when you're done. The tutor mutes its mic while it speaks. 'q' in the video window quits.
"""
import re
import sys
import threading
import time

import cv2

from tutor import voice
from tutor.arm import Bus, Follower
from tutor.camera import Camera
from tutor.config import LEADER_PORT
from tutor.vlm import SYSTEM_TALK, Tutor, strip_adjust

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


ADJUST_WAIT_SECONDS = 6
MAX_AUTO_RETRIES = 2
LOOK_PHRASE = re.compile(r"(closer|better) look|adjust (my|the) (view|arm|camera)|re-?adjust", re.I)
RELOOK = "(The arm has moved. Look at the new view and continue helping with what the student asked.)"


def answer(text, speaker, cam, tutor):
    """Stream the tutor's reply aloud. Returns the operator hint if the tutor asked for a better view."""
    t0, out, first = time.time(), {}, True

    def timed(pieces):
        nonlocal first
        for p in pieces:
            if first:
                print(f"  (first words after {time.time() - t0:.1f}s)")
                first = False
            yield p

    reply = speaker.say_stream(strip_adjust(timed(tutor.stream(text, cam.frame())), out))
    print("Tutor:", reply)
    speaker.wait()
    return out.get("hint") or (LOOK_PHRASE.search(reply) and "adjust") or None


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
                hint = answer(text, speaker, cam, tutor)
                for _ in range(MAX_AUTO_RETRIES):  # tutor asked for a better view: wait for the arm to move, look again
                    if hint is None:
                        break
                    time.sleep(ADJUST_WAIT_SECONDS)
                    hint = answer(RELOOK, speaker, cam, tutor)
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
