"""Head pose, arm/hand crops, and packing helpers. Image-space only."""

from __future__ import annotations

from typing import Tuple

import numpy as np

from ..inference.affine import kpts_bbox
from ..schema.keypoints import COCO_BODY as B
from ..schema.keypoints import FACE68, FACE106, HAND21, WHOLEBODY
from ..schema.output import (
    ArmState,
    EyeState,
    EyebrowState,
    FaceState,
    HandState,
    HeadState,
    LandmarkArray,
)


def _mean_score(score: np.ndarray, sl=None) -> float:
    s = score if sl is None else score[sl]
    return float(np.mean(s)) if s.size else 0.0


def estimate_head_pose(
    body_xy: np.ndarray, body_sc: np.ndarray
) -> tuple[float, float, float, float]:
    """Geometric yaw / pitch / roll in degrees from COCO body head points.

    Uses eyes, nose and ears only. Not expression / mouth / nose analysis.
    """
    nose, ns = body_xy[B.NOSE], body_sc[B.NOSE]
    le, ls = body_xy[B.LEFT_EYE], body_sc[B.LEFT_EYE]
    re, rs = body_xy[B.RIGHT_EYE], body_sc[B.RIGHT_EYE]
    lear, les = body_xy[B.LEFT_EAR], body_sc[B.LEFT_EAR]
    rear, res = body_xy[B.RIGHT_EAR], body_sc[B.RIGHT_EAR]

    score = float(np.mean([ns, ls, rs]))
    if ls < 0.2 or rs < 0.2:
        return 0.0, 0.0, 0.0, score

    mid = (le + re) * 0.5
    # Anatomical left_eye is image-right when the person faces the camera.
    eye_vec = re - le
    iod = float(np.linalg.norm(le - re) + 1e-6)
    roll = float(np.degrees(np.arctan2(eye_vec[1], eye_vec[0])))
    if roll > 90:
        roll -= 180.0
    elif roll < -90:
        roll += 180.0

    # Yaw: nose offset along the eye line, plus ear visibility.
    nvec = nose - mid
    # Project onto the image x of the eye line (perpendicular-ish).
    yaw = float(np.clip(nvec[0] / iod * 55.0, -75, 75))
    if les > 0.3 and res > 0.3:
        # Looking toward the person's left hides the left ear (les drops).
        yaw = 0.7 * yaw + 0.3 * float(np.clip((res - les) * 40.0, -40, 40))
    pitch = float(np.clip((nvec[1] / iod) * 50.0, -60, 60))
    return yaw, pitch, roll, score


def head_from_body(
    body_xy: np.ndarray, body_sc: np.ndarray, img_wh: Tuple[int, int]
) -> HeadState | None:
    idxs = [B.NOSE, B.LEFT_EYE, B.RIGHT_EYE, B.LEFT_EAR, B.RIGHT_EAR]
    pts = body_xy[idxs]
    sc = body_sc[idxs]
    if float(np.mean(sc)) < 0.2:
        return None
    box = kpts_bbox(pts, sc, img_wh, thr=0.2, padding=1.6, min_size=40)
    if box is None:
        vis = sc >= 0.2
        if not np.any(vis):
            return None
        c = pts[vis].mean(axis=0)
        box = np.array([c[0] - 40, c[1] - 50, c[0] + 40, c[1] + 50], np.float32)
    center = np.array([(box[0] + box[2]) * 0.5, (box[1] + box[3]) * 0.5], np.float32)
    yaw, pitch, roll, score = estimate_head_pose(body_xy, body_sc)
    return HeadState(
        center=center,
        bbox_xyxy=box,
        yaw_deg=yaw,
        pitch_deg=pitch,
        roll_deg=roll,
        score=score,
        visible=score >= 0.25,
    )


