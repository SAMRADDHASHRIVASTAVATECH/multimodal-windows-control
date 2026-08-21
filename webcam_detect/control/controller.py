"""Detection state manager.

Holds control settings + the latest frame/status. The engine never talks
to the UI; it only reads a ControlStore snapshot each frame.
"""

from __future__ import annotations

import threading
from typing import Any, Optional

from ..schema.output import DetectionFrame
from .settings import CATEGORIES, ControlSettings, ControlStore
from .status import CategoryStatus, evaluate


class DetectionController:
    def __init__(self, store: ControlStore | None = None) -> None:
        self.store = store or ControlStore()
        self._lock = threading.RLock()
        self._frame: DetectionFrame | None = None
        self._status: dict[str, CategoryStatus] = evaluate(None, self.store.snapshot())

    def settings(self) -> ControlSettings:
        return self.store.snapshot()

    def publish(self, frame: DetectionFrame) -> dict[str, CategoryStatus]:
        snap = self.store.snapshot()
        status = evaluate(frame, snap)
        with self._lock:
            self._frame = frame
            self._status = status
        return status

    def last_frame(self) -> DetectionFrame | None:
        with self._lock:
            return self._frame

    def status(self) -> dict[str, CategoryStatus]:
        with self._lock:
            return dict(self._status)

    def status_dict(self) -> dict[str, Any]:
        snap = self.store.snapshot()
        with self._lock:
            cats = {k: v.to_dict() for k, v in self._status.items()}
            frame = self._frame
        return {
            "categories": cats,
            "outlines": snap.outlines,
            "status_display": snap.status_display,
            "fps": None if frame is None else float(frame.fps),
            "latency_ms": None if frame is None else float(frame.latency_ms),
            "backend": None if frame is None else frame.backend,
            "preset": None if frame is None else frame.preset,
        }
