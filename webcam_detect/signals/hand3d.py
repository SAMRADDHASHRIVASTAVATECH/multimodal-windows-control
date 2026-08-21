"""Topology-aware monocular 3D hand lift — the spider-web model.

21 COCO-WholeBody joints are a kinematic tree (wrist hub, five spokes).
Relative bone lengths vs a rest pose estimate depth (foreshortening),
so finger curl / pinch stay stable when the camera pose changes.

No extra neural net: this runs on the existing RTMPose 21 points and
is cheap on the RTX 2050.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

PARENTS = np.array(
    [-1, 0, 1, 2, 3, 0, 5, 6, 7, 0, 9, 10, 11, 0, 13, 14, 15, 0, 17, 18, 19],
    dtype=np.int32,
)

REST_LEN = np.array(
    [
        0.0,
        0.35, 0.28, 0.22, 0.18,
        0.42, 0.32, 0.22, 0.18,
        0.40, 0.36, 0.24, 0.18,
        0.38, 0.32, 0.22, 0.18,
        0.36, 0.26, 0.20, 0.16,
    ],
    dtype=np.float32,
)

FINGER_TIPS = {"thumb": 4, "index": 8, "middle": 12, "ring": 16, "little": 20}
FINGER_MCPS = {"thumb": 2, "index": 5, "middle": 9, "ring": 13, "little": 17}


@dataclass
class HandTopology:
    xyz: np.ndarray
    curl: dict[str, float]
    pinch: float
    open: float
    palm_width: float
    palm_normal: np.ndarray
    wrist_roll: float
    visible: bool


def _palm_width(xy: np.ndarray) -> float:
    try:
        d = xy[9] - xy[0]
        if not np.all(np.isfinite(d)):
            return 0.0
        return float(np.linalg.norm(d) + 1e-6)
    except Exception:
        return 0.0


def _finite_check(arr: np.ndarray) -> bool:
    return np.all(np.isfinite(arr))


def lift_hand_3d(xy: np.ndarray, score: np.ndarray, min_score: float = 0.25) -> HandTopology | None:
    """Lift 2D landmarks to a topology-aware 3D hand in palm-local space."""
    try:
        xy = np.asarray(xy, dtype=np.float32).reshape(21, 2)
        score = np.asarray(score, dtype=np.float32).reshape(21)
    except Exception:
        return None

    # Guard against NaN/Inf
    if not _finite_check(xy) or not _finite_check(score):
        return None
    if score.size == 0:
        return None
    try:
        mean_score = float(np.mean(score))
    except Exception:
        return None
    if not math.isfinite(mean_score) or mean_score < min_score:
        return None
    # Check individual scores contain NaN
    if np.any(~np.isfinite(score)):
        return None

    palm = _palm_width(xy)
    if not math.isfinite(palm) or palm < 1e-3:
        return None

    xyz = np.zeros((21, 3), np.float32)
    xyz[:, :2] = xy

    try:
        for j in range(1, 21):
            p = int(PARENTS[j])
            diff = xy[j] - xy[p]
            if not np.all(np.isfinite(diff)):
                return None
            observed = float(np.linalg.norm(diff))
            if not math.isfinite(observed):
                return None
            rest = float(REST_LEN[j] * palm)
            if not math.isfinite(rest) or rest < 1e-6:
                rest = 1e-3
            ratio = np.clip(observed / max(rest, 1e-3), 0.15, 1.0)
            palm_c = xy[0]
            # Guard palm_c finite
            if not np.all(np.isfinite(palm_c)):
                return None
            # Distance to palm center
            try:
                d_j = np.linalg.norm(xy[j] - palm_c)
                d_p = np.linalg.norm(xy[p] - palm_c)
                if not (math.isfinite(d_j) and math.isfinite(d_p)):
                    closer = False
                else:
                    closer = d_j < d_p
            except Exception:
                closer = False
            # Compute depth
            try:
                inside = max(0.0, 1.0 - ratio * ratio)
                z = rest * math.sqrt(inside)
            except Exception:
                z = 0.0
            if not math.isfinite(z):
                z = 0.0
            xyz[j, 2] = xyz[p, 2] + (-z if closer else z)

        origin = xyz[0]
        x_axis = xyz[5] - origin
        y_tmp = xyz[17] - origin
        if not (_finite_check(x_axis) and _finite_check(y_tmp)):
            return None
        # Compute axes
        z_axis = np.cross(x_axis, y_tmp)
        n_z = float(np.linalg.norm(z_axis) + 1e-8)
        if not math.isfinite(n_z) or n_z < 1e-8:
            return None
        z_axis = z_axis / n_z
        n_x = float(np.linalg.norm(x_axis) + 1e-8)
        if not math.isfinite(n_x) or n_x < 1e-8:
            return None
        x_axis = x_axis / n_x
        y_axis = np.cross(z_axis, x_axis)
        if not _finite_check(y_axis):
            return None
        R = np.stack([x_axis, y_axis, z_axis], axis=1)
        if not _finite_check(R):
            return None
        local = (xyz - origin) @ R
        if not _finite_check(local):
            return None

        curls = {}
        for name, mcp in FINGER_MCPS.items():
            tip = FINGER_TIPS[name]
            if mcp+1 >= 21 or tip >= 21:
                continue
            a, b, c = local[mcp], local[mcp + 1], local[tip]
            if not (_finite_check(a) and _finite_check(b) and _finite_check(c)):
                curls[name] = 0.5
                continue
            v1, v2 = a - b, c - b
            n1, n2 = np.linalg.norm(v1) + 1e-8, np.linalg.norm(v2) + 1e-8
            if not (math.isfinite(n1) and math.isfinite(n2)):
                curls[name] = 0.5
                continue
            dot = float(np.dot(v1, v2) / (n1 * n2))
            if not math.isfinite(dot):
                dot = 0.0
            cos = float(np.clip(dot, -1, 1))
            try:
                ang = float(np.degrees(np.arccos(cos)))
            except Exception:
                ang = 90.0
            if not math.isfinite(ang):
                ang = 90.0
            curls[name] = float(np.clip((180.0 - ang) / 120.0, 0.0, 1.0))

        # Pinch
        try:
            pdiff = xy[4] - xy[8]
            if not np.all(np.isfinite(pdiff)):
                pinch_d = 1.0
            else:
                pinch_d = float(np.linalg.norm(pdiff) / palm)
                if not math.isfinite(pinch_d):
                    pinch_d = 1.0
        except Exception:
            pinch_d = 1.0

        try:
            open_amt = 1.0 - float(np.mean(list(curls.values()))) if curls else 0.5
            if not math.isfinite(open_amt):
                open_amt = 0.5
        except Exception:
            open_amt = 0.5

        try:
            dx = float(xy[5][0] - xy[17][0])
            dy = float(xy[5][1] - xy[17][1])
            if not (math.isfinite(dx) and math.isfinite(dy)):
                roll = 0.0
            else:
                roll = float(np.degrees(np.arctan2(dy, dx)))
                if not math.isfinite(roll):
                    roll = 0.0
        except Exception:
            roll = 0.0

        return HandTopology(
            xyz=local.astype(np.float32),
            curl=curls,
            pinch=pinch_d,
            open=open_amt,
            palm_width=palm,
            palm_normal=z_axis.astype(np.float32),
            wrist_roll=roll,
            visible=True,
        )
    except Exception:
        return None


def spider_web_polylines(xy: np.ndarray, rings: int = 3) -> list[np.ndarray]:
    """2D spider-web strokes for overlay: radial bones + concentric rings."""
    try:
        xy = np.asarray(xy, dtype=np.float32).reshape(21, 2)
    except Exception:
        return []
    # Guard NaN/Inf -> return empty or filtered
    if not np.all(np.isfinite(xy)):
        # Replace non-finite with origin to avoid crash, but still return something
        xy = np.nan_to_num(xy, nan=0.0, posinf=0.0, neginf=0.0)
    lines = []
    for j in range(1, 21):
        p = int(PARENTS[j])
        try:
            lines.append(np.stack([xy[p], xy[j]], axis=0))
        except Exception:
            continue
    rings_idx = [
        [1, 5, 9, 13, 17, 1],
        [2, 6, 10, 14, 18, 2],
        [4, 8, 12, 16, 20, 4],
    ]
    for idx in rings_idx[:rings]:
        try:
            lines.append(xy[idx])
        except Exception:
            continue
    return lines


