"""Live per-category status derived from DetectionFrame + ControlSettings."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..schema.output import DetectionFrame
from .settings import CATEGORIES, ControlSettings


@dataclass
class CategoryStatus:
    name: str
    enabled: bool
    detected: bool

    @property
    def label(self) -> str:
        title = self.name.replace("_", " ").title()
        if not self.enabled:
            return f"{title} — Disabled"
        if self.detected:
            return f"{title} — Enabled / Detected"
        return f"{title} — Enabled / Not Detected"

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "enabled": self.enabled,
            "detected": self.detected,
            "label": self.label,
        }


def _eyes_detected(det: DetectionFrame) -> bool:
    if det.eyes is None:
        return False
    return det.eyes.left_score >= 0.28 or det.eyes.right_score >= 0.28


def _brows_detected(det: DetectionFrame) -> bool:
    if det.eyebrows is None:
        return False
    return det.eyebrows.left_score >= 0.28 or det.eyebrows.right_score >= 0.28


def _arms_detected(det: DetectionFrame) -> bool:
    l = det.left_arm is not None and det.left_arm.visible
    r = det.right_arm is not None and det.right_arm.visible
    return bool(l or r)


def _hands_detected(det: DetectionFrame) -> bool:
    l = det.left_hand is not None and det.left_hand.visible
    r = det.right_hand is not None and det.right_hand.visible
    return bool(l or r)


def _fingers_detected(det: DetectionFrame) -> bool:
    for hand in (det.left_hand, det.right_hand):
        if hand is None or not hand.visible or not hand.fingers:
            continue
        for arr in hand.fingers.values():
            if arr is not None and arr.mean_score >= 0.28:
                return True
    return False


def evaluate(det: DetectionFrame | None, settings: ControlSettings) -> dict[str, CategoryStatus]:
    e = settings.enabled
    detected = {name: False for name in CATEGORIES}
    if det is not None:
        detected["head"] = bool(det.head is not None and det.head.visible)
        detected["face"] = bool(det.face is not None and det.face.visible)
        detected["eyes"] = _eyes_detected(det)
        detected["eyebrows"] = _brows_detected(det)
        detected["arms"] = _arms_detected(det)
        detected["hands"] = _hands_detected(det)
        detected["fingers"] = _fingers_detected(det)
    out = {}
    for name in CATEGORIES:
        on = bool(e.get(name, False))
        out[name] = CategoryStatus(
            name=name,
            enabled=on,
            detected=bool(detected[name]) if on else False,
        )
    return out
