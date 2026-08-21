"""Continuous webcam capture. Frames are camera space (not mirrored).

On Windows, opens via Media Foundation (CAP_MSMF), then DirectShow.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Iterator

import cv2
import numpy as np

log = logging.getLogger(__name__)


class WebcamCapture:
    def __init__(
        self,
        index: int = 0,
        width: int = 1280,
        height: int = 720,
        fps: int = 30,
    ) -> None:
        self.index = index
        self.width = width
        self.height = height
        self.fps = fps
        self.cap: cv2.VideoCapture | None = None
        self.backend: str = ""

    def open(self) -> None:
        from ..platform.windows_native import camera_properties, open_capture

        cap, backend = open_capture(self.index, self.width, self.height, self.fps)
        self.cap = cap
        self.backend = backend
        for _ in range(5):
            cap.read()
        props = camera_properties(cap)
        log.info(
            "Webcam %s opened via %s at %sx%s",
            self.index,
            backend,
            props.get("width"),
            props.get("height"),
        )

    def properties(self) -> dict[str, Any]:
        from ..platform.windows_native import camera_properties

        if self.cap is None:
            return {}
        out = camera_properties(self.cap)
        out["backend"] = self.backend
        out["index"] = self.index
        return out

    def read(self) -> np.ndarray:
        if self.cap is None:
            self.open()
        ok, frame = self.cap.read()
        if not ok or frame is None:
            raise RuntimeError("Webcam read failed")
        return frame

    def frames(self) -> Iterator[np.ndarray]:
        if self.cap is None:
            self.open()
        assert self.cap is not None
        while True:
            ok, frame = self.cap.read()
            if not ok or frame is None:
                time.sleep(0.01)
                continue
            yield frame

    def close(self) -> None:
        if self.cap is not None:
            self.cap.release()
            self.cap = None

    def __enter__(self) -> "WebcamCapture":
        self.open()
        return self

    def __exit__(self, *exc) -> None:
        self.close()