def face_crop_box(
    wb_xy: np.ndarray, wb_sc: np.ndarray, img_wh: Tuple[int, int]
) -> np.ndarray | None:
    box = kpts_bbox(wb_xy[WHOLEBODY.FACE], wb_sc[WHOLEBODY.FACE], img_wh, thr=0.25, padding=1.35)
    if box is not None:
        return box
    idxs = [B.NOSE, B.LEFT_EYE, B.RIGHT_EYE, B.LEFT_EAR, B.RIGHT_EAR]
    return kpts_bbox(wb_xy[idxs], wb_sc[idxs], img_wh, thr=0.2, padding=1.8, min_size=48)


def hand_crop_box(
    wb_xy: np.ndarray,
    wb_sc: np.ndarray,
    side: str,
    img_wh: Tuple[int, int],
) -> np.ndarray | None:
    sl = WHOLEBODY.LEFT_HAND if side == "left" else WHOLEBODY.RIGHT_HAND
    box = kpts_bbox(wb_xy[sl], wb_sc[sl], img_wh, thr=0.28, padding=1.45, min_size=40)
    if box is not None:
        return box
    wrist_i = B.LEFT_WRIST if side == "left" else B.RIGHT_WRIST
    elbow_i = B.LEFT_ELBOW if side == "left" else B.RIGHT_ELBOW
    if wb_sc[wrist_i] < 0.3:
        return None
    wrist = wb_xy[wrist_i]
    elbow = wb_xy[elbow_i]
    forearm = wrist - elbow
    length = float(np.linalg.norm(forearm) + 1e-6)
    direction = forearm / length
    center = wrist + direction * length * 0.25
    size = max(length * 0.85, 56.0)
    w, h = img_wh
    box = np.array(
        [center[0] - size * 0.5, center[1] - size * 0.5, center[0] + size * 0.5, center[1] + size * 0.5],
        np.float32,
    )
    box[0] = np.clip(box[0], 0, w - 1)
    box[1] = np.clip(box[1], 0, h - 1)
    box[2] = np.clip(box[2], 0, w - 1)
    box[3] = np.clip(box[3], 0, h - 1)
    if box[2] - box[0] < 16 or box[3] - box[1] < 16:
        return None
    return box


def assign_hand_boxes(
    boxes: np.ndarray, wb_xy: np.ndarray, wb_sc: np.ndarray
) -> dict[str, np.ndarray]:
    """Match extra hand-detector boxes to left/right wrists."""
    out: dict[str, np.ndarray] = {}
    if boxes is None or len(boxes) == 0:
        return out
    wrists = {
        "left": (wb_xy[B.LEFT_WRIST], wb_sc[B.LEFT_WRIST]),
        "right": (wb_xy[B.RIGHT_WRIST], wb_sc[B.RIGHT_WRIST]),
    }
    used = set()
    for side, (wrist, sc) in wrists.items():
        best, best_d = None, 1e9
        for i, b in enumerate(boxes):
            if i in used:
                continue
            c = np.array([(b[0] + b[2]) * 0.5, (b[1] + b[3]) * 0.5])
            d = float(np.linalg.norm(c - wrist))
            if d < best_d:
                best_d, best = d, i
        if best is not None and best_d < 160:
            used.add(best)
            out[side] = boxes[best].astype(np.float32)
    return out


