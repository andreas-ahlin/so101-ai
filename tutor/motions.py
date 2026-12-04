"""Named poses and recorded motions (e.g. high five), stored as JSON in data/."""
import json
import os
import time

from . import config


def _path(name):
    return os.path.join(config.DATA_DIR, f"{name}.json")


def save(name, obj):
    os.makedirs(config.DATA_DIR, exist_ok=True)
    with open(_path(name), "w") as f:
        json.dump(obj, f)


def load(name):
    with open(_path(name)) as f:
        return json.load(f)


def exists(name):
    return os.path.exists(_path(name))


def record_trajectory(leader, follower, seconds, hz=30, on_start=None):
    """Mirror leader->follower while recording the leader's joints."""
    follower.enable()
    traj, t0 = [], time.time()
    if on_start:
        on_start()
    while time.time() - t0 < seconds:
        j = leader.read_all()
        if None not in j:
            follower.write_all(j)
            traj.append([time.time() - t0, *j])
        time.sleep(1 / hz)
    return traj
