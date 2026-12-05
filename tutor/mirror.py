"""Leader -> follower mirroring in its own process (python -m tutor.mirror).

The Feetech SDK busy-waits on the serial port in pure Python, which holds the GIL and starves
every other thread (speech, network) if it shares a process with them.
"""
import signal
import threading
import time

from .arm import Bus, Follower
from .config import ATECH_PORT, FOLLOWER_BACKEND, LEADER_PORT


def make_follower(board=None):
    if board is not None or FOLLOWER_BACKEND == "atech":
        from .atech_arm import AtechFollower
        return AtechFollower(ATECH_PORT, board=board)
    return Follower()


def run_remote(conn):
    """Entry for a child process of the tutor, which owns the Atech board and serves it over `conn`."""
    from .atech_hub import RemoteBoard
    main(RemoteBoard(conn))


def main(board=None):
    stop = threading.Event()
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    leader, follower = Bus(LEADER_PORT), make_follower(board)
    follower.enable()
    start = leader.read_all()
    if None not in start:
        follower.move_to(start, duration=2)  # ramp to the leader pose, no jump
    print(f"Arm following leader ({FOLLOWER_BACKEND} follower).", flush=True)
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
