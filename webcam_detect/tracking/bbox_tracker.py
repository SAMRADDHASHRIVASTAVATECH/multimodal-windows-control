"""Single-person bbox tracker for a webcam (largest / most central / IoU-sticky)."""

from __future__ import annotations

from typing import Tuple

import numpy as np


def _iou(a: np.ndarray, b: np.ndarray) -> float:
    x1 = max(a[0], b[0])
    y1 = max(a[1], b[1])
    x2 = min(a[2], b[2])
    y2 = min(a[3], b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    area_a = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    area_b = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    den = area_a + area_b - inter
    return float(inter / den) if den > 1e-6 else 0.0


def _area(b: np.ndarray) -> float:
    return float(max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1]))


class PersonTracker:
    def __init__(
        self,
        iou_thr: float = 0.15,
        smooth: float = 0.65,
        max_lost: int = 12,
        center_bias: float = 0.35,
    ) -> None:
        self.iou_thr = iou_thr
        self.smooth = smooth
        self.max_lost = max_lost
        self.center_bias = center_bias
        self.bbox: np.ndarray | None = None
        self.score: float = 0.0
        self.lost: int = 0

    def reset(self) -> None:
        self.bbox = None
        self.score = 0.0
        self.lost = 0

    def update(
        self, boxes: np.ndarray, image_size: Tuple[int, int], scores: np.ndarray | None = None
    ) -> np.ndarray | None:
        if boxes is None or len(boxes) == 0:
            self.lost += 1
            if self.lost > self.max_lost:
                self.bbox = None
                self.score = 0.0
            return self.bbox

        boxes = np.asarray(boxes, dtype=np.float32)
        w, h = image_size
        cx, cy = w * 0.5, h * 0.5

        best_i = 0
        best_s = -1e9
        for i, b in enumerate(boxes):
            area = _area(b)
            bx, by = (b[0] + b[2]) * 0.5, (b[1] + b[3]) * 0.5
            dist = math_dist(bx, by, cx, cy) / (0.5 * (w + h))
            iou = _iou(b, self.bbox) if self.bbox is not None else 0.0
            conf = float(scores[i]) if scores is not None else 1.0
            s = area * (1.0 - self.center_bias * dist) + 4000.0 * iou + 200.0 * conf
            if s > best_s:
                best_s = s
                best_i = i

        chosen = boxes[best_i]
        if self.bbox is not None and _iou(chosen, self.bbox) < self.iou_thr and self.lost < 3:
            # Keep the previous box one more cycle rather than jump.
            self.lost += 1
            return self.bbox

        if self.bbox is None:
            self.bbox = chosen.copy()
        else:
            a = self.smooth
            self.bbox = a * self.bbox + (1.0 - a) * chosen
        self.lost = 0
        self.score = 1.0 if scores is None else float(scores[best_i])
        return self.bbox


def math_dist(x1: float, y1: float, x2: float, y2: float) -> float:
    return float(((x1 - x2) ** 2 + (y1 - y2) ** 2) ** 0.5)
