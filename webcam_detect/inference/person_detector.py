"""YOLOX person detector — official RTMPose HumanArt ONNX SDK exports."""

from __future__ import annotations

from typing import Sequence

import cv2
import numpy as np

from .nms import multiclass_nms
from .session import OrtSession


class PersonDetector:
    """Returns xyxy person boxes as (N, 4) float32."""

    def __init__(
        self,
        onnx_url: str,
        input_size: tuple[int, int] = (640, 640),
        score_thr: float = 0.5,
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
        if (h, w) == (self.input_h, self.input_w):
            return img.copy(), 1.0
        padded = np.ones((self.input_h, self.input_w, 3), dtype=np.uint8) * 114
        ratio = min(self.input_h / h, self.input_w / w)
        nw, nh = int(w * ratio), int(h * ratio)
        resized = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_LINEAR)
        padded[:nh, :nw] = resized
        return padded, ratio

    def _postprocess(self, outputs: np.ndarray, ratio: float) -> np.ndarray:
        # MMDeploy SDK packs often bake NMS in: (1, N, 5) = xyxy + score.
        if outputs.ndim == 3:
            outputs = outputs
        if outputs.shape[-1] == 5:
            boxes = outputs[0, :, :4] / ratio
            scores = outputs[0, :, 4]
            keep = scores > max(self.score_thr, 0.3)
            return boxes[keep].astype(np.float32) if np.any(keep) else np.zeros((0, 4), np.float32)

        # Raw YOLOX (1, N, 5+C) without NMS.
        strides = [8, 16, 32]
        grids = []
        expanded = []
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
        # Person class is 0 for HumanArt/COCO person models.
        person = dets[dets[:, 5] == 0][:, :4] if dets.shape[1] >= 6 else dets[:, :4]
        return person.astype(np.float32)
