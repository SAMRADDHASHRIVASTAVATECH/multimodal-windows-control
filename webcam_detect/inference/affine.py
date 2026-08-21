"""Top-down affine crop used by MMPose / RTMPose (padding 1.25, aspect fix)."""

from __future__ import annotations

from typing import Tuple

import cv2
import numpy as np


def bbox_xyxy2cs(bbox: np.ndarray, padding: float = 1.0) -> tuple[np.ndarray, np.ndarray]:
    bbox = np.asarray(bbox, dtype=np.float32)
    dim = bbox.ndim
    if dim == 1:
        bbox = bbox[None, :]
    x1, y1, x2, y2 = np.hsplit(bbox, [1, 2, 3])
    center = np.hstack([x1 + x2, y1 + y2]) * 0.5
    scale = np.hstack([x2 - x1, y2 - y1]) * padding
    if dim == 1:
        return center[0], scale[0]
    return center, scale


def _rotate_point(pt: np.ndarray, angle_rad: float) -> np.ndarray:
    sn, cs = np.sin(angle_rad), np.cos(angle_rad)
    return np.array([[cs, -sn], [sn, cs]], dtype=np.float32) @ pt


def _get_3rd_point(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    direction = a - b
    return b + np.r_[-direction[1], direction[0]]


def get_warp_matrix(
    center: np.ndarray,
    scale: np.ndarray,
    rot: float,
    output_size: Tuple[int, int],
    shift: Tuple[float, float] = (0.0, 0.0),
    inv: bool = False,
) -> np.ndarray:
    shift_arr = np.asarray(shift, dtype=np.float32)
    src_w = float(scale[0])
    dst_w = float(output_size[0])
    dst_h = float(output_size[1])
    rot_rad = np.deg2rad(rot)
    src_dir = _rotate_point(np.array([0.0, src_w * -0.5], dtype=np.float32), rot_rad)
    dst_dir = np.array([0.0, dst_w * -0.5], dtype=np.float32)

    src = np.zeros((3, 2), dtype=np.float32)
    src[0, :] = center + scale * shift_arr
    src[1, :] = center + src_dir + scale * shift_arr
    src[2, :] = _get_3rd_point(src[0, :], src[1, :])

    dst = np.zeros((3, 2), dtype=np.float32)
    dst[0, :] = [dst_w * 0.5, dst_h * 0.5]
    dst[1, :] = dst[0, :] + dst_dir
    dst[2, :] = _get_3rd_point(dst[0, :], dst[1, :])

    if inv:
        return cv2.getAffineTransform(np.float32(dst), np.float32(src))
    return cv2.getAffineTransform(np.float32(src), np.float32(dst))


def top_down_affine(
    input_wh: Tuple[int, int],
    bbox_scale: np.ndarray,
    bbox_center: np.ndarray,
    img: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Warp the bbox to (W, H) model input, fixing aspect ratio.

    input_wh is (width, height) matching RTMPose convention.
    """
    w, h = int(input_wh[0]), int(input_wh[1])
    aspect_ratio = w / float(h)
    b_w, b_h = float(bbox_scale[0]), float(bbox_scale[1])
    if b_w > b_h * aspect_ratio:
        bbox_scale = np.array([b_w, b_w / aspect_ratio], dtype=np.float32)
    else:
        bbox_scale = np.array([b_h * aspect_ratio, b_h], dtype=np.float32)
    warp_mat = get_warp_matrix(bbox_center, bbox_scale, 0.0, output_size=(w, h))
    warped = cv2.warpAffine(img, warp_mat, (w, h), flags=cv2.INTER_LINEAR)
    return warped, bbox_scale


def kpts_bbox(
    xy: np.ndarray,
    score: np.ndarray,
    img_wh: Tuple[int, int],
    thr: float = 0.25,
    padding: float = 1.4,
    min_size: float = 24.0,
) -> np.ndarray | None:
    """Tight xyxy box around visible keypoints, padded, clipped to image."""
    vis = score >= thr
    if int(vis.sum()) < 2:
        return None
    pts = xy[vis]
    x1, y1 = pts.min(axis=0)
    x2, y2 = pts.max(axis=0)
    cx, cy = (x1 + x2) * 0.5, (y1 + y2) * 0.5
    bw, bh = (x2 - x1) * padding, (y2 - y1) * padding
    bw = max(bw, min_size)
    bh = max(bh, min_size)
    box = np.array(
        [cx - bw * 0.5, cy - bh * 0.5, cx + bw * 0.5, cy + bh * 0.5], dtype=np.float32
    )
    w, h = img_wh
    box[0] = np.clip(box[0], 0, w - 1)
    box[1] = np.clip(box[1], 0, h - 1)
    box[2] = np.clip(box[2], 0, w - 1)
    box[3] = np.clip(box[3], 0, h - 1)
    if box[2] - box[0] < 8 or box[3] - box[1] < 8:
        return None
    return box
