"""Numpy NMS used by YOLOX / RTMDet ONNX exports without baked-in NMS."""

from __future__ import annotations

import numpy as np


def nms(boxes: np.ndarray, scores: np.ndarray, nms_thr: float) -> list[int]:
    x1, y1, x2, y2 = boxes[:, 0], boxes[:, 1], boxes[:, 2], boxes[:, 3]
    areas = (x2 - x1 + 1.0) * (y2 - y1 + 1.0)
    order = scores.argsort()[::-1]
    keep: list[int] = []
    while order.size > 0:
        i = int(order[0])
        keep.append(i)
        xx1 = np.maximum(x1[i], x1[order[1:]])
        yy1 = np.maximum(y1[i], y1[order[1:]])
        xx2 = np.minimum(x2[i], x2[order[1:]])
        yy2 = np.minimum(y2[i], y2[order[1:]])
        w = np.maximum(0.0, xx2 - xx1 + 1.0)
        h = np.maximum(0.0, yy2 - yy1 + 1.0)
        inter = w * h
        ovr = inter / (areas[i] + areas[order[1:]] - inter)
        order = order[np.where(ovr <= nms_thr)[0] + 1]
    return keep


def multiclass_nms(
    boxes: np.ndarray, scores: np.ndarray, nms_thr: float, score_thr: float
) -> np.ndarray | None:
    """boxes (N,4) xyxy, scores (N, C) → (M, 6) = x1,y1,x2,y2,score,cls."""
    final = []
    for cls_ind in range(scores.shape[1]):
        cls_scores = scores[:, cls_ind]
        mask = cls_scores > score_thr
        if not np.any(mask):
            continue
        valid_boxes = boxes[mask]
        valid_scores = cls_scores[mask]
        keep = nms(valid_boxes, valid_scores, nms_thr)
        if keep:
            cls_col = np.full((len(keep), 1), cls_ind, dtype=np.float32)
            dets = np.concatenate(
                [valid_boxes[keep], valid_scores[keep, None], cls_col], axis=1
            )
            final.append(dets)
    if not final:
        return None
    return np.concatenate(final, axis=0)
