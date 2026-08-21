"""Outline renderer. Independent of whether detection is running."""

from __future__ import annotations

import cv2
import numpy as np

from ..control.settings import CATEGORIES, ControlSettings
from ..control.status import CategoryStatus
from ..schema.keypoints import HAND21
from ..schema.output import DetectionFrame, LandmarkArray
from ..signals.hand3d import spider_web_polylines

C_HEAD = (255, 210, 70)
C_FACE = (240, 240, 240)
C_EYE = (40, 220, 255)
C_BROW = (40, 140, 255)
C_ARM_L = (80, 220, 80)
C_ARM_R = (80, 160, 255)
C_HAND_L = (220, 80, 220)
C_HAND_R = (220, 160, 40)
C_FINGER = {
    "thumb": (90, 90, 255),
    "index": (90, 220, 255),
    "middle": (90, 255, 140),
    "ring": (220, 200, 80),
    "little": (255, 120, 180),
}
C_BOX = (60, 200, 255)
C_HUD = (240, 240, 240)
C_ON = (90, 220, 140)
C_OFF = (90, 90, 90)
C_MISS = (80, 180, 255)


def _dot(img, pt, color, r=2, score=1.0):
    if score < 0.25:
        return
    x, y = int(round(pt[0])), int(round(pt[1]))
    cv2.circle(img, (x, y), r, color, -1, cv2.LINE_AA)


def _poly(img, xy: np.ndarray, score: np.ndarray, color, thr=0.28, thickness=2):
    for i in range(len(xy) - 1):
        if score[i] < thr or score[i + 1] < thr:
            continue
        p1 = (int(round(xy[i, 0])), int(round(xy[i, 1])))
        p2 = (int(round(xy[i + 1, 0])), int(round(xy[i + 1, 1])))
        cv2.line(img, p1, p2, color, thickness, cv2.LINE_AA)


def _box(img, xyxy, color, label: str | None = None):
    if xyxy is None:
        return
    x1, y1, x2, y2 = [int(round(v)) for v in xyxy]
    cv2.rectangle(img, (x1, y1), (x2, y2), color, 1, cv2.LINE_AA)
    if label:
        cv2.putText(
            img, label, (x1, max(12, y1 - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1, cv2.LINE_AA
        )


def _lm_dots(img, lm: LandmarkArray | None, color, r=2, thr=0.25):
    if lm is None:
        return
    for p, s in zip(lm.xy, lm.score):
        _dot(img, p, color, r=r, score=float(s) if float(s) >= thr else 0.0)


def draw_detection(
    frame_bgr: np.ndarray,
    det: DetectionFrame,
    settings: ControlSettings | None = None,
    status: dict[str, CategoryStatus] | None = None,
) -> np.ndarray:
    img = frame_bgr.copy()
    outlines = True if settings is None else settings.outlines
    show_status = True if settings is None else settings.status_display
    e = {} if settings is None else settings.enabled

    if outlines:
        _draw_outlines(img, det, e)

    if show_status:
        _draw_status(img, det, status)
    return img


def _on(e: dict, key: str) -> bool:
    return bool(e.get(key, True)) if e else True


def _draw_outlines(img, det: DetectionFrame, e: dict) -> None:
    if _on(e, "head") and det.head is not None and det.head.visible:
        _box(img, det.head.bbox_xyxy, C_HEAD, None)
        c = det.head.center
        cv2.circle(img, (int(c[0]), int(c[1])), 4, C_HEAD, -1, cv2.LINE_AA)
        yaw = np.deg2rad(det.head.yaw_deg)
        pitch = np.deg2rad(det.head.pitch_deg)
        dx = 40 * np.sin(yaw)
        dy = 40 * np.sin(pitch)
        cv2.arrowedLine(
            img,
            (int(c[0]), int(c[1])),
            (int(c[0] + dx), int(c[1] + dy)),
            C_HEAD,
            2,
            cv2.LINE_AA,
            tipLength=0.25,
        )

    if _on(e, "face") and det.face is not None and det.face.visible:
        _box(img, det.face.bbox_xyxy, C_FACE)
        _lm_dots(img, det.face.landmarks, C_FACE, r=1, thr=0.35)

    if _on(e, "eyes") and det.eyes is not None:
        _lm_dots(img, det.eyes.left, C_EYE, r=2)
        _lm_dots(img, det.eyes.right, C_EYE, r=2)
        if det.eyes.left is not None:
            _poly(img, det.eyes.left.xy, det.eyes.left.score, C_EYE, thickness=1)
        if det.eyes.right is not None:
            _poly(img, det.eyes.right.xy, det.eyes.right.score, C_EYE, thickness=1)

    if _on(e, "eyebrows") and det.eyebrows is not None:
        if det.eyebrows.left is not None:
            _poly(img, det.eyebrows.left.xy, det.eyebrows.left.score, C_BROW, thickness=2)
        if det.eyebrows.right is not None:
            _poly(img, det.eyebrows.right.xy, det.eyebrows.right.score, C_BROW, thickness=2)

    if _on(e, "arms"):
        for arm, color in ((det.left_arm, C_ARM_L), (det.right_arm, C_ARM_R)):
            if arm is None or arm.landmarks is None:
                continue
            xy, sc = arm.landmarks.xy, arm.landmarks.score
            _poly(img, xy, sc, color, thickness=3)
            for p, s in zip(xy, sc):
                _dot(img, p, color, r=4, score=float(s))

    for hand, color in ((det.left_hand, C_HAND_L), (det.right_hand, C_HAND_R)):
        if hand is None or hand.landmarks is None or not hand.visible:
            continue
        xy, sc = hand.landmarks.xy, hand.landmarks.score
        if _on(e, "hands"):
            _dot(img, xy[0], color, r=5, score=float(sc[0]))
            if hand.bbox_xyxy is not None:
                _box(img, hand.bbox_xyxy, color)
        if _on(e, "fingers"):
            web = spider_web_polylines(xy)
            for line in web:
                for i in range(len(line) - 1):
                    p1 = (int(line[i, 0]), int(line[i, 1]))
                    p2 = (int(line[i + 1, 0]), int(line[i + 1, 1]))
                    cv2.line(img, p1, p2, color, 1, cv2.LINE_AA)
            for name, flm in hand.fingers.items():
                _lm_dots(img, flm, C_FINGER[name], r=3, thr=0.25)


def _draw_status(
    img: np.ndarray,
    det: DetectionFrame,
    status: dict[str, CategoryStatus] | None,
) -> None:
    h, w = img.shape[:2]
    y = 22
    header = f"FPS {det.fps:4.1f}   {det.latency_ms:5.1f} ms   {det.backend}"
    cv2.putText(img, header, (12, y), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 3, cv2.LINE_AA)
    cv2.putText(img, header, (12, y), cv2.FONT_HERSHEY_SIMPLEX, 0.5, C_HUD, 1, cv2.LINE_AA)
    y += 22
    if status:
        for name in CATEGORIES:
            st = status.get(name)
            if st is None:
                continue
            if not st.enabled:
                color = C_OFF
            elif st.detected:
                color = C_ON
            else:
                color = C_MISS
            cv2.putText(img, st.label, (12, y), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (0, 0, 0), 3, cv2.LINE_AA)
            cv2.putText(img, st.label, (12, y), cv2.FONT_HERSHEY_SIMPLEX, 0.48, color, 1, cv2.LINE_AA)
            y += 20
