"""AI tutor: camera + VLM + voice, with the arm pointing at the paper and giving high fives.

  export NEBIUS_API_KEY=...   # or HF_TOKEN=hf_... (see tutor/config.py)
  python scripts/run_tutor.py            # push-to-talk (Enter to start/stop)
  python scripts/run_tutor.py --no-arm   # dry run: no arm movement, prints what it would do
"""
import sys
import time

from tutor import motions, voice
from tutor.arm import Follower
from tutor.camera import Camera
from tutor.pointing import from_saved
from tutor.vlm import Tutor

HOLD_POINT_SECONDS = 2.5


def main():
    use_arm = "--no-arm" not in sys.argv
    cam, tutor = Camera(), Tutor()
    arm = look = rest = pointer = high_five = None
    if use_arm:
        arm = Follower()
        arm.enable()
        look = motions.load("look")["joints"]
        rest = motions.load("rest")["joints"] if motions.exists("rest") else look
        pointer = from_saved(motions.load("pointing")) if motions.exists("pointing") else None
        high_five = motions.load("high_five")["trajectory"] if motions.exists("high_five") else None
        arm.move_to(look, duration=2.5)
        time.sleep(0.5)
    voice.say("Hi! Show me what you're working on, and ask me anything.")
    try:
        while True:
            text = voice.listen()
            if not text:
                continue
            print("Student:", text)
            frame = cam.frame()  # the arm is at the look pose here, so the paper is in view
            reply = tutor.respond(text, frame)
            print("Tutor:", reply)
            if arm:
                if reply["point"] and pointer:
                    arm.move_to(pointer.joints_at(*reply["point"]), duration=1.5)
                    voice.say(reply["speech"])
                    time.sleep(HOLD_POINT_SECONDS)
                    arm.move_to(look, duration=1.5)
                elif reply["gesture"] == "high_five" and high_five:
                    voice.say(reply["speech"])
                    arm.play(high_five)
                    arm.move_to(look, duration=1.5)
                else:
                    voice.say(reply["speech"])
            else:
                voice.say(reply["speech"])
    except KeyboardInterrupt:
        pass
    finally:
        if arm:
            arm.move_to(rest, duration=2.5)
            arm.torque(False)
        cam.close()


if __name__ == "__main__":
    main()
