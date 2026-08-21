"""Clean detection-only output schema.

Internal coordinates are always in the original (un-mirrored) image space.
Left / right labels are anatomical and never flipped for the preview.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

import numpy as np


def _arr(xy: Optional[np.ndarray], score: Optional[np.ndarray]) -> dict[str, Any]:
    if xy is None:
        return {"xy": None, "score": None}
    return {
        "xy": np.asarray(xy, dtype=np.float32).tolist(),
        "score": np.asarray(score, dtype=np.float32).tolist(),
    }


@dataclass
class LandmarkArray:
    """(K, 2) image-space landmarks with per-point confidence in [0, 1]."""

    xy: np.ndarray
    score: np.ndarray

    def __post_init__(self) -> None:
        self.xy = np.asarray(self.xy, dtype=np.float32)
        self.score = np.asarray(self.score, dtype=np.float32)
        if self.xy.ndim != 2 or self.xy.shape[-1] != 2:
            raise ValueError(f"xy must be (K, 2), got {self.xy.shape}")
        if self.score.shape != (self.xy.shape[0],):
            raise ValueError("score must be (K,) matching xy")

    @property
    def mean_score(self) -> float:
        if self.score.size == 0:
            return 0.0
        return float(np.mean(self.score))

    def valid(self, thr: float = 0.3) -> np.ndarray:
        return self.score >= thr

    def to_dict(self) -> dict[str, Any]:
        return _arr(self.xy, self.score)


@dataclass
class HeadState:
    """Head position (image px) and orientation in degrees.

    Yaw > 0 turns toward the person's left.
    Pitch > 0 looks up.
    Roll > 0 tilts the person's head toward their left shoulder.
    """

    center: np.ndarray
    bbox_xyxy: np.ndarray
    yaw_deg: float
    pitch_deg: float
    roll_deg: float
    score: float
    visible: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "center": np.asarray(self.center, dtype=np.float32).tolist(),
            "bbox_xyxy": np.asarray(self.bbox_xyxy, dtype=np.float32).tolist(),
            "yaw_deg": float(self.yaw_deg),
            "pitch_deg": float(self.pitch_deg),
            "roll_deg": float(self.roll_deg),
            "score": float(self.score),
            "visible": bool(self.visible),
        }


@dataclass
class FaceState:
    landmarks: Optional[LandmarkArray]
    bbox_xyxy: Optional[np.ndarray]
    score: float
    visible: bool
    source: str  # "rtmpose_face106" | "rtmw_face68" | "none"

    def to_dict(self) -> dict[str, Any]:
        return {
            "landmarks": None if self.landmarks is None else self.landmarks.to_dict(),
            "bbox_xyxy": None
            if self.bbox_xyxy is None
            else np.asarray(self.bbox_xyxy, dtype=np.float32).tolist(),
            "score": float(self.score),
            "visible": bool(self.visible),
            "source": self.source,
        }


@dataclass
class EyeState:
    left: Optional[LandmarkArray]
    right: Optional[LandmarkArray]
    left_center: Optional[np.ndarray]
    right_center: Optional[np.ndarray]
    left_score: float
    right_score: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "left": None if self.left is None else self.left.to_dict(),
            "right": None if self.right is None else self.right.to_dict(),
            "left_center": None
            if self.left_center is None
            else np.asarray(self.left_center, dtype=np.float32).tolist(),
            "right_center": None
            if self.right_center is None
            else np.asarray(self.right_center, dtype=np.float32).tolist(),
            "left_score": float(self.left_score),
            "right_score": float(self.right_score),
        }


@dataclass
class EyebrowState:
    left: Optional[LandmarkArray]
    right: Optional[LandmarkArray]
    left_score: float
    right_score: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "left": None if self.left is None else self.left.to_dict(),
            "right": None if self.right is None else self.right.to_dict(),
            "left_score": float(self.left_score),
            "right_score": float(self.right_score),
        }


@dataclass
class ArmState:
    """Shoulder, elbow, wrist for one side. xy is (3, 2)."""

    side: str
    landmarks: Optional[LandmarkArray]
    score: float
    visible: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "side": self.side,
            "landmarks": None if self.landmarks is None else self.landmarks.to_dict(),
            "score": float(self.score),
            "visible": bool(self.visible),
        }


@dataclass
class HandState:
    side: str
    landmarks: Optional[LandmarkArray]  # 21 points
    bbox_xyxy: Optional[np.ndarray]
    fingers: dict[str, Optional[LandmarkArray]]
    score: float
    visible: bool
    source: str  # "rtmpose_hand21" | "rtmw_hand21" | "none"

    def to_dict(self) -> dict[str, Any]:
        return {
            "side": self.side,
            "landmarks": None if self.landmarks is None else self.landmarks.to_dict(),
            "bbox_xyxy": None
            if self.bbox_xyxy is None
            else np.asarray(self.bbox_xyxy, dtype=np.float32).tolist(),
            "fingers": {
                name: None if arr is None else arr.to_dict()
                for name, arr in self.fingers.items()
            },
            "score": float(self.score),
            "visible": bool(self.visible),
            "source": self.source,
        }


@dataclass
class DetectionFrame:
    """One frame of detection output. This is the public perception API."""

    frame_index: int
    timestamp_s: float
    image_width: int
    image_height: int
    person_bbox_xyxy: Optional[np.ndarray]
    person_score: float
    head: Optional[HeadState]
    face: Optional[FaceState]
    eyes: Optional[EyeState]
    eyebrows: Optional[EyebrowState]
    left_arm: Optional[ArmState]
    right_arm: Optional[ArmState]
    left_hand: Optional[HandState]
    right_hand: Optional[HandState]
    fps: float = 0.0
    latency_ms: float = 0.0
    infer_ms: dict[str, float] = field(default_factory=dict)
    coasting: bool = False
    backend: str = "onnxruntime"
    preset: str = "balanced"

    def to_dict(self) -> dict[str, Any]:
        return {
            "frame_index": int(self.frame_index),
            "timestamp_s": float(self.timestamp_s),
            "image_width": int(self.image_width),
            "image_height": int(self.image_height),
            "person_bbox_xyxy": None
            if self.person_bbox_xyxy is None
            else np.asarray(self.person_bbox_xyxy, dtype=np.float32).tolist(),
            "person_score": float(self.person_score),
            "head": None if self.head is None else self.head.to_dict(),
            "face": None if self.face is None else self.face.to_dict(),
            "eyes": None if self.eyes is None else self.eyes.to_dict(),
            "eyebrows": None if self.eyebrows is None else self.eyebrows.to_dict(),
            "left_arm": None if self.left_arm is None else self.left_arm.to_dict(),
            "right_arm": None if self.right_arm is None else self.right_arm.to_dict(),
            "left_hand": None if self.left_hand is None else self.left_hand.to_dict(),
            "right_hand": None if self.right_hand is None else self.right_hand.to_dict(),
            "fps": float(self.fps),
            "latency_ms": float(self.latency_ms),
            "infer_ms": {k: float(v) for k, v in self.infer_ms.items()},
            "coasting": bool(self.coasting),
            "backend": self.backend,
            "preset": self.preset,
        }

    def to_jsonable(self) -> dict[str, Any]:
        return self.to_dict()
