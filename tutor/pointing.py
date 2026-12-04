"""Map a point in the camera image (at the 'look' pose) to arm joints that point at it.

Calibration: user marks the 4 paper corners in the look-pose image, then teaches the
arm (tip hovering over the paper) at those same 4 corners. Pixel -> paper (u, v) via a
homography; (u, v) -> joints via bilinear interpolation of the 4 taught poses.
"""
import cv2
import numpy as np

CORNERS = ["top-left", "top-right", "bottom-right", "bottom-left"]  # as seen in the image
UNIT = np.float32([[0, 0], [1, 0], [1, 1], [0, 1]])


class Pointer:
    def __init__(self, image_corners, corner_joints):
        self.H = cv2.getPerspectiveTransform(np.float32(image_corners), UNIT)
        self.joints = np.array(corner_joints, dtype=float)  # 4x6

    def to_uv(self, x, y):
        u, v = cv2.perspectiveTransform(np.float32([[[x, y]]]), self.H)[0][0]
        return float(u), float(v)

    def joints_at(self, x, y):
        u, v = self.to_uv(x, y)
        u, v = min(1.2, max(-0.2, u)), min(1.2, max(-0.2, v))  # allow slight overshoot only
        tl, tr, br, bl = self.joints
        top = tl + (tr - tl) * u
        bottom = bl + (br - bl) * u
        return (top + (bottom - top) * v).tolist()


def from_saved(d):
    return Pointer(d["image_corners"], d["corner_joints"])
