from tutor.atech_arm import AtechFollower


class FakeBoard:
    def __init__(self, positions):
        self.positions, self.calls = positions, []

    def call(self, key, value="", timeout=2.0):
        self.calls.append((key, value))

    def query(self, key, value="", reply="", timeout=2.0):
        self.calls.append((key, value))
        return self.positions


def test_read_maps_missing_joint_to_none():
    f = AtechFollower(board=FakeBoard([2048, 1000, -1, 3000, 2000, 1500]))
    assert f.read_all() == [2048, 1000, None, 3000, 2000, 1500]


def test_enable_holds_pose_then_torque_on():
    b = FakeBoard([2048] * 6)
    AtechFollower(board=b).enable()
    assert b.calls[-2] == ("robot_arm_move_all", {"positions": [2048] * 6, "timeMs": 0})
    assert b.calls[-1] == ("robot_arm_set_torque", True)


def test_write_all_clamps_skips_repeats_and_fills_gaps():
    b = FakeBoard([2048] * 6)
    f = AtechFollower(board=b)
    f.write_all([None, 1, 2, 3, 4, 5])  # nothing sent yet: no last goal to fill from
    assert b.calls == []
    f.write_all([5000, -3, 2000.4, 2000, 2000, 2000])
    assert b.calls[-1] == ("robot_arm_move_all", {"positions": [4095, 0, 2000, 2000, 2000, 2000], "timeMs": 0})
    f.write_all([4095, 0, 2000, 2000, 2000, 2000])  # unchanged: no round trip
    assert len(b.calls) == 1
    f.write_all([None, 10, 2000, 2000, 2000, 2000])
    assert b.calls[-1][1]["positions"] == [4095, 10, 2000, 2000, 2000, 2000]


def test_move_to_lets_servos_interpolate(monkeypatch):
    monkeypatch.setattr("tutor.atech_arm.time.sleep", lambda s: None)
    b = FakeBoard([2048] * 6)
    AtechFollower(board=b).move_to([2100] * 6, duration=2)
    assert b.calls[-1] == ("robot_arm_move_all", {"positions": [2100] * 6, "timeMs": 2000})