def pack_face(
    face106_xy: np.ndarray | None,
    face106_sc: np.ndarray | None,
    wb_xy: np.ndarray,
    wb_sc: np.ndarray,
    img_wh: Tuple[int, int],
) -> tuple[FaceState, EyeState, EyebrowState]:
    source = "none"
    landmarks = None
    if face106_xy is not None and face106_sc is not None and float(np.mean(face106_sc)) > 0.25:
        landmarks = LandmarkArray(face106_xy, face106_sc)
        source = "rtmpose_face106"
        box = kpts_bbox(face106_xy, face106_sc, img_wh, thr=0.25, padding=1.15)
        score = float(np.mean(face106_sc))
        le = LandmarkArray(face106_xy[FACE106.LEFT_EYE], face106_sc[FACE106.LEFT_EYE])
        re = LandmarkArray(face106_xy[FACE106.RIGHT_EYE], face106_sc[FACE106.RIGHT_EYE])
        lb = LandmarkArray(face106_xy[FACE106.LEFT_EYEBROW], face106_sc[FACE106.LEFT_EYEBROW])
        rb = LandmarkArray(face106_xy[FACE106.RIGHT_EYEBROW], face106_sc[FACE106.RIGHT_EYEBROW])
    else:
        fxy, fsc = wb_xy[WHOLEBODY.FACE], wb_sc[WHOLEBODY.FACE]
        score = float(np.mean(fsc))
        if score > 0.2:
            landmarks = LandmarkArray(fxy, fsc)
            source = "rtmw_face68"
        box = kpts_bbox(fxy, fsc, img_wh, thr=0.2, padding=1.2)
        le = LandmarkArray(wb_xy[FACE68.LEFT_EYE], wb_sc[FACE68.LEFT_EYE])
        re = LandmarkArray(wb_xy[FACE68.RIGHT_EYE], wb_sc[FACE68.RIGHT_EYE])
        lb = LandmarkArray(wb_xy[FACE68.LEFT_EYEBROW], wb_sc[FACE68.LEFT_EYEBROW])
        rb = LandmarkArray(wb_xy[FACE68.RIGHT_EYEBROW], wb_sc[FACE68.RIGHT_EYEBROW])

    def _center(arr: LandmarkArray) -> np.ndarray | None:
        vis = arr.score >= 0.25
        if not np.any(vis):
            return None
        return arr.xy[vis].mean(axis=0).astype(np.float32)

    face = FaceState(
        landmarks=landmarks,
        bbox_xyxy=box,
        score=score,
        visible=score >= 0.25,
        source=source,
    )
    eyes = EyeState(
        left=le,
        right=re,
        left_center=_center(le),
        right_center=_center(re),
        left_score=le.mean_score,
        right_score=re.mean_score,
    )
    brows = EyebrowState(
        left=lb,
        right=rb,
        left_score=lb.mean_score,
        right_score=rb.mean_score,
    )
    return face, eyes, brows


def pack_arm(wb_xy: np.ndarray, wb_sc: np.ndarray, side: str) -> ArmState:
    if side == "left":
        idxs = [B.LEFT_SHOULDER, B.LEFT_ELBOW, B.LEFT_WRIST]
    else:
        idxs = [B.RIGHT_SHOULDER, B.RIGHT_ELBOW, B.RIGHT_WRIST]
    xy = wb_xy[idxs]
    sc = wb_sc[idxs]
    score = float(np.mean(sc))
    return ArmState(
        side=side,
        landmarks=LandmarkArray(xy, sc),
        score=score,
        visible=score >= 0.25,
    )


def pack_hand(
    xy: np.ndarray | None,
    sc: np.ndarray | None,
    side: str,
    source: str,
    img_wh: Tuple[int, int],
) -> HandState:
    if xy is None or sc is None:
        return HandState(
            side=side,
            landmarks=None,
            bbox_xyxy=None,
            fingers={n: None for n in HAND21.FINGER_NAMES},
            score=0.0,
            visible=False,
            source="none",
        )
    arr = LandmarkArray(xy, sc)
    fingers = {
        name: LandmarkArray(xy[sl], sc[sl]) for name, sl in HAND21.FINGER_SLICES.items()
    }
    score = float(np.mean(sc))
    return HandState(
        side=side,
        landmarks=arr,
        bbox_xyxy=kpts_bbox(xy, sc, img_wh, thr=0.25, padding=1.2, min_size=20),
        fingers=fingers,
        score=score,
        visible=score >= 0.28,
        source=source,
    )


def empty_face() -> tuple[FaceState, EyeState, EyebrowState]:
    face = FaceState(None, None, 0.0, False, "none")
    eyes = EyeState(None, None, None, None, 0.0, 0.0)
    brows = EyebrowState(None, None, 0.0, 0.0)
    return face, eyes, brows
