"""You steer the follower arm with the leader; the AI tutor runs a scripted study session.

  make copilot            # or: PYTHONPATH=. .venv/bin/python scripts/run_copilot.py [--no-arm] [--no-record]

The tutor stays quiet until greeted, then follows tutor/session.py.
In the video window: 'q' quits, 'n' skips the current camera search (operator override).
"""
import os
import signal
import subprocess
import sys
import threading
import time

import cv2

from tutor import config, voice
from tutor.camera import Camera
from tutor.recorder import Recorder
from tutor.session import Session
from tutor.vlm import SYSTEM_TALK, Tutor

stop = threading.Event()
skip = threading.Event()


class VoiceIO:
    """Mic muted while the tutor speaks or thinks, so it never hears itself."""

    def __init__(self, board_audio=None):
        self.speaker, self.listener = voice.Speaker(board_audio), voice.Listener(board_audio)

    @property
    def lang(self):
        return voice.lang

    def start(self):
        print("Loading speech model...")
        voice.load_whisper()
        self.listener.start()
        self.listener.unmute()

    def say(self, text):
        self.listener.mute()
        t0 = time.time()
        self.speaker.say(text)
        self.speaker.wait()
        print(f"Tutor: {text}  (spoken in {time.time() - t0:.1f}s)")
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


def session_loop(cam, tutor, board_audio=None):
    io = VoiceIO(board_audio)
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
    rec = None if "--no-record" in sys.argv else Recorder()  # video + terminal output -> recordings/
    cam, tutor = Camera(), Tutor(system=SYSTEM_TALK)
    hub = board_audio = arm = None
    if config.FOLLOWER_BACKEND == "atech" or config.AUDIO_BACKEND == "atech":
        from tutor.atech_hub import AtechAudio, Hub, serve
        hub = Hub(config.ATECH_PORT)  # we own the board's USB port; the arm process reaches it through a pipe
        if config.AUDIO_BACKEND == "atech":
            board_audio = AtechAudio(hub)
    threading.Thread(target=session_loop, args=(cam, tutor, board_audio), daemon=True).start()
    if "--no-arm" not in sys.argv:  # separate process: the Feetech serial busy-wait would starve our threads
        if config.FOLLOWER_BACKEND == "atech":
            import multiprocessing as mp
            from tutor.mirror import run_remote
            ctx = mp.get_context("spawn")
            mine, theirs = ctx.Pipe()
            arm = ctx.Process(target=run_remote, args=(theirs,))
            arm.start()
            threading.Thread(target=serve, args=(mine, hub), daemon=True).start()
        else:
            arm = subprocess.Popen([sys.executable, "-m", "tutor.mirror"])
    try:
        while True:  # cv2.imshow must stay on the main thread on macOS
            frame = rec.overlay(cam.frame()) if rec else cam.frame()
            if rec:
                rec.write(frame)
            cv2.imshow("camera (q quit, n skip search)", frame)
            key = cv2.waitKey(30) & 0xFF
            if key == ord("q"):
                break
            if key == ord("n"):
                skip.set()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        if arm:
            os.kill(arm.pid, signal.SIGINT)  # lets it release the follower's torque
            try:
                arm.wait(timeout=5) if isinstance(arm, subprocess.Popen) else arm.join(timeout=5)
            except subprocess.TimeoutExpired:
                pass
            if (arm.poll() is None) if isinstance(arm, subprocess.Popen) else arm.is_alive():
                arm.kill()
        time.sleep(0.5)
        if hub:
            hub.close()
        cam.close()
        cv2.destroyAllWindows()
        if rec:
            rec.close()


if __name__ == "__main__":
    main()
