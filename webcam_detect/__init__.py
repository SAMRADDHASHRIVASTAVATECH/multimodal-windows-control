"""Standalone real-time webcam detection engine.

Detects head, face, eyes, eyebrows, arms, hands and fingers from a single
webcam using official OpenMMLab RTMW / RTMPose models. Detection plus a
visual mapping workspace (portable JSON packages). No avatar / VTuber layer.
"""

from .schema.output import DetectionFrame
from .pipeline.engine import DetectionEngine
from .models.registry import PRESETS, list_presets
from .models.bootstrap import prepare_preset
from .control.api import DetectionAPI
from .control.controller import DetectionController
from .mapping.api import MappingAPI

__version__ = "1.0.0"
__all__ = [
    "DetectionEngine",
    "DetectionFrame",
    "DetectionAPI",
    "DetectionController",
    "MappingAPI",
    "PRESETS",
    "list_presets",
    "prepare_preset",
]
