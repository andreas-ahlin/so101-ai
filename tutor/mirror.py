"""Leader -> follower mirroring in its own process (python -m tutor.mirror).

The Feetech SDK busy-waits on the serial port in pure Python, which holds the GIL and starves
every other thread (speech, network) if it shares a process with them.
"""
import signal
import threading
import time

from .arm import Bus, Follower
from .config import LEADER_PORT


def main():
    stop = threading.Event()
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    leader, follower = Bus(LEADER_PORT), Follower()
    follower.enable()
    start = leader.read_all()
    if None not in start:
        follower.move_to(start, duration=2)  # ramp to the leader pose, no jump
    print("Arm following leader.", flush=True)
    try:
        while not stop.is_set():
            j = leader.read_all()
            if None not in j:
                follower.write_all(j)
            time.sleep(0.01)
    finally:
        follower.torque(False)
        print("Follower torque released.", flush=True)


if __name__ == "__main__":
    main()
