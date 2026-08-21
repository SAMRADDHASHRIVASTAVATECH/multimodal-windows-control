"""RTMDet-nano hand detector — official RTMPose hand ONNX SDK export.

Used only to reacquire hands that the whole-body model missed (hands
entering from the frame edge). Disabled by default on the 4 GB preset.
"""

from __future__ import annotations

from typing import Sequence

import cv2
import numpy as np

from .nms import multiclass_nms
from .session import OrtSession

_MEAN = np.array([103.5300, 116.2800, 123.6750], dtype=np.float32)
_STD = np.array([57.3750, 57.1200, 58.3950], dtype=np.float32)


class HandDetector:
    def __init__(
        self,
        onnx_url: str,
        input_size: tuple[int, int] = (320, 320),
        score_thr: float = 0.4,
        nms_thr: float = 0.45,
        providers: Sequence | None = None,
        device: str = "auto",
        prefer_tensorrt: bool = False,
    ) -> None:
        self.input_h, self.input_w = int(input_size[0]), int(input_size[1])
        self.score_thr = score_thr
        self.nms_thr = nms_thr
        self.session = OrtSession(
            onnx_url, providers=providers, device=device, prefer_tensorrt=prefer_tensorrt
        )

    def __call__(self, image_bgr: np.ndarray) -> np.ndarray:
        padded, ratio = self._preprocess(image_bgr)
        outputs = self.session.run(padded.transpose(2, 0, 1))
        return self._postprocess(outputs[0], ratio)

    def _preprocess(self, img: np.ndarray) -> tuple[np.ndarray, float]:
        h, w = img.shape[:2]
        padded = np.ones((self.input_h, self.input_w, 3), dtype=np.uint8) * 114
        ratio = min(self.input_h / h, self.input_w / w)
        nw, nh = int(w * ratio), int(h * ratio)
        resized = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_LINEAR)
        padded[:nh, :nw] = resized
        normed = (padded.astype(np.float32) - _MEAN) / _STD
        return normed, ratio

    def _postprocess(self, outputs: np.ndarray, ratio: float) -> np.ndarray:
        if outputs.shape[-1] == 5:
            boxes = outputs[0, :, :4] / ratio
            scores = outputs[0, :, 4]
            keep = scores > self.score_thr
            return boxes[keep].astype(np.float32) if np.any(keep) else np.zeros((0, 4), np.float32)

        strides = [8, 16, 32]
        grids, expanded = [], []
        for stride in strides:
            hs = self.input_h // stride
            ws = self.input_w // stride
            xv, yv = np.meshgrid(np.arange(ws), np.arange(hs))
            grid = np.stack((xv, yv), 2).reshape(1, -1, 2)
            grids.append(grid)
            expanded.append(np.full((1, grid.shape[1], 1), stride))
        grids = np.concatenate(grids, 1)
        expanded = np.concatenate(expanded, 1)
        pred = outputs.copy()
        pred[..., :2] = (pred[..., :2] + grids) * expanded
        pred[..., 2:4] = np.exp(pred[..., 2:4]) * expanded
        p = pred[0]
        boxes = p[:, :4]
        scores = p[:, 4:5] * p[:, 5:]
        xyxy = np.empty_like(boxes)
        xyxy[:, 0] = boxes[:, 0] - boxes[:, 2] / 2.0
        xyxy[:, 1] = boxes[:, 1] - boxes[:, 3] / 2.0
        xyxy[:, 2] = boxes[:, 0] + boxes[:, 2] / 2.0
        xyxy[:, 3] = boxes[:, 1] + boxes[:, 3] / 2.0
        xyxy /= ratio
        dets = multiclass_nms(xyxy, scores, self.nms_thr, self.score_thr)
        if dets is None:
            return np.zeros((0, 4), np.float32)
        return dets[:, :4].astype(np.float32)
