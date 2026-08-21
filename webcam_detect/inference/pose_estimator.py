"""RTMPose / RTMW top-down pose estimator (SIMCC ONNX).

Used for:
  - RTMW whole-body (133 kpts)
  - RTMPose Face6 (106 kpts)
  - RTMPose Hand5 (21 kpts)
"""

from __future__ import annotations

from typing import Sequence

import numpy as np

from .affine import bbox_xyxy2cs, top_down_affine
from .session import OrtSession
from .simcc import get_simcc_maximum

# ImageNet mean/std used by official RTMPose ONNX exports (BGR uint8 input).
_MEAN = np.array([123.675, 116.28, 103.53], dtype=np.float32)
_STD = np.array([58.395, 57.12, 57.375], dtype=np.float32)


class PoseEstimator:
    def __init__(
        self,
        onnx_url: str,
        input_wh: tuple[int, int] = (192, 256),
        padding: float = 1.25,
        simcc_split_ratio: float = 2.0,
        providers: Sequence | None = None,
        device: str = "auto",
        prefer_tensorrt: bool = False,
    ) -> None:
        self.input_wh = (int(input_wh[0]), int(input_wh[1]))
        self.padding = padding
        self.simcc_split_ratio = simcc_split_ratio
        self.session = OrtSession(
            onnx_url, providers=providers, device=device, prefer_tensorrt=prefer_tensorrt
        )

    def __call__(
        self, image_bgr: np.ndarray, bboxes: list | np.ndarray | None = None
    ) -> tuple[np.ndarray, np.ndarray]:
        """image_bgr HWC uint8, bboxes list of xyxy.

        Returns keypoints (N, K, 2) and scores (N, K) in original image pixels.
        """
        if bboxes is None or len(bboxes) == 0:
            h, w = image_bgr.shape[:2]
            bboxes = [np.array([0, 0, w, h], dtype=np.float32)]
        kpts, scores = [], []
        for bbox in bboxes:
            img, center, scale = self._preprocess(image_bgr, bbox)
            outputs = self.session.run(img.transpose(2, 0, 1))
            kp, sc = self._postprocess(outputs, center, scale)
            kpts.append(kp)
            scores.append(sc)
        return np.concatenate(kpts, axis=0), np.concatenate(scores, axis=0)

    def _preprocess(
        self, img: np.ndarray, bbox
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        bbox = np.asarray(bbox, dtype=np.float32).reshape(-1)[:4]
        center, scale = bbox_xyxy2cs(bbox, padding=self.padding)
        resized, scale = top_down_affine(self.input_wh, scale, center, img)
        normed = (resized.astype(np.float32) - _MEAN) / _STD
        return normed, center, scale

    def _postprocess(
        self, outputs: list[np.ndarray], center: np.ndarray, scale: np.ndarray
    ) -> tuple[np.ndarray, np.ndarray]:
        simcc_x, simcc_y = outputs[0], outputs[1]
        locs, scores = get_simcc_maximum(simcc_x, simcc_y)
        keypoints = locs / self.simcc_split_ratio
        wh = np.array(self.input_wh, dtype=np.float32)
        keypoints = keypoints / wh * scale
        keypoints = keypoints + center - scale / 2.0
        return keypoints.astype(np.float32), scores.astype(np.float32)
