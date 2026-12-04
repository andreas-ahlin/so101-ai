import numpy as np

from tutor.pointing import Pointer
from tutor.vlm import parse_reply

CORNERS_PX = [[100, 50], [500, 60], [520, 400], [90, 390]]
CORNER_JOINTS = [[1000 + 10 * i, 2000, 2000, 2000, 2000, 2000] for i in range(4)]


def test_pointer_hits_corners_and_center():
    p = Pointer(CORNERS_PX, CORNER_JOINTS)
    for px, j in zip(CORNERS_PX, CORNER_JOINTS):
        assert np.allclose(p.joints_at(*px), j, atol=1e-3)
    cx = np.mean(CORNERS_PX, axis=0)
    assert np.allclose(p.joints_at(*cx)[1:], [2000] * 5, atol=1)


def test_parse_reply_with_extra_text_and_point():
    r = parse_reply('Sure! {"speech": "Look here", "point": {"x": 10, "y": 20}, "gesture": "high_five"} ok')
    assert r == {"speech": "Look here", "point": (10.0, 20.0), "gesture": "high_five"}


def test_parse_reply_plain_text_and_bad_gesture():
    assert parse_reply("just talking")["speech"] == "just talking"
    assert parse_reply('{"speech": "hi", "point": null, "gesture": "dance"}')["gesture"] is None


def test_strip_adjust_hides_hint_line_and_keeps_speech():
    from tutor.vlm import strip_adjust
    out = {}
    pieces = ["ADJ", "UST: move cl", "oser\nLet me ", "take a better look."]
    assert "".join(strip_adjust(pieces, out)) == "Let me take a better look."
    assert out["hint"] == "move closer"
    out = {}
    assert "".join(strip_adjust(["The answer ", "is 4."], out)) == "The answer is 4."
    assert "hint" not in out
